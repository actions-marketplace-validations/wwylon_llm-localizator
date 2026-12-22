/* Guidance on every page:
   - the next-step bar: the first unfinished `guide` step, one line, with a link;
   - the Help panel (sidebar "Help", or the ? key): this page's help, the people's guide
     (`llm-localizator help human`, served by /api/help-guide, so web and CLI never drift),
     and a paste-ready instruction for a coding agent. */
(function () {
  "use strict";

  function uiT(key, fallback) {
    return (window.uiT || function (k, f) { return f != null ? f : k; })(key, fallback);
  }

  function el(tag, className, text) { return window.uiEl(tag, className, text); }

  function project() {
    var sel = document.getElementById("project-select");
    return (sel && sel.value) || "";
  }

  function href(path) {
    if (window.uiLocale && window.uiLocale.withLocale) {
      return window.uiLocale.withLocale(path, window.uiLocale.current || "en");
    }
    return path;
  }

  function fill(text, vars) {
    Object.keys(vars || {}).forEach(function (k) {
      text = text.split("{" + k + "}").join(String(vars[k]));
    });
    return text;
  }

  // ---- next-step bar -------------------------------------------------------
  var CACHE_MS = 60000;

  function cached(proj) {
    try {
      var raw = sessionStorage.getItem("llm_guide_" + proj);
      if (!raw) return null;
      var hit = JSON.parse(raw);
      return Date.now() - hit.at < CACHE_MS ? hit.data : null;
    } catch (e) { return null; }
  }

  function remember(proj, data) {
    try { sessionStorage.setItem("llm_guide_" + proj, JSON.stringify({ at: Date.now(), data: data })); } catch (e) { /* private mode */ }
  }

  function paintBar(data) {
    var bar = document.getElementById("next-step");
    if (!bar || !data || !data.steps || data.next == null) return;
    var step = data.steps.filter(function (s) { return s.id === data.next; })[0];
    if (!step) return;
    bar.replaceChildren();
    bar.appendChild(el("span", "next-step-label", uiT("next_step_label", "Next step")));
    var title = uiT("guide_" + step.id, step.title || step.id);
    var detail = step.detail_key ? uiT(step.detail_key, step.detail || "") : (step.detail || "");
    detail = fill(detail, step.detail_vars);
    var text = el("span", "next-step-text");
    text.appendChild(el("strong", "", title));
    // First sentence only: the bar is a pointer, the full text lives on Home.
    var first = detail.split(/(?<=\.)\s/)[0] || "";
    if (first) text.appendChild(document.createTextNode(" — " + first));
    bar.appendChild(text);
    var go = el("a", "next-step-go", uiT("next_step_go", "Go →"));
    go.href = href(step.web || "/app");
    bar.appendChild(go);
    if (step.cli) {
      var cli = el("code", "next-step-cli", step.cli);
      cli.title = uiT("dash_or_terminal", "or in a terminal: ") + step.cli;
      bar.appendChild(cli);
    }
    bar.hidden = false;
  }

  function loadBar() {
    if (!document.getElementById("next-step")) return;
    var proj = project();
    if (!proj || !(window.LLMApi && LLMApi.apiPost)) return;
    var hit = cached(proj);
    if (hit) return paintBar(hit);
    LLMApi.apiPost("/api/ops/guide", { project: proj, skip_provider: true, skip_validate: true })
      .then(function (res) {
        if (res && res.data) {
          remember(proj, res.data);
          paintBar(res.data);
        }
      }).catch(function () {});
  }

  // ---- Help panel ----------------------------------------------------------
  // A centred dialog: contents on the left, one section of the people's guide on the right.
  // The guide is Markdown (llm_localizator/help/human[.<lang>].md); the agent guide stays in
  // the CLI and MCP (`llm-localizator help agent`), where agents read it.
  var guideCache = {};

  // Inline Markdown: `code`, **bold**, *italic*, [text](url). Built with DOM nodes only.
  function appendInline(host, text) {
    var re = /(`[^`]+`)|(\*\*[^*]+\*\*)|(\*[^*\s][^*]*\*)|(\[[^\]]+\]\([^)\s]+\))/g;
    var last = 0;
    var m;
    while ((m = re.exec(text)) !== null) {
      if (m.index > last) host.appendChild(document.createTextNode(text.slice(last, m.index)));
      var tok = m[0];
      if (m[1]) {
        host.appendChild(el("code", "", tok.slice(1, -1)));
      } else if (m[2]) {
        var b = el("strong");
        appendInline(b, tok.slice(2, -2));
        host.appendChild(b);
      } else if (m[3]) {
        var i = el("em");
        appendInline(i, tok.slice(1, -1));
        host.appendChild(i);
      } else {
        var parts = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(tok);
        var url = parts[2];
        if (/^(https?:|\/|#)/.test(url)) {
          var a = el("a", "", parts[1]);
          a.href = url;
          if (/^https?:/.test(url)) { a.target = "_blank"; a.rel = "noopener"; }
          host.appendChild(a);
        } else {
          host.appendChild(el("code", "", parts[1]));
        }
      }
      last = m.index + tok.length;
    }
    if (last < text.length) host.appendChild(document.createTextNode(text.slice(last)));
    return host;
  }

  function tableCells(line) {
    return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(function (c) { return c.trim(); });
  }

  // Block Markdown: headings, paragraphs, lists (incl. "- [ ]" checklists), quotes, fenced
  // code, pipe tables. HTML comments (generated-block markers) are dropped.
  function renderMarkdown(host, text) {
    var lines = text.replace(/<!--[\s\S]*?-->/g, "").replace(/\r/g, "").split("\n");
    var i = 0;
    function isBlank(l) { return !l || !l.trim(); }
    function startsBlock(l) {
      return /^(#{1,6} |```|> |\s*[-*] |\s*\d+\. |\|)/.test(l);
    }
    while (i < lines.length) {
      var line = lines[i];
      if (isBlank(line)) { i++; continue; }
      var h = /^(#{1,6}) (.*)$/.exec(line);
      if (h) {
        var level = Math.min(6, h[1].length + 1);
        host.appendChild(appendInline(el("h" + level, "help-md-h"), h[2]));
        i++;
        continue;
      }
      if (/^```/.test(line)) {
        var code = [];
        i++;
        while (i < lines.length && !/^```/.test(lines[i])) code.push(lines[i++]);
        i++;
        var pre = el("pre", "help-md-code");
        pre.appendChild(el("code", "", code.join("\n")));
        host.appendChild(pre);
        continue;
      }
      if (/^\|/.test(line)) {
        var rows = [];
        while (i < lines.length && /^\|/.test(lines[i])) rows.push(lines[i++]);
        var table = el("table", "help-md-table");
        var head = tableCells(rows[0]);
        var thead = el("thead");
        var hr = el("tr");
        head.forEach(function (c) { hr.appendChild(appendInline(el("th"), c)); });
        thead.appendChild(hr);
        table.appendChild(thead);
        var tbody = el("tbody");
        rows.slice(1).forEach(function (r) {
          if (/^\|?\s*:?-{2,}/.test(r.replace(/^\|/, "").trim())) return;
          var tr = el("tr");
          tableCells(r).forEach(function (c) { tr.appendChild(appendInline(el("td"), c)); });
          tbody.appendChild(tr);
        });
        table.appendChild(tbody);
        var wrap = el("div", "help-md-table-wrap");
        wrap.appendChild(table);
        host.appendChild(wrap);
        continue;
      }
      if (/^> /.test(line)) {
        var quote = [];
        while (i < lines.length && /^>/.test(lines[i])) quote.push(lines[i++].replace(/^>\s?/, ""));
        host.appendChild(appendInline(el("blockquote", "help-md-quote"), quote.join(" ")));
        continue;
      }
      var li = /^(\s*)([-*]|\d+\.) (.*)$/.exec(line);
      if (li) {
        var ordered = /\d/.test(li[2]);
        var list = el(ordered ? "ol" : "ul", "help-md-list");
        var baseIndent = li[1].length;
        var current = null;
        var sub = null;
        while (i < lines.length && !isBlank(lines[i])) {
          var m2 = /^(\s*)([-*]|\d+\.) (.*)$/.exec(lines[i]);
          if (m2 && m2[1].length <= baseIndent) {
            var itemText = m2[3];
            current = el("li");
            var task = /^\[( |x)\] (.*)$/.exec(itemText);
            if (task) {
              current.className = "help-md-task";
              var box = el("input");
              box.type = "checkbox";
              box.disabled = true;
              box.checked = task[1] === "x";
              current.appendChild(box);
              current.appendChild(document.createTextNode(" "));
              itemText = task[2];
            }
            appendInline(current, itemText);
            list.appendChild(current);
            sub = null;
          } else if (m2 && current) {
            if (!sub) {
              sub = el(/\d/.test(m2[2]) ? "ol" : "ul", "help-md-list");
              current.appendChild(sub);
            }
            sub.appendChild(appendInline(el("li"), m2[3]));
          } else if (current) {
            var target = sub ? sub.lastChild : current;
            target.appendChild(document.createTextNode(" "));
            appendInline(target, lines[i].trim());
          }
          i++;
        }
        host.appendChild(list);
        continue;
      }
      var para = [];
      while (i < lines.length && !isBlank(lines[i]) && !(para.length && startsBlock(lines[i]))) {
        para.push(lines[i++].trim());
      }
      host.appendChild(appendInline(el("p", "help-md-p"), para.join(" ")));
    }
    return host;
  }

  // "# Title" + intro, then "## " sections.
  function splitGuide(text) {
    var parts = text.replace(/\r/g, "").split(/\n(?=## )/);
    var intro = parts.shift() || "";
    var title = (/^# (.*)$/m.exec(intro) || [])[1] || "";
    return {
      title: title,
      intro: intro.replace(/^# .*\n?/, "").trim(),
      sections: parts.map(function (p) {
        var nl = p.indexOf("\n");
        return {
          heading: p.slice(0, nl < 0 ? p.length : nl).replace(/^##\s*/, ""),
          body: nl < 0 ? "" : p.slice(nl + 1).trim(),
        };
      }),
    };
  }

  function renderGuide(toc, view, text) {
    var g = splitGuide(text);
    toc.replaceChildren();
    var items = [];
    if (g.intro) items.push({ heading: uiT("help_panel_intro", "Introduction"), body: g.intro });
    items = items.concat(g.sections);
    function show(idx) {
      view.replaceChildren();
      var item = items[idx];
      view.appendChild(el("h3", "help-md-title", item.heading));
      renderMarkdown(view, item.body);
      view.scrollTop = 0;
      toc.querySelectorAll("button").forEach(function (b, j) {
        b.classList.toggle("is-active", j === idx);
        b.setAttribute("aria-current", j === idx ? "true" : "false");
      });
    }
    items.forEach(function (item, idx) {
      var b = el("button", "help-toc-item", item.heading);
      b.type = "button";
      b.addEventListener("click", function () { show(idx); });
      toc.appendChild(b);
    });
    if (items.length) show(0);
  }

  function uiLang() {
    return (window.uiLocale && window.uiLocale.current) || "en";
  }

  function loadGuide(toc, view) {
    var lang = uiLang();
    if (guideCache[lang]) return renderGuide(toc, view, guideCache[lang]);
    view.replaceChildren(el("p", "empty-state", uiT("usage_loading", "Loading…")));
    LLMApi.apiGet("/api/help-guide", { guide: "human", lang: lang, project: project() }).then(function (res) {
      if (!res || !res.ok) {
        view.replaceChildren(el("p", "empty-state", (res && res.error) || "error"));
        return;
      }
      guideCache[lang] = res.text;
      renderGuide(toc, view, res.text);
    });
  }

  function pageHelpKey() {
    var page = document.getElementById("page");
    var id = page && page.getAttribute("data-page");
    var map = { dashboard: "dashboard:general", editor: "editor:filters", review: "review:general",
      hardcoded: "hardcoded:general" };
    return map[id] || "";
  }

  function closePanel() {
    var overlay = document.getElementById("help-panel");
    if (overlay) overlay.hidden = true;
    var opener = document.getElementById("help-open");
    if (opener) opener.focus();
  }

  function openPanel() {
    var existing = document.getElementById("help-panel");
    if (existing) {
      existing.hidden = false;
      existing.querySelector(".help-dialog-close").focus();
      return;
    }
    var overlay = el("div", "help-overlay");
    overlay.id = "help-panel";
    overlay.addEventListener("mousedown", function (e) { if (e.target === overlay) closePanel(); });
    var dialog = el("div", "help-dialog");
    dialog.setAttribute("role", "dialog");
    dialog.setAttribute("aria-modal", "true");
    dialog.setAttribute("aria-label", uiT("help_panel_title", "Help"));

    var head = el("div", "help-dialog-head");
    head.appendChild(el("h2", "", uiT("help_panel_title", "Help")));
    var key = pageHelpKey();
    if (key) {
      var pageBtn = el("button", "btn", uiT("help_panel_this_page", "Help for this page"));
      pageBtn.type = "button";
      pageBtn.addEventListener("click", function () {
        var load = window.__LLM_ENSURE_HELP ? window.__LLM_ENSURE_HELP() : Promise.resolve();
        load.then(function () { if (window.LLMHelp) window.LLMHelp.showHelp(key); });
      });
      head.appendChild(pageBtn);
    }
    var close = el("button", "btn help-dialog-close", uiT("op_close", "Close"));
    close.type = "button";
    close.addEventListener("click", closePanel);
    head.appendChild(close);
    dialog.appendChild(head);

    var agent = el("div", "help-agent-line");
    agent.appendChild(el("span", "", uiT("help_panel_agent_b",
      "Working with a coding agent? Paste these instructions into it; its edits come back to Home for your approval.")));
    var prompt = uiT("agent_prompt_local",
      "llm-localizator is already installed for this project. Run llm-localizator help agent and follow that guide, then run llm-localizator guide and tell me the next step.");
    var copy = el("button", "btn btn-primary", uiT("help_panel_copy", "Copy instructions for your agent"));
    copy.type = "button";
    copy.title = prompt;
    copy.addEventListener("click", function () {
      var done = function () { copy.textContent = uiT("help_panel_copied", "Copied"); };
      if (navigator.clipboard) navigator.clipboard.writeText(prompt).then(done, done);
    });
    agent.appendChild(copy);
    dialog.appendChild(agent);

    var body = el("div", "help-dialog-body");
    var toc = el("nav", "help-toc");
    toc.setAttribute("aria-label", uiT("help_panel_people", "Guide for people"));
    var view = el("article", "help-view");
    body.appendChild(toc);
    body.appendChild(view);
    dialog.appendChild(body);
    dialog.appendChild(el("p", "help-panel-cli", uiT("help_panel_cli",
      "The same guide in a terminal: llm-localizator help human")));
    overlay.appendChild(dialog);
    document.body.appendChild(overlay);
    overlay.addEventListener("keydown", function (e) { if (e.key === "Escape") closePanel(); });
    loadGuide(toc, view);
    close.focus();
  }

  var helpBtn = document.getElementById("help-open");
  if (helpBtn) helpBtn.addEventListener("click", openPanel);
  document.addEventListener("keydown", function (e) {
    var t = e.target;
    var tag = t && t.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (t && t.isContentEditable)) return;
    if (e.key === "?" && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault();
      openPanel();
    }
  });

  var tries = 0;
  (function wait() {
    if (project()) return loadBar();
    if (tries++ < 40) setTimeout(wait, 150);
  })();
  var sel = document.getElementById("project-select");
  if (sel) sel.addEventListener("change", loadBar);
  window.LLMGuideBar = { reload: loadBar, openHelp: openPanel };
})();
