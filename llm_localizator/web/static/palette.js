/* Command palette (Ctrl+K / Cmd+K): jump to any page or open any operation (ADR-165).
 *
 * Pages come from #palette-index (rendered by shell.py); operations from /api/commands,
 * fetched the first time the palette opens. Sections the sidebar hides for this role are
 * left out. Arrow keys move, Enter opens, Esc closes. */
(function () {
  "use strict";

  function uiT(key, fallback) {
    return (window.uiT || function (k, f) { return f != null ? f : k; })(key, fallback);
  }

  function el(tag, className, text) { return window.uiEl(tag, className, text); }

  function pages() {
    var host = document.getElementById("palette-index");
    if (!host) return [];
    var rows;
    try { rows = JSON.parse(host.textContent || "[]"); } catch (e) { return []; }
    return rows.filter(function (row) {
      var link = document.querySelector('.nav-link[data-section="' + row.section + '"]');
      return !(link && link.hidden);
    }).map(function (row) {
      return { kind: "page", label: row.label, hint: row.sectionLabel, href: row.href };
    });
  }

  function opsHref(name) {
    var base = (window.uiLocale && window.uiLocale.withLocale)
      ? window.uiLocale.withLocale("/app/operations", window.uiLocale.current || "en")
      : "/app/operations";
    return base + "?command=" + encodeURIComponent(name);
  }

  var opsCache = null;
  function loadOps() {
    if (opsCache) return Promise.resolve(opsCache);
    if (!window.LLMApi || !LLMApi.apiGet) return Promise.resolve([]);
    return LLMApi.apiGet("/api/commands", {}).then(function (payload) {
      var commands = (payload && payload.commands) || {};
      opsCache = Object.keys(commands).sort().map(function (name) {
        var c = commands[name] || {};
        return {
          kind: "op", label: name, hint: c.description || c.group || "", href: opsHref(name),
        };
      });
      return opsCache;
    }).catch(function () { return []; });
  }

  function score(item, q) {
    if (!q) return 1;
    var label = item.label.toLowerCase();
    var hay = (label + " " + (item.hint || "")).toLowerCase();
    if (label.indexOf(q) === 0) return 3;
    if (label.indexOf(q) >= 0) return 2;
    return hay.indexOf(q) >= 0 ? 1 : 0;
  }

  var overlay = null;
  var input = null;
  var list = null;
  var items = [];
  var cursor = 0;

  function paint() {
    var q = (input.value || "").trim().toLowerCase();
    var all = pages().concat(opsCache || []);
    items = all
      .map(function (item) { return { item: item, s: score(item, q) }; })
      .filter(function (row) { return row.s > 0; })
      .sort(function (a, b) {
        return b.s - a.s || (a.item.kind === b.item.kind ? 0 : a.item.kind === "page" ? -1 : 1);
      })
      .slice(0, 40)
      .map(function (row) { return row.item; });
    cursor = Math.min(cursor, Math.max(0, items.length - 1));
    list.textContent = "";
    if (!items.length) {
      list.appendChild(el("li", "palette-empty", uiT("palette_none", "Nothing matches.")));
      return;
    }
    items.forEach(function (item, i) {
      var li = el("li", "palette-item" + (i === cursor ? " is-cursor" : ""));
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", i === cursor ? "true" : "false");
      li.appendChild(el("span", "palette-kind", item.kind === "page"
        ? uiT("palette_kind_page", "Page") : uiT("palette_kind_op", "Run")));
      li.appendChild(el("span", "palette-label", item.label));
      if (item.hint) li.appendChild(el("span", "palette-hint", item.hint));
      li.addEventListener("mousedown", function (event) {
        event.preventDefault();
        go(item);
      });
      list.appendChild(li);
    });
  }

  function go(item) {
    if (item && item.href) window.location.href = item.href;
  }

  function close() {
    if (overlay) overlay.hidden = true;
  }

  function open() {
    if (!overlay) build();
    overlay.hidden = false;
    input.value = "";
    cursor = 0;
    paint();
    input.focus();
    loadOps().then(function () { if (!overlay.hidden) paint(); });
  }

  function build() {
    overlay = el("div", "palette-overlay");
    overlay.hidden = true;
    overlay.addEventListener("mousedown", function (event) {
      if (event.target === overlay) close();
    });
    var box = el("div", "palette");
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", uiT("palette_title", "Go to page or run an operation"));
    input = el("input", "palette-input");
    input.type = "search";
    input.placeholder = uiT("palette_placeholder", "Go to a page or run an operation…");
    input.setAttribute("aria-label", input.placeholder);
    list = el("ul", "palette-list");
    list.setAttribute("role", "listbox");
    input.addEventListener("input", function () { cursor = 0; paint(); });
    input.addEventListener("keydown", function (event) {
      if (event.key === "Escape") { event.preventDefault(); close(); return; }
      if (event.key === "ArrowDown") { event.preventDefault(); cursor = Math.min(items.length - 1, cursor + 1); paint(); return; }
      if (event.key === "ArrowUp") { event.preventDefault(); cursor = Math.max(0, cursor - 1); paint(); return; }
      if (event.key === "Enter") { event.preventDefault(); go(items[cursor]); }
    });
    box.appendChild(input);
    box.appendChild(list);
    box.appendChild(el("p", "palette-foot", uiT("palette_foot", "↑↓ move · Enter open · Esc close")));
    overlay.appendChild(box);
    document.body.appendChild(overlay);
  }

  // Replaced, not added, when the script runs again: two listeners open and close at once (code health D6).
  if (window.__llmPaletteKeys) document.removeEventListener("keydown", window.__llmPaletteKeys);
  window.__llmPaletteKeys = function (event) {
    if ((event.ctrlKey || event.metaKey) && !event.altKey && (event.key === "k" || event.key === "K")) {
      event.preventDefault();
      if (overlay && !overlay.hidden) close();
      else open();
    }
  };
  document.addEventListener("keydown", window.__llmPaletteKeys);

  function wireButton() {
    var btn = document.getElementById("palette-open");
    if (btn) btn.addEventListener("click", open);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", wireButton);
  else wireButton();

  // Sidebar engine card: which engine translates, and whether text leaves this machine.
  function paintEngine() {
    var card = document.getElementById("engine-card");
    if (!card || !window.LLMApi || !LLMApi.apiGet) return;
    var params = {};
    try { if (LLMApi.project) params.project = LLMApi.project(); } catch (e) { /* default project */ }
    LLMApi.apiGet("/api/setup-state", params).then(function (data) {
      if (!data || !data.providerKind) return;
      card.textContent = "";
      card.classList.toggle("is-cloud", !!data.cloud);
      card.appendChild(el("span", "engine-dot"));
      var text = el("span", "engine-text");
      text.appendChild(el("strong", "", data.cloud
        ? uiT("engine_cloud", "Cloud engine")
        : uiT("engine_local", "Local engine")));
      text.appendChild(el("span", "engine-model", data.model || data.providerKind));
      card.appendChild(text);
      card.title = data.cloud
        ? uiT("engine_cloud_hint", "Strings are sent to the provider when you translate.")
        : uiT("engine_local_hint", "Nothing leaves this machine.");
      card.hidden = false;
    }).catch(function () {});
  }
  if (window.LLMApi && LLMApi.onProjectReady) LLMApi.onProjectReady(paintEngine);
  else if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", paintEngine);
  else paintEngine();

  window.LLMPalette = { open: open, close: close };
})();
