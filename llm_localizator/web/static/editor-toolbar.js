/* Editor: Filter chips, follow-the-app, toolbar and search. Loaded after editor-state.js, before editor.js. */
(function (root) {
  var ED = root.LLMEditorParts;
  function apiGet() { return ED.apiGet.apply(this, arguments); }
  function authHeaders() { return ED.authHeaders.apply(this, arguments); }
  function el() { return ED.el.apply(this, arguments); }
  function localeLabel() { return ED.localeLabel.apply(this, arguments); }
  function refreshList() { return ED.refreshList.apply(this, arguments); }
  function render() { return ED.render.apply(this, arguments); }
  var state = ED.state;
  function uiT() { return ED.uiT.apply(this, arguments); }
  function visibleLocales() { return ED.visibleLocales.apply(this, arguments); }

  ED.emptyTableCell = emptyTableCell;
  ED.lsFlag = lsFlag;
  ED.paintChips = paintChips;
  ED.reviewChips = reviewChips;
  ED.statusLabel = statusLabel;
  ED.toolbar = toolbar;

  // Quick filters above the table: the four views a reviewer switches between.
  var QUICK_FILTERS = [
    { value: "needs_review", key: "ed_chip_needs_review" },
    { value: "missing", key: "ed_chip_missing" },
    { value: "verified", key: "ed_chip_approved" },
    { value: "all", key: "ed_chip_all" },
  ];

  function setOnly(value) {
    state.only = value;
    state.offset = 0;
    var select = document.getElementById("editor-only");
    if (select) select.value = value;
    paintChips();
    refreshList();
  }

  function paintChips() {
    var host = document.getElementById("review-chips");
    if (!host) return;
    host.querySelectorAll("button[data-only]").forEach(function (b) {
      var on = b.getAttribute("data-only") === state.only;
      b.classList.toggle("is-active", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    var hint = document.getElementById("review-chips-hint");
    if (hint) {
      hint.textContent = state.only === "needs_review"
        ? uiT("ed_chips_sorted", "Lowest score first")
        : "";
    }
  }

  // Empty table: say what to do next instead of only "Nothing matches."
  function emptyTableCell() {
    var td = el("td", "empty-state");
    td.colSpan = 6;
    if (state.query) {
      td.textContent = uiT("ed_nothing_matches", "Nothing matches.");
      return td;
    }
    if (state.only === "needs_review") {
      td.appendChild(el("strong", "", uiT("ed_empty_review_t", "Nothing is waiting for review.")));
      td.appendChild(el("span", "", " " + uiT(
        "ed_empty_review_b",
        "Strings written by a model or your agent appear here until someone approves them."
      ) + " "));
      [["missing", "ed_chip_missing"], ["all", "ed_chip_all"]].forEach(function (f) {
        var b = el("button", "btn btn-link", uiT("ed_empty_show", "Show {view}").replace("{view}", uiT(f[1])));
        b.type = "button";
        b.addEventListener("click", function () { setOnly(f[0]); });
        td.appendChild(b);
      });
      return td;
    }
    if (state.only === "missing") {
      td.textContent = uiT("ed_empty_missing", "Every string has a translation for this locale.");
      return td;
    }
    td.textContent = uiT("ed_nothing_matches", "Nothing matches.");
    return td;
  }

  function reviewChips() {
    var row = el("div", "review-chips");
    row.id = "review-chips";
    row.setAttribute("role", "group");
    row.setAttribute("aria-label", uiT("ed_chips_aria", "Quick filters"));
    QUICK_FILTERS.forEach(function (f) {
      var b = el("button", "chip", uiT(f.key));
      b.type = "button";
      b.setAttribute("data-only", f.value);
      b.addEventListener("click", function () { setOnly(f.value); });
      row.appendChild(b);
    });
    var hint = el("span", "review-chips-hint", state.only === "needs_review"
      ? uiT("ed_chips_sorted", "Lowest score first")
      : "");
    hint.id = "review-chips-hint";
    row.appendChild(hint);
    row.appendChild(followControls());
    return row;
  }

  // ---- Follow the app (ADR-172): the editor on a second monitor opens what you click in the running app ----
  var FOLLOW_KEY = "llm_follow_app";
  var FOLLOW_HOVER_KEY = "llm_follow_hover";
  var followCtl = null;
  function lsFlag(k) { try { return localStorage.getItem(k) === "1"; } catch (e) { return false; } }
  function lsPut(k, on) { try { localStorage.setItem(k, on ? "1" : "0"); } catch (e) { /* blocked */ } }

  function followControls() {
    var box = el("span", "follow-app");
    var follow = el("label", "follow-app-toggle");
    var cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = lsFlag(FOLLOW_KEY);
    follow.appendChild(cb);
    follow.appendChild(document.createTextNode(" " + uiT("ed_follow_app", "Follow the app")));
    follow.title = uiT("ed_follow_app_hint",
      "Open the text you click in the running app (localization mode, Ctrl+Shift+L, on the other screen)");
    var hover = el("label", "follow-app-toggle");
    var hb = document.createElement("input");
    hb.type = "checkbox";
    hb.checked = lsFlag(FOLLOW_HOVER_KEY);
    hb.disabled = !cb.checked;
    hover.appendChild(hb);
    hover.appendChild(document.createTextNode(" " + uiT("ed_follow_hover", "also on hover")));
    var live = el("span", "follow-app-state", "");
    live.id = "follow-app-state";
    cb.addEventListener("change", function () {
      lsPut(FOLLOW_KEY, cb.checked);
      hb.disabled = !cb.checked;
      if (cb.checked) startFollow(); else stopFollow();
      paintFollowState();
    });
    hb.addEventListener("change", function () { lsPut(FOLLOW_HOVER_KEY, hb.checked); });
    box.appendChild(follow);
    box.appendChild(hover);
    box.appendChild(live);
    setTimeout(function () { if (lsFlag(FOLLOW_KEY)) startFollow(); paintFollowState(); }, 0);
    return box;
  }

  function paintFollowState() {
    var node = document.getElementById("follow-app-state");
    if (!node) return;
    node.textContent = !lsFlag(FOLLOW_KEY) ? ""
      : followCtl ? uiT("ed_follow_listening", "listening") : uiT("ed_follow_offline", "reconnecting…");
  }

  function startFollow() {
    if (followCtl || !lsFlag(FOLLOW_KEY) || !window.fetch || !window.AbortController) return;
    var ctl = new AbortController();
    followCtl = ctl;
    var headers = window.LLMApi && LLMApi.authHeaders ? LLMApi.authHeaders() : authHeaders();
    fetch("/api/live/events?project=" + encodeURIComponent(state.project || ""), { headers: headers,
      signal: ctl.signal }).then(function (response) {
      if (!response.ok || !response.body) throw new Error("events " + response.status);
      paintFollowState();
      var reader = response.body.getReader();
      var decoder = new TextDecoder();
      var buf = "";
      function pump() {
        return reader.read().then(function (res) {
          if (res.done) return null;
          buf += decoder.decode(res.value, { stream: true });
          var parts = buf.split("\n\n");
          buf = parts.pop();
          parts.forEach(function (chunk) {
            var line = chunk.split("\n").filter(function (l) { return l.indexOf("data: ") === 0; })[0];
            if (!line) return;
            try { onFollowEvent(JSON.parse(line.slice(6))); } catch (e) { /* bad event */ }
          });
          return pump();
        });
      }
      return pump();
    }).catch(function () { /* aborted or offline */ }).then(function () {
      if (followCtl !== ctl) return;
      followCtl = null;
      paintFollowState();
      if (lsFlag(FOLLOW_KEY)) setTimeout(startFollow, 3000);
    });
  }

  function stopFollow() {
    if (followCtl) followCtl.abort();
    followCtl = null;
  }

  var savedTimer = null;

  // Someone else (another reviewer, an agent, the in-app overlay) saved a string in this
  // locale: refresh the table so it shows the new value. Never while the user is typing in
  // the editing pane, and never for the row that is open there (GEN-11 P26).
  function onSavedEvent(ev) {
    if (!ev.key || (ev.locale && ev.locale !== state.locale)) return;
    if (state.row && state.row.key === ev.key && state.row.namespace === ev.namespace) return;
    var active = document.activeElement;
    if (active && (active.tagName === "TEXTAREA" || active.tagName === "INPUT")) return;
    if (savedTimer) clearTimeout(savedTimer);
    savedTimer = setTimeout(function () { savedTimer = null; refreshList(); }, 400);
  }

  function onFollowEvent(ev) {
    if (ev && ev.type === "saved") { onSavedEvent(ev); return; }
    if (!ev || ev.type !== "focus" || ev.source !== "app" || !ev.key) return;
    if (ev.kind === "hover" && !lsFlag(FOLLOW_HOVER_KEY)) return;
    if (state.row && state.row.key === ev.key && (!ev.locale || ev.locale === state.locale)) return;
    var locales = (state.lite && state.lite.locales) || [];
    if (ev.locale && ev.locale !== state.locale && (!locales.length || locales.indexOf(ev.locale) >= 0 ||
        locales.some(function (l) { return l && l.code === ev.locale; }))) {
      state.locale = ev.locale;
    }
    state.deepKey = ev.key;
    state.query = ev.key;
    state.only = "all";
    state.offset = 0;
    state.row = null;
    render();
  }

  function statusOptions() {
    return [
      { value: "needs_review", label: uiT("filterNeedsReview", "needs review") },
      { value: "all", label: uiT("filterAll", "all statuses") },
      { value: "missing", label: uiT("filterMissing", "missing") },
      { value: "stale", label: uiT("filterStale", "stale") },
      { value: "machine", label: uiT("filterMachine", "machine") },
      { value: "human", label: uiT("filterHuman", "human") },
      { value: "agent", label: uiT("filterAgent", "agent") },
      { value: "imported", label: uiT("filterImported", "imported") },
      { value: "low_score", label: uiT("filterLowScore", "low score") },
      { value: "has_findings", label: uiT("filterHasProblems", "has problems") },
      { value: "untranslated", label: uiT("filterUntranslated", "untranslated") },
      { value: "verified", label: uiT("filterVerified", "verified") },
      { value: "pre_translated", label: uiT("filterPreTranslated", "pre-translated") },
    ];
  }

  function statusLabel(status) {
    if (!status) return "";
    var hit = statusOptions().filter(function (item) { return item.value === status; })[0];
    return hit ? hit.label : status;
  }

  function domainChoices(lite) {
    var names = (lite.namespaces || []).map(function (item) { return item.name; });
    var seen = {};
    var out = [];
    function add(value, label, kind) {
      if (seen[value]) return;
      seen[value] = true;
      out.push({ value: value, label: label, kind: kind });
    }
    add("__all__", "All", "all");
    names.forEach(function (name) {
      var parts = name.split("/");
      for (var i = 1; i < parts.length; i += 1) {
        var prefix = parts.slice(0, i).join("/");
        add("prefix:" + prefix, prefix.replace(/\//g, "."), "prefix");
      }
      add("ns:" + name, name.replace(/\//g, "."), "ns");
    });
    return out;
  }

  function currentDomainValue() {
    if (state.nsPrefix) return "prefix:" + state.nsPrefix;
    if (state.namespace === "__all__") return "__all__";
    return "ns:" + state.namespace;
  }

  function applyDomainValue(value) {
    state.offset = 0;
    if (value === "__all__") {
      state.namespace = "__all__";
      state.nsPrefix = "";
      return;
    }
    if (value.indexOf("prefix:") === 0) {
      state.nsPrefix = value.slice("prefix:".length);
      state.namespace = "__all__";
      return;
    }
    if (value.indexOf("ns:") === 0) {
      state.namespace = value.slice("ns:".length);
      state.nsPrefix = "";
    }
  }

  function toolbar() {
    var bar = el("div", "toolbar");
    var lite = state.lite || {};

    var lang = document.createElement("select");
    lang.setAttribute("aria-label", uiT("ed_lang_aria", "Language"));
    visibleLocales(lite).forEach(function (locale) {
      var frozen = (lite.frozenLocales || []).indexOf(locale) >= 0;
      var option = el("option", "", localeLabel(locale)
        + (frozen ? " " + uiT("ed_frozen_suffix", "[frozen]") : ""));
      option.value = locale;
      if (locale === state.locale) option.selected = true;
      lang.appendChild(option);
    });
    lang.addEventListener("change", function () {
      var next = lang.value;
      var frozen = (lite.frozenLocales || []).indexOf(next) >= 0;
      if (frozen && !window.confirm(
        uiT(
          "ed_frozen_confirm",
          "{locale} is frozen (excluded from automatic runs). Open it for manual review anyway?",
        ).replace("{locale}", next)
      )) {
        lang.value = state.locale;
        return;
      }
      state.locale = next;
      state.selected = {};  // the ticks were for texts of the other language (code health D3)
      state.offset = 0;
      state.row = null;
      render();
    });
    bar.appendChild(lang);

    var wfChip = el("a", "wf-chip", "");
    wfChip.href = "/app/workflow";
    wfChip.hidden = true;
    function paintWfChip() {
      var info = state.wfSummary && state.wfSummary.locales && state.wfSummary.locales[state.locale];
      if (!info) { wfChip.hidden = true; return; }
      wfChip.hidden = false;
      wfChip.textContent = uiT("ed_workflow", "Workflow:") + " " + (info.workflow || uiT("ed_wf_none", "none"));
      wfChip.title = uiT(
        "ed_workflow_tip",
        "The workflow that processes this language — open the Workflow page",
      );
    }
    if (state.wfSummary) paintWfChip();
    else {
      apiGet("/api/workflow/summary", {
        project: (document.getElementById("project-select") || {}).value || state.project || "",
      })
        .then(function (d) { if (d && d.ok !== false && !d.error) { state.wfSummary = d; paintWfChip(); } })
        .catch(function () {});
    }
    bar.appendChild(wfChip);

    var collections = lite.collections || [{ name: "messages" }];
    if (collections.length > 1) {
      var cat = document.createElement("select");
      cat.setAttribute("aria-label", uiT("ed_aria_category", "Category"));
      collections.forEach(function (item) {
        var option = el("option", "", item.name);
        option.value = item.name;
        if (item.name === state.collection) option.selected = true;
        cat.appendChild(option);
      });
      cat.addEventListener("change", function () {
        state.collection = cat.value;
        state.offset = 0;
        state.row = null;
        render();
      });
      bar.appendChild(cat);
    }

    var domainChoiceList = domainChoices(lite);
    var domain = document.createElement("select");
    domain.setAttribute("aria-label", uiT("ed_aria_section", "Section"));
    var domainVal = currentDomainValue();
    domainChoiceList.forEach(function (item) {
      var option = el("option", "", item.label);
      option.value = item.value;
      if (item.value === domainVal) option.selected = true;
      domain.appendChild(option);
    });
    domain.addEventListener("change", function () {
      applyDomainValue(domain.value);
      refreshList();
    });
    if (domainChoiceList.length > 1) bar.appendChild(domain);

    var only = document.createElement("select");
    only.id = "editor-only";
    only.setAttribute("aria-label", uiT("ed_aria_status", "Status"));
    statusOptions().forEach(function (item) {
      var option = el("option", "", item.label);
      option.value = item.value;
      if (item.value === state.only) option.selected = true;
      only.appendChild(option);
    });
    only.addEventListener("change", function () {
      state.only = only.value;
      state.offset = 0;
      paintChips();
      refreshList();
    });
    bar.appendChild(only);
    bar.appendChild(searchControl());

    if (window.LLMHelp) bar.appendChild(window.LLMHelp.helpBtn("editor:filters"));

    var stats = el("span", "editor-count", "");
    stats.id = "editor-count";
    bar.appendChild(stats);
    return bar;
  }

  function searchControl() {
    var search = el("div", "search");
    var input = document.createElement("input");
    input.type = "search";
    input.id = "editor-search";
    input.placeholder = uiT("ed_search_ph", "search…");
    input.value = state.query;
    input.setAttribute("aria-label", uiT("ed_aria_search", "Search"));
    var toggle = el("button", "search-toggle", "▾");
    toggle.type = "button";
    toggle.setAttribute("aria-label", uiT("ed_aria_search_opts", "Search options"));
    var panel = el("div", "search-panel");
    panel.id = "editor-search-panel";
    function setOpen(open) {
      panel.classList.toggle("is-open", !!open);
      if (!open) state.searchSuppressFocus = true;
    }
    function isOpen() {
      return panel.classList.contains("is-open");
    }
    toggle.addEventListener("click", function (event) {
      event.preventDefault();
      event.stopPropagation();
      setOpen(!isOpen());
    });
    input.addEventListener("focus", function () {
      if (state.searchSuppressFocus) {
        state.searchSuppressFocus = false;
        return;
      }
      setOpen(true);
    });
    input.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        event.preventDefault();
        setOpen(false);
        input.blur();
      }
      if (event.key === "Enter") {
        event.preventDefault();
        runSearch();
      }
    });
    panel.appendChild(el("div", "search-panel-label", uiT("ed_search_mode", "Search mode")));
    var modes = el("div", "search-modes");
    [
      { value: "exact", label: uiT("ed_mode_exact", "Exact — literal substring") },
      { value: "regexp", label: uiT("ed_mode_regexp", "Regexp — pattern") },
      { value: "approx", label: uiT("ed_mode_fuzzy", "Fuzzy — all query words (server-side)") },
      { value: "semantic", label: uiT("ed_mode_semantic", "Semantic — unavailable (embeddings parked)"), disabled: true },
    ].forEach(function (item) {
      var label = el("label", "search-mode", item.label);
      var radio = document.createElement("input");
      radio.type = "radio";
      radio.name = "editor-search-mode";
      radio.value = item.value;
      radio.checked = state.mode === item.value;
      if (item.disabled) {
        radio.disabled = true;
        label.className += " is-disabled";
      } else {
        radio.addEventListener("change", function () {
          state.mode = item.value;
        });
      }
      label.insertBefore(radio, label.firstChild);
      modes.appendChild(label);
    });
    panel.appendChild(modes);
    var fields = el("div", "search-fields");
    ["key", "source", "translation", "notes"].forEach(function (name) {
      var label = el("label", "", name);
      var box = document.createElement("input");
      box.type = "checkbox";
      box.checked = !!state.fields[name];
      box.addEventListener("change", function () {
        state.fields[name] = box.checked;
        refreshList();
      });
      label.insertBefore(box, label.firstChild);
      fields.appendChild(label);
    });
    panel.appendChild(fields);
    var goRow = el("div", "search-go");
    var go = el("button", "btn btn-primary", uiT("ed_go", "Go"));
    go.type = "button";
    function runSearch() {
      state.query = input.value;
      state.offset = 0;
      setOpen(false);
      refreshList();
    }
    go.addEventListener("click", runSearch);
    input.addEventListener("change", runSearch);
    goRow.appendChild(go);
    panel.appendChild(goRow);
    var error = el("p", "search-error");
    error.id = "search-error";
    panel.appendChild(error);
    search.appendChild(input);
    search.appendChild(toggle);
    search.appendChild(panel);

    if (!root.__LLM_SEARCH_OUTSIDE__) {
      root.__LLM_SEARCH_OUTSIDE__ = true;
      document.addEventListener("mousedown", function (event) {
        var panelEl = document.getElementById("editor-search-panel");
        var searchEl = panelEl && panelEl.parentElement;
        if (!panelEl || !panelEl.classList.contains("is-open")) return;
        if (searchEl && searchEl.contains(event.target)) return;
        panelEl.classList.remove("is-open");
        state.searchSuppressFocus = true;
      });
      document.addEventListener("keydown", function (event) {
        if (event.key !== "Escape") return;
        var panelEl = document.getElementById("editor-search-panel");
        if (!panelEl || !panelEl.classList.contains("is-open")) return;
        panelEl.classList.remove("is-open");
        state.searchSuppressFocus = true;
      });
    }
    return search;
  }

  ED.FOLLOW_KEY = FOLLOW_KEY;
})(window);
