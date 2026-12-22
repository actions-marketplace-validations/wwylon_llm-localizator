(function () {
  // Hardcoded-string findings (W5): hits of the stored scan, grouped by file, with a tier filter, an explain drill-down
  // (explain-scan op) and accept / ignore through scan-decide. Loading the page never scans; "Run a scan" does a
  // static scan (agent-hardcoded without --llm).
  var page = document.getElementById("page");
  var root = document.getElementById("page-body");
  if (!page || page.dataset.page !== "hardcoded" || !root) return;

  var TIERS = ["high", "medium", "low", "all"];
  var PAGE = 500;
  var state = {
    hits: [], tier: "high", showDecided: false, data: null, offset: 0, filteredTotal: 0,
    changedOnly: false,
  };

  (function attachHelp() {
    var head = document.querySelector("#page .page-head");
    if (head && window.LLMHelp && !head.querySelector(".help-trigger")) {
      head.appendChild(window.LLMHelp.helpBtn("hardcoded:general"));
    }
  })();

  function uiT(key, fallback) {
    return (window.uiT || function (k, f) { return f != null ? f : k; })(key, fallback);
  }

  function el(tag, className, text) { return window.uiEl(tag, className, text); }

  function project() {
    var select = document.getElementById("project-select");
    return select && select.value ? select.value : "";
  }

  function apiGet(path, params) {
    return window.LLMApi.apiGet(path, params);
  }

  function opPost(command, body) {
    body.project = project();
    return window.LLMApi.apiPost("/api/ops/" + command, body);
  }

  function button(label, cls, handler) {
    var btn = el("button", "btn " + (cls || ""), label);
    btn.type = "button";
    btn.addEventListener("click", handler);
    return btn;
  }

  function tierLabel(tier) {
    return ({
      high: uiT("hc_tier_high"), medium: uiT("hc_tier_medium"),
      low: uiT("hc_tier_low"), all: uiT("hc_tier_all"),
    })[tier] || tier;
  }

  function decisionLabel(decision) {
    return ({
      accepted: uiT("dash_scan_accepted", "Accepted"), applied: uiT("dash_scan_applied", "Applied"),
      ignored: uiT("dash_scan_ignored", "Ignored"),
    })[decision] || decision;
  }

  function runScan(btn) {
    btn.disabled = true;
    btn.textContent = uiT("dash_scan_running", "Scanning…");
    var body = { format: "json", refresh: true };
    if (state.changedOnly) body.changed_only = true;
    opPost("agent-hardcoded", body).then(function (res) {
      if (!res || res.ok === false) {
        btn.disabled = false;
        btn.textContent = (res && (res.error || res.summary)) || uiT("hc_scan_failed", "Scan failed");
        return;
      }
      load();
    }).catch(function (err) {
      btn.disabled = false;
      btn.textContent = String(err);
    });
  }

  function changedOnlyLabel() {
    var lab = el("label", "op-check hc-changed-only");
    var box = el("input", "");
    box.type = "checkbox";
    box.checked = state.changedOnly;
    box.addEventListener("change", function () { state.changedOnly = box.checked; });
    lab.appendChild(box);
    lab.appendChild(document.createTextNode(" " + uiT(
      "hc_changed_only",
      "Changed files only (git working tree + staged)",
    )));
    lab.title = uiT(
      "hc_changed_only_tip",
      "Same as agent-hardcoded --changed-only. Needs a git checkout with changes.",
    );
    return lab;
  }

  function decide(action, chosen, status) {
    var ids = chosen.map(function (h) { return h.id; });
    if (!ids.length) return;
    opPost("scan-decide", { action: action, ids: ids }).then(function (res) {
      status.textContent = (res && (res.summary || res.error)) || "";
      if (!res || !res.ok) return;
      var applied = res.data && res.data.applied ? "applied" : "accepted";
      chosen.forEach(function (h) {
        h.decision = action === "reset" ? null : (action === "accept" ? applied : "ignored");
      });
      paint();
    }).catch(function (err) { status.textContent = String(err); });
  }

  function tierWhy(tier) {
    return ({
      high: uiT("hc_x_tier_high", "Shown in a known UI place: a label, button, title or message."),
      medium: uiT("hc_x_tier_medium", "Probably shown to users, but the position is less certain."),
      low: uiT("hc_x_tier_low", "Reads like a sentence, but it is outside any known UI place."),
    })[tier] || "";
  }

  function stateLabel(state) {
    if (state === "reported") return uiT("hc_x_state_reported", "Reported");
    if (/^brand/.test(state || "")) return uiT("hc_x_state_brand", "Brand name: not reported");
    if (/directive/.test(state || "")) return uiT("hc_x_state_ignored", "Hidden by an l10n-ignore comment");
    return state || "";
  }

  function section(title) {
    var box = el("section", "hc-x-section");
    box.appendChild(el("div", "section-label", title));
    return box;
  }

  function codeBlock(data) {
    var pre = el("pre", "hc-code");
    (data.context || []).forEach(function (row) {
      var line = el("span", "hc-code-line" + (row.line === data.line ? " is-hit" : ""));
      line.appendChild(el("span", "hc-code-no", String(row.line)));
      line.appendChild(el("span", "hc-code-text", row.code || " "));
      pre.appendChild(line);
    });
    if (!pre.childNodes.length && data.source) pre.appendChild(el("span", "hc-code-text", data.source));
    return pre;
  }

  function promptBox(text) {
    var box = section(uiT("hc_x_prompt", "Prompt for AI agent"));
    box.classList.add("hc-x-prompt");
    box.appendChild(el("p", "field-hint", uiT("hc_x_prompt_hint",
      "Paste it into your coding agent (Claude Code, Cursor, …). The agent moves the text into the catalogue, " +
      "or marks it as not shown to users.")));
    var area = el("textarea", "settings-mono hc-x-prompt-text");
    area.readOnly = true;
    area.value = text;
    area.rows = Math.min(18, text.split("\n").length + 1);
    box.appendChild(area);
    var copy = button(uiT("hc_x_copy", "Copy"), "btn-primary", function () {
      var done = function () { copy.textContent = uiT("hc_x_copied", "Copied"); };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () { area.select(); document.execCommand("copy"); done(); });
      } else { area.select(); document.execCommand("copy"); done(); }
    });
    box.appendChild(copy);
    return box;
  }

  // One prompt for every finding the current filter shows (the server caps it; the hint says how many).
  function batchPrompt(btn) {
    var host = document.getElementById("hc-batch-prompt");
    if (host && host.childNodes.length) { host.replaceChildren(); return; }
    btn.disabled = true;
    var params = { project: project(), prompt: "1" };
    if (state.tier && state.tier !== "all") params.confidence = state.tier;
    if (!state.showDecided) params.decided = "hide";
    apiGet("/api/scan/hits", params).then(function (res) {
      btn.disabled = false;
      host = document.getElementById("hc-batch-prompt");
      if (!host || !res || res.ok === false || !res.prompt) return;
      var box = promptBox(res.prompt);
      box.insertBefore(el("p", "field-hint", uiT("hc_x_prompt_batch",
        "Covers {n} of the {total} findings shown. When the agent is done, scan again for the next batch.")
        .replace("{n}", String(res.count)).replace("{total}", String(res.total))), box.children[2]);
      host.replaceChildren(box);
      var area = box.querySelector("textarea");
      if (area) { area.focus(); area.select(); }
    }).catch(function () { btn.disabled = false; });
  }

  function explanation(hit, data, focusPrompt) {
    var wrap = el("div", "hc-x");
    var code = section(uiT("hc_x_code", "Code"));
    code.appendChild(el("div", "field-hint settings-mono", data.file + ":" + data.line));
    code.appendChild(codeBlock(data));
    wrap.appendChild(code);

    var mine = (data.hits || []).filter(function (h) { return h.text === hit.text; });
    var why = section(uiT("hc_x_why", "Why it was reported"));
    var listed = mine.length ? mine : (data.hits || []);
    if (!listed.length) listed = [{ text: hit.text, confidence: hit.confidence, state: "reported", reason: hit.reason || "" }];
    listed.forEach(function (h) {
      var row = el("div", "hc-x-why");
      row.appendChild(el("span", "settings-badge hc-tier-" + (h.confidence || "medium"), tierLabel(h.confidence || "medium")));
      row.appendChild(el("span", "", " " + JSON.stringify(h.text) + " · " + stateLabel(h.state)));
      why.appendChild(row);
      why.appendChild(el("p", "", tierWhy(h.confidence || "medium")));
      if (h.reason) {
        var note = el("p", "field-hint");
        note.appendChild(el("strong", "", uiT("hc_x_note", "Scanner note:") + " "));
        note.appendChild(document.createTextNode(h.reason));
        why.appendChild(note);
      }
    });
    if (!(data.hits || []).length) {
      var last = (data.steps || [])[data.steps.length - 1] || {};
      why.appendChild(el("p", "field-hint", last.step && last.step !== "language"
        ? uiT("hc_x_no_recheck", "The scanner could not check this line again:") + " " + last.verdict
        : uiT("hc_x_no_hit", "The current code no longer has this text on this line. Scan again.")));
    }
    wrap.appendChild(why);

    if ((data.literals || []).length) {
      var others = section(uiT("hc_x_others", "Other texts on this line (not reported)"));
      var ul = el("ul", "hc-x-list");
      data.literals.forEach(function (lit) {
        var li = el("li", "");
        li.appendChild(el("code", "", JSON.stringify(lit.text)));
        li.appendChild(el("span", "field-hint", " — " + lit.verdict));
        ul.appendChild(li);
      });
      others.appendChild(ul);
      wrap.appendChild(others);
    }

    if ((data.steps || []).length) {
      var det = el("details", "hc-x-steps");
      det.appendChild(el("summary", "", uiT("hc_x_steps", "Scanner steps")));
      data.steps.forEach(function (s) { det.appendChild(el("div", "field-hint settings-mono", s.step + ": " + s.verdict)); });
      wrap.appendChild(det);
    }

    var promptEl = null;
    if (data.prompt) {
      promptEl = promptBox(data.prompt);
      wrap.appendChild(promptEl);
    }
    return { node: wrap, prompt: promptEl };
  }

  function explain(hit, host, btn, focusPrompt) {
    if (host.childNodes.length && host.dataset.mode === (focusPrompt ? "prompt" : "explain")) {
      host.replaceChildren();
      host.dataset.mode = "";
      return;
    }
    btn.disabled = true;
    opPost("explain-scan", { file: hit.file, line: String(hit.line), text: hit.text,
      confidence: hit.confidence || "" }).then(function (res) {
      btn.disabled = false;
      var data = res && res.data;
      if (!res || res.ok === false || !data) {
        host.replaceChildren(el("p", "empty-state", (res && (res.error || res.summary)) || uiT("hc_load_failed", "Could not load findings.")));
        return;
      }
      var built = explanation(hit, data, focusPrompt);
      host.replaceChildren(built.node);
      host.dataset.mode = focusPrompt ? "prompt" : "explain";
      if (focusPrompt && built.prompt) {
        built.prompt.scrollIntoView({ block: "nearest" });
        var area = built.prompt.querySelector("textarea");
        if (area) { area.focus(); area.select(); }
      }
    }).catch(function (err) {
      btn.disabled = false;
      host.replaceChildren(el("p", "empty-state", String(err)));
    });
  }

  function shownHits() {
    return state.hits.filter(function (h) {
      if (state.tier !== "all" && (h.confidence || "medium") !== state.tier) return false;
      if (!state.showDecided && h.decision) return false;
      return true;
    });
  }

  function filterBar(status) {
    var bar = el("div", "settings-actions hc-filter");
    bar.setAttribute("role", "group");
    bar.setAttribute("aria-label", uiT("hc_tier_label", "Confidence"));
    // Without "Show decided" the buttons count only what is still waiting, the same set the list shows.
    var data = state.data || {};
    var counts = (!state.showDecided && data.undecided) || data.counts || {};
    TIERS.forEach(function (tier) {
      var n = tier === "all"
        ? (!state.showDecided && data.undecided
          ? Object.keys(data.undecided).reduce(function (s, k) { return s + data.undecided[k]; }, 0)
          : data.total || state.hits.length)
        : (counts[tier] != null ? counts[tier] : 0);
      var btn = button(tierLabel(tier) + " (" + n + ")", state.tier === tier ? "btn-primary" : "", function () {
        state.tier = tier;
        state.offset = 0;
        load();
      });
      btn.dataset.tier = tier;
      btn.setAttribute("aria-pressed", state.tier === tier ? "true" : "false");
      bar.appendChild(btn);
    });
    var lab = el("label", "op-check hc-show-decided");
    var box = el("input", "");
    box.type = "checkbox";
    box.checked = state.showDecided;
    box.addEventListener("change", function () { state.showDecided = box.checked; state.offset = 0; load(); });
    lab.appendChild(box);
    lab.appendChild(document.createTextNode(" " + uiT("hc_show_decided", "Show decided")));
    bar.appendChild(lab);
    bar.appendChild(changedOnlyLabel());
    var rescan = button(uiT("dash_scan_rerun", "Scan again"), "", function () { runScan(rescan); });
    bar.appendChild(rescan);
    if (state.filteredTotal) {
      var all = button(uiT("hc_agent_prompt_all", "Prompt for AI agent: all shown"), "btn-primary hc-prompt-all",
        function () { batchPrompt(all); });
      bar.appendChild(all);
    }
    if (state.offset + state.hits.length < state.filteredTotal) {
      bar.appendChild(button(uiT("hc_load_more", "Load more"), "", function () {
        state.offset += PAGE;
        load({ append: true });
      }));
    }
    bar.appendChild(status);
    return bar;
  }

  function fileTable(file, hits, status) {
    var card = el("div", "settings-card hc-file");
    card.dataset.file = file;
    var head = el("div", "settings-card-head settings-card-title-row");
    head.appendChild(el("div", "section-label settings-mono", file));
    head.appendChild(el("span", "settings-badge", String(hits.length)));
    var pending = hits.filter(function (h) { return !h.decision; });
    if (pending.length > 1) {
      head.appendChild(button(uiT("hc_accept_file", "Accept all in file"), "", function () {
        decide("accept", pending, status);
      }));
      head.appendChild(button(uiT("hc_ignore_file", "Ignore all in file"), "", function () {
        decide("ignore", pending, status);
      }));
    }
    card.appendChild(head);
    var table = el("table", "settings-table hc-table");
    var thead = document.createElement("thead");
    var hr = document.createElement("tr");
    [uiT("hc_col_line", "Line"), uiT("hc_col_text", "Text"), uiT("hc_col_tier", "Confidence"),
      uiT("hc_col_decision", "Decision"), ""].forEach(function (label) { hr.appendChild(el("th", "", label)); });
    thead.appendChild(hr);
    table.appendChild(thead);
    var body = document.createElement("tbody");
    hits.forEach(function (h) {
      var tr = document.createElement("tr");
      tr.className = "hc-row" + (h.decision === "ignored" ? " hit-ignored" : "");
      tr.dataset.id = h.id;
      tr.appendChild(el("td", "settings-mono", String(h.line)));
      var text = el("td", "hc-text");
      text.appendChild(el("span", "", JSON.stringify(h.text)));
      if (h.existing_key) {
        text.appendChild(el("span", "field-hint", " " + uiT("op_reuse_key", "reuse {key}").replace("{key}", h.existing_key)));
      }
      tr.appendChild(text);
      var tier = el("td", "");
      tier.appendChild(el("span", "settings-badge hc-tier-" + (h.confidence || "medium"), tierLabel(h.confidence || "medium")));
      tr.appendChild(tier);
      tr.appendChild(el("td", "", h.decision ? decisionLabel(h.decision) : "—"));
      var acts = el("td", "hc-actions");
      var detail = document.createElement("tr");
      detail.className = "hc-explain";
      var detailCell = el("td", "");
      detailCell.colSpan = 5;
      detail.appendChild(detailCell);
      var why = button(uiT("hc_explain", "Explain"), "hc-explain-btn", function () { explain(h, detailCell, why); });
      acts.appendChild(why);
      var ask = button(uiT("hc_agent_prompt", "Prompt for AI agent"), "hc-prompt-btn", function () {
        explain(h, detailCell, ask, true);
      });
      acts.appendChild(ask);
      if (!h.decision) {
        acts.appendChild(button(uiT("hc_accept", "Accept"), "", function () { decide("accept", [h], status); }));
        acts.appendChild(button(uiT("hc_ignore", "Ignore"), "", function () { decide("ignore", [h], status); }));
      } else if (h.decision !== "applied") {
        acts.appendChild(button(uiT("hc_reset", "Undo"), "", function () { decide("reset", [h], status); }));
      }
      tr.appendChild(acts);
      body.appendChild(tr);
      body.appendChild(detail);
    });
    table.appendChild(body);
    card.appendChild(table);
    return card;
  }

  function emptyState() {
    var card = el("div", "settings-card hc-empty");
    card.appendChild(el("p", "empty-state", uiT("dash_scan_none", "No scan yet.")));
    card.appendChild(el("p", "field-hint", uiT(
      "dash_scan_none_hint",
      "A scan finds user-visible text in the source that is not in the catalogue yet. It reads files only.")));
    card.appendChild(changedOnlyLabel());
    var btn = button(uiT("dash_scan_run", "Run a scan"), "btn-primary hc-scan-run", function () { runScan(btn); });
    card.appendChild(btn);
    return card;
  }

  function paint() {
    root.replaceChildren();
    var data = state.data || {};
    if (!data.cached) {
      root.appendChild(emptyState());
      return;
    }
    var status = el("span", "field-hint hc-status", "");
    var shownN = state.filteredTotal || state.hits.length;
    var summary = el("p", "field-hint hc-summary", uiT("hc_summary", "{n} findings in {files} files scanned")
      .replace("{n}", String(shownN)).replace("{files}", String(data.filesScanned || 0)) +
      (data.stale ? " · " + uiT("hc_stale", "source changed since the last scan") : ""));
    root.appendChild(summary);
    root.appendChild(el("p", "field-hint hc-intro", uiT(
      "hc_intro", "These are texts in your source code that are not in the catalogue. Accept marks one for localization, Ignore hides it. Neither edits your code.")));
    root.appendChild(filterBar(status));
    var batch = el("div", "hc-batch-prompt");
    batch.id = "hc-batch-prompt";
    root.appendChild(batch);
    var shown = shownHits();
    if (!shown.length) {
      root.appendChild(el("p", "empty-state", uiT("hc_none_in_tier", "Nothing to decide in this filter.")));
      return;
    }
    var byFile = {};
    var order = [];
    shown.forEach(function (h) {
      if (!byFile[h.file]) { byFile[h.file] = []; order.push(h.file); }
      byFile[h.file].push(h);
    });
    order.forEach(function (file) { root.appendChild(fileTable(file, byFile[file], status)); });
  }

  function load(opts) {
    opts = opts || {};
    var params = {
      project: project(),
      offset: String(state.offset || 0),
      limit: String(PAGE),
    };
    if (state.tier && state.tier !== "all") params.confidence = state.tier;
    if (!state.showDecided) params.decided = "hide";
    return apiGet("/api/scan/hits", params).then(function (data) {
      if (!data || data.ok === false) {
        root.replaceChildren(el("p", "empty-state", (data && data.error) || uiT("hc_load_failed", "Could not load findings.")));
        return;
      }
      state.data = data;
      state.filteredTotal = data.filteredTotal != null ? data.filteredTotal : (data.hits || []).length;
      if (opts.append) {
        state.hits = state.hits.concat(data.hits || []);
      } else {
        state.hits = data.hits || [];
      }
      if (state.tier !== "all" && !state.hits.length && state.filteredTotal === 0 &&
          data.total > 0) {
        state.tier = "all";
        state.offset = 0;
        return load();
      }
      paint();
    }).catch(function () {
      root.replaceChildren(el("p", "empty-state", uiT("hc_load_failed", "Could not load findings.")));
    });
  }

  var select = document.getElementById("project-select");
  if (select) select.addEventListener("change", load);
  document.addEventListener("llm-ui-locale", function () {
    if (state.data) paint();
  });
  load();
})();
