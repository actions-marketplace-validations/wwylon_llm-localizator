(function (root) {
  function regexpError(pattern) {
    try {
      new RegExp(pattern);
      return "";
    } catch (err) {
      return err && err.message ? err.message : "invalid pattern";
    }
  }

  function editDistance(left, right, maxDist) {
    var a = String(left || "");
    var b = String(right || "");
    var cap = maxDist == null ? -1 : maxDist;
    if (cap >= 0 && Math.abs(a.length - b.length) > cap) return cap + 1;
    var prev = [];
    var i, j;
    for (j = 0; j <= b.length; j += 1) prev[j] = j;
    for (i = 1; i <= a.length; i += 1) {
      var cur = [i];
      var best = cur[0];
      for (j = 1; j <= b.length; j += 1) {
        var cost = a[i - 1] === b[j - 1] ? 0 : 1;
        cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost);
        if (cur[j] < best) best = cur[j];
      }
      if (cap >= 0 && best > cap && i > cap) return cap + 1;
      prev = cur;
    }
    return prev[b.length];
  }

  function fullEditDistance(left, right) {
    return editDistance(left, right, null);
  }

  /** Decide which CAT action a keydown should trigger. Pure for tests. */
  function shortcutAction(event, opts) {
    opts = opts || {};
    var key = event.key || "";
    var ctrl = !!(event.ctrlKey || event.metaKey);
    var alt = !!event.altKey;
    var tag = (opts.targetTag || "").toLowerCase();
    var id = opts.targetId || "";
    var inField = tag === "input" || tag === "textarea" || tag === "select";
    var inTranslation = id === "translation-field" || id.indexOf("plural-") === 0;
    var inSearch = id === "editor-search" || (tag === "input" && opts.targetType === "search");

    if (key === "?" || (ctrl && key === "/")) {
      if (inField && !inTranslation && !opts.helpOpen) return null;
      return "help";
    }
    if (key === "Escape" && opts.helpOpen) return "help";
    if (opts.helpOpen) return null;

    // Save may fire inside the translation field; never from search.
    if ((ctrl && key === "Enter") || (ctrl && (key === "s" || key === "S"))) {
      if (inSearch) return null;
      if (!inField || inTranslation) return "save";
      return null;
    }
    if (key === "Escape") {
      if (inTranslation) return "revert";
      return null;
    }
    // Navigation shortcuts do not fire inside fields.
    if (inField) return null;
    if (alt && key === "ArrowDown") return "next";
    if (alt && key === "ArrowUp") return "prev";
    if (ctrl && event.shiftKey && (key === "Insert" || key === "i" || key === "I")) {
      return "copySource";
    }
    return null;
  }

  function translateBody(project, locale, keys) {
    return {
      project: project,
      locales: locale ? [locale] : [],
      keys: keys.slice(),
    };
  }

  root.llmEditor = {
    regexpError: regexpError,
    editDistance: function (left, right) { return editDistance(left, right, 2); },
    fullEditDistance: fullEditDistance,
    shortcutAction: shortcutAction,
    translateBody: translateBody,
  };

  if (!root.document || !root.document.getElementById) return;

  var body = document.getElementById("page-body");
  var select = document.getElementById("project-select");
  if (!body || !select) return;

  var _displayNames = null;
  try { _displayNames = new Intl.DisplayNames(["en"], { type: "language" }); } catch (e) {}
  function localeLabel(code) {
    if (!_displayNames) return code;
    try { var n = _displayNames.of(code); return n && n !== code ? code + " – " + n : code; } catch (e) { return code; }
  }

  function renderMarkdown(text) {
    var s = String(text || "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    s = s.replace(/^### (.+)$/gm, "<h3>$1</h3>");
    s = s.replace(/^## (.+)$/gm, "<h2>$1</h2>");
    s = s.replace(/^# (.+)$/gm, "<h1>$1</h1>");
    s = s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/__(.+?)__/g, "<strong>$1</strong>");
    s = s.replace(/\*(.+?)\*/g, "<em>$1</em>");
    s = s.replace(/(^|[^A-Za-z0-9_])_([^_\n]+?)_(?![A-Za-z0-9_])/g, "$1<em>$2</em>");
    s = s.replace(/`(.+?)`/g, "<code>$1</code>");
    // Only http(s)/mailto/relative targets; quotes cannot break out of href.
    s = s.replace(/\[([^\]]+)\]\(([^)]+)\)/g, function (_m, label, url) {
      // Browsers drop control chars and whitespace inside schemes
      // ("java\tscript:"), so strip them first and allow-list the rest.
      var u = url.replace(/[\u0000- \u007f-\u009f]/g, "");
      if (!/^(https?:\/\/|mailto:|\/(?!\/)|#|\.\.?\/)/i.test(u)) {
        return label;
      }
      u = u.replace(/"/g, "&quot;").replace(/'/g, "&#39;");
      return '<a href="' + u + '" rel="noopener noreferrer">' + label + '</a>';
    });
    s = s.replace(/\n/g, "<br>");
    return s;
  }

  var ED = root.LLMEditorParts;
  var FOLLOW_KEY = ED.FOLLOW_KEY;
  function bulkBar() { return ED.bulkBar.apply(this, arguments); }
  function emptyTableCell() { return ED.emptyTableCell.apply(this, arguments); }
  function loadCollection() { return ED.loadCollection.apply(this, arguments); }
  function lsFlag() { return ED.lsFlag.apply(this, arguments); }
  function paintChips() { return ED.paintChips.apply(this, arguments); }
  function paintDiff() { return ED.paintDiff.apply(this, arguments); }
  function paintDistance() { return ED.paintDistance.apply(this, arguments); }
  function paintHistory() { return ED.paintHistory.apply(this, arguments); }
  function paintTm() { return ED.paintTm.apply(this, arguments); }
  function paintTranslation() { return ED.paintTranslation.apply(this, arguments); }
  function phText() { return ED.phText.apply(this, arguments); }
  function reviewChips() { return ED.reviewChips.apply(this, arguments); }
  function scheduleValidate() { return ED.scheduleValidate.apply(this, arguments); }
  function statusLabel() { return ED.statusLabel.apply(this, arguments); }
  function toolbar() { return ED.toolbar.apply(this, arguments); }
  function uiT() { return ED.uiT.apply(this, arguments); }

  ED.action = action;
  ED.activeLocales = activeLocales;
  ED.apiGet = apiGet;
  ED.authHeaders = authHeaders;
  ED.el = el;
  ED.fullEditDistance = fullEditDistance;
  ED.localeLabel = localeLabel;
  ED.openRow = openRow;
  ED.reloadRow = reloadRow;
  ED.takeConflict = takeConflict;
  ED.draftId = draftId;
  ED.paintComments = paintComments;
  ED.params = params;
  ED.post = post;
  ED.refreshList = refreshList;
  ED.render = render;
  ED.rowId = rowId;
  ED.rowStatus = rowStatus;
  ED.scoreClass = scoreClass;
  ED.scoreText = scoreText;
  ED.selectedKeys = selectedKeys;
  ED.showError = showError;
  ED.toggleShortcutHelp = toggleShortcutHelp;
  ED.translateBody = translateBody;
  ED.updateStats = updateStats;
  ED.visibleLocales = visibleLocales;
  var state = ED.state;

  function el(tag, className, text) { return window.uiEl(tag, className, text); }

  function params(extra) {
    var q = new URLSearchParams();
    q.set("project", state.project);
    Object.keys(extra || {}).forEach(function (key) {
      if (extra[key] != null && extra[key] !== "") q.set(key, extra[key]);
    });
    return q.toString();
  }

  function post(url, payload) {
    var body = Object.assign({ project: state.project }, payload);
    if (window.LLMApi && LLMApi.apiPost) {
      return LLMApi.apiPost(url, body).then(function (data) {
        if (data && data.status != null) data._status = data.status;
        return data;
      });
    }
    var headers = authHeaders();
    headers["Content-Type"] = "application/json";
    return fetch(url, {
      method: "POST",
      headers: headers,
      body: JSON.stringify(body),
    }).then(function (response) {
      return response.json().then(function (data) {
        data._status = response.status;
        return data;
      });
    });
  }

  function apiGet(path, extra) {
    var query = Object.assign({ project: state.project }, extra || {});
    if (window.LLMApi && LLMApi.apiGet) return LLMApi.apiGet(path, query);
    return fetch(path + "?" + params(extra), { headers: authHeaders() })
      .then(function (response) { return response.json(); });
  }

  function activeLocales(lite) {
    return (lite && lite.activeLocales) || [];
  }

  function allLocales(lite) {
    return activeLocales(lite).concat((lite && lite.frozenLocales) || []);
  }

  function sessionMe() {
    return state.me || root.__LLM_ME || null;
  }

  function sessionIsAdmin() {
    var me = sessionMe();
    return !!(me && me.authenticated && (me.role === "Admin" || me.via === "token"));
  }

  /** Locales this session may request. Admin and token admin see every target. */
  function visibleLocales(lite) {
    var all = allLocales(lite);
    var me = sessionMe();
    if (!me || !me.authenticated) return all;
    if (me.role === "Admin" || me.via === "token") return all;
    var assigned = (me.user && me.user.locales) || [];
    if (me.role === "Translator") {
      return all.filter(function (loc) { return assigned.indexOf(loc) >= 0; });
    }
    if (assigned.length) {
      return all.filter(function (loc) { return assigned.indexOf(loc) >= 0; });
    }
    return all;
  }

  function whenMe() {
    // A full load sets __LLM_READY after /api/auth/me. In-app navigation keeps
    // the existing shell, which may already have published __LLM_ME without
    // that flag. Waiting only for the flag leaves the list on "Loading…".
    // Do not time out with a null me — that treats the session as open and
    // requests every locale, which 403s once the real actor is a Translator.
    if (root.__LLM_READY || root.__LLM_ME) return Promise.resolve(root.__LLM_ME || null);
    return new Promise(function (resolve) {
      var done = false;
      function finish() {
        if (done) return;
        done = true;
        root.removeEventListener("llm-me", finish);
        resolve(root.__LLM_ME || null);
      }
      root.addEventListener("llm-me", finish);
      if (root.__LLM_READY || root.__LLM_ME) finish();
    });
  }

  function authHeaders() {
    if (window.LLMApi && LLMApi.authHeaders) {
      var h = LLMApi.authHeaders();
      delete h["Content-Type"];
      return h;
    }
    var out = {};
    if (root.__LLM_TOKEN) out["X-LLM-Token"] = root.__LLM_TOKEN;
    return out;
  }

  function loadLite() {
    return apiGet("/api/overview-lite", {}).then(function (lite) {
      if (lite && lite.error && !lite.activeLocales) {
        throw new Error(lite.error || "overview-lite failed");
      }
      state.lite = lite;
      var allowed = visibleLocales(lite);
      var activeAllowed = allowed.filter(function (loc) {
        return (lite.frozenLocales || []).indexOf(loc) < 0;
      });
      var fromUrl = new URLSearchParams(location.search);
      var localeFromUrl = fromUrl.get("locale");
      if (localeFromUrl && allowed.indexOf(localeFromUrl) >= 0) {
        state.locale = localeFromUrl;
      } else if (!state.locale || allowed.indexOf(state.locale) < 0) {
        state.locale = (activeAllowed[0] || allowed[0] || "");
      }
      var namespaces = (lite.namespaces || []).map(function (item) { return item.name; });
      var nsFromUrl = fromUrl.get("namespace");
      if (nsFromUrl && namespaces.indexOf(nsFromUrl) >= 0) {
        state.namespace = nsFromUrl;
        state.nsPrefix = "";
      }
      var prefixFromUrl = fromUrl.get("nsPrefix") || fromUrl.get("domain");
      if (prefixFromUrl) {
        state.nsPrefix = prefixFromUrl;
        state.namespace = "__all__";
      }
      state.deepKey = fromUrl.get("key") || "";
      if (state.deepKey) {
        // A link to one string (Screenshots page, Advanced editing): find it whatever its status.
        state.only = "all";
        state.query = state.deepKey;
      }
      var collFromUrl = fromUrl.get("collection");
      if (collFromUrl) state.collection = collFromUrl;
      if (lite.scaleHints && lite.scaleHints.pageSizeAllDisabled) {
        if (!state.namespace || state.namespace === "__all__") {
          state.namespace = namespaces[0] || "";
          state.nsPrefix = "";
        }
      } else if (!state.namespace || (state.namespace === "__all__" && !namespaces.length)) {
        state.namespace = namespaces[0] || "__all__";
      }
      return lite;
    });
  }

  function fetchMessages() {
    var extra = {
      locales: state.locale,
      namespace: state.nsPrefix ? "__all__" : state.namespace,
      only: state.only,
      q: state.query || "",
      mode: state.mode === "regexp" ? "regexp"
        : (state.mode === "approx" || state.mode === "fuzzy" ? "fuzzy" : "exact"),
      offset: String(state.offset),
      limit: String(state.limit),
      detail: state.fields.notes ? "full" : "minimal",
    };
    if (state.nsPrefix) extra.nsPrefix = state.nsPrefix;
    // One namespace (or prefix) validates quickly and is cached: show each row's first problem.
    // The whole-project view skips it, so a big project never validates everything per page.
    if (state.nsPrefix || (state.namespace && state.namespace !== "__all__")) extra.include = "findings";
    if (state.only === "needs_review") {
      // Worst first: a reviewer starts with the strings most likely to be wrong.
      extra.sort = "score";
      extra.dir = "asc";
    }
    return apiGet("/api/messages", extra);
  }

  function rowHay(row) {
    var parts = [];
    if (state.fields.key) parts.push(row.key || "");
    if (state.fields.source) parts.push(row.source || "");
    if (state.fields.translation) parts.push((row.values && row.values[state.locale]) || "");
    if (state.fields.notes) parts.push(row.note || "");
    return parts;
  }

  function applyClientFilter(rows) {
    // Search runs server-side via ``mode``; only validate regexp syntax here.
    if (state.query && state.mode === "regexp") {
      var error = regexpError(state.query);
      if (error) return { error: error, rows: [] };
    }
    return { error: "", rows: rows };
  }

  function selectedKeys() {
    return Object.keys(state.selected).filter(function (key) { return state.selected[key]; });
  }

  function render() {
    body.replaceChildren();
    body.appendChild(toolbar());
    body.appendChild(reviewChips());
    paintChips();
    if (state.collection && state.collection !== "messages") {
      var host = el("div", "editor-table-host");
      host.id = "string-list";
      body.appendChild(host);
      loadCollection(state.collection);
      return;
    }
    var host = el("div", "editor-table-host");
    host.id = "string-list";
    body.appendChild(host);
    refreshList();
  }

  function updateStats() {
    var count = document.getElementById("editor-count");
    if (!count) return;
    var matching = state.matchingTotal || 0;
    var selected = selectedKeys().length;
    var edited = Object.keys(state.editedSession).length;
    count.textContent = uiT(
      "ed_stats", "matching: {matching} · selected: {selected} · edited this session: {edited}",
    )
      .split("{matching}").join(String(matching))
      .split("{selected}").join(String(selected))
      .split("{edited}").join(String(edited));
  }

  function refreshList() {
    var list = document.getElementById("string-list");
    if (!list) return;
    if (state.collection && state.collection !== "messages") {
      loadCollection(state.collection);
      return;
    }
    if (!state.locale) {
      list.replaceChildren(el("p", "empty-state", uiT("ed_no_locales", "No locales assigned")));
      state.matchingTotal = 0;
      updateStats();
      return;
    }
    var gen = (state.listGen = (state.listGen || 0) + 1);
    var project = state.project;
    var locale = state.locale;
    fetchMessages().then(function (payload) {
      if (gen !== state.listGen) return;
      (payload.rows || []).forEach(function (row) {
        row._project = project;
        state.seenText[rowId(row)] = (row.values && row.values[locale]) || "";
      });
      if (payload && payload.ok === false) {
        list.replaceChildren(el("p", "search-error", payload.error || uiT("ed_messages_failed", "Could not load messages")));
        return;
      }
      var filtered = applyClientFilter(payload.rows || []);
      var error = document.getElementById("search-error");
      if (error) error.textContent = filtered.error || "";
      var total = state.mode === "exact"
        ? ((payload.counts && payload.counts.total) || 0)
        : filtered.rows.length;
      state.matchingTotal = total;
      list.replaceChildren();
      var bulk = bulkBar();
      if (bulk) list.appendChild(bulk);
      list.appendChild(renderTable(filtered.rows));
      list.appendChild(pager(payload.counts || { total: total }));
      updateStats();
      if (state.deepKey) {
        var wanted = filtered.rows.filter(function (row) { return row.key === state.deepKey; })[0];
        if (wanted) {
          state.deepKey = "";
          openRow(wanted);
        }
      } else if (state.row) {
        var still = filtered.rows.filter(function (row) {
          return rowId(row) === rowId(state.row);
        })[0];
        if (still) paintExpand(still);
      }
    }).catch(function (err) {
      list.replaceChildren(el("p", "search-error", String(err.message || err)));
    });
  }

  function draftId(row, locale) {
    return LLMApi.drafts.id(row._project || state.project, locale, row.namespace, row.key);
  }

  /** Another writer was faster. Take over their text as the one the person has now seen, and show it. */
  function takeConflict(row, locale, data) {
    if (!row.values) row.values = {};
    row.values[locale] = data.current || "";
    state.seenText[rowId(row)] = row.values[locale];
    LLMApi.drafts.rebase(draftId(row, locale), row.values[locale]);
    data.error = (data.error || "") + " → " + (data.current || "—");
  }

  function rowId(row) {
    return row.namespace + "\t" + row.key;
  }

  function scoreClass(score) {
    if (score == null || score === "") return "score-none";
    var n = Number(score);
    if (!isFinite(n)) return "score-none";
    if (n >= 0.8) return "score-good";
    if (n >= 0.6) return "score-mid";
    return "score-low";
  }

  function scoreText(score) {
    if (score == null || score === "") return "—";
    var n = Number(score);
    if (!isFinite(n)) return "—";
    return n.toFixed(2);
  }

  function rowStatus(row) {
    return (row.statuses && row.statuses[state.locale]) || "missing";
  }

  function renderTable(rows) {
    var wrap = el("div", "tbl-wrap");
    var table = el("table", "editor-table");
    var colgroup = el("colgroup", "");
    ["c-check", "c-key", "c-src", "c-loc", "c-status", "c-score"].forEach(function (name) {
      var col = document.createElement("col");
      col.className = name;
      colgroup.appendChild(col);
    });
    table.appendChild(colgroup);
    var thead = el("thead", "");
    var hr = el("tr", "");
    [
      "",
      uiT("ed_col_key", "key"),
      uiT("ed_col_source", "source"),
      state.locale || uiT("ed_col_translation", "translation"),
      uiT("ed_col_status", "status"),
      uiT("ed_col_score", "score"),
    ].forEach(function (label) {
      hr.appendChild(el("th", "", label));
    });
    thead.appendChild(hr);
    table.appendChild(thead);
    var tbody = el("tbody", "");
    tbody.id = "editor-tbody";
    rows.forEach(function (row) {
      tbody.appendChild(tableRow(row));
    });
    if (!rows.length) {
      var empty = el("tr", "");
      empty.appendChild(emptyTableCell());
      tbody.appendChild(empty);
    }
    table.appendChild(tbody);
    wrap.appendChild(table);
    return wrap;
  }

  function tableRow(row) {
    var id = rowId(row);
    var risk = scoreClass(row.qualityScore);
    var tr = el("tr", "editor-row"
      + (state.row && rowId(state.row) === id ? " is-active" : "")
      + (state.editedSession[id] ? " is-recent" : "")
      + (risk === "score-low" ? " is-risk-high" : ""));
    tr.dataset.llmNs = row.namespace;
    tr.dataset.llmKey = row.key;

    var tdCheck = el("td", "c-check");
    var box = document.createElement("input");
    box.type = "checkbox";
    box.checked = !!state.selected[id];
    box.addEventListener("click", function (event) { event.stopPropagation(); });
    box.addEventListener("change", function () {
      state.selected[id] = box.checked;
      if (!box.checked) delete state.selected[id];
      updateStats();
      var bulkHost = document.getElementById("string-list");
      if (bulkHost) {
        var old = bulkHost.querySelector(".bulk-bar");
        var next = bulkBar();
        if (old && next) old.replaceWith(next);
        else if (old) old.remove();
        else if (next) bulkHost.insertBefore(next, bulkHost.firstChild);
      }
    });
    tdCheck.appendChild(box);
    tr.appendChild(tdCheck);

    var keyLabel = (state.namespace === "__all__" || state.nsPrefix)
      ? ((row.namespace || "") + "." + row.key)
      : row.key;
    tr.appendChild(el("td", "c-key", keyLabel));
    var tdSrc = el("td", "c-src");
    phText(tdSrc, row.source || "");
    tr.appendChild(tdSrc);

    var tdLoc = el("td", "c-loc");
    var area = document.createElement("textarea");
    area.className = "cell-edit";
    area.dir = "auto";
    area.lang = state.locale;
    area.spellcheck = true;
    area.rows = 2;
    area.id = "cell-" + id.replace(/\t/g, "__");
    var draft = LLMApi.drafts.get(draftId(row, state.locale));
    area.value = draft && typeof draft.value === "string"
      ? draft.value : ((row.values && row.values[state.locale]) || "");
    area.addEventListener("input", function () {
      var saved = (row.values && row.values[area.lang]) || "";
      if (area.value === saved) LLMApi.drafts.drop(draftId(row, area.lang));
      else LLMApi.drafts.keep(draftId(row, area.lang), area.value, saved);
    });
    area.addEventListener("click", function (event) { event.stopPropagation(); });
    area.addEventListener("focus", function () {
      state.row = row;
      tr.classList.add("is-active");
    });
    area.addEventListener("keydown", function (event) {
      if ((event.ctrlKey || event.metaKey) && (event.key === "s" || event.key === "S" || event.key === "Enter")) {
        event.preventDefault();
        saveCell(row, area);
      }
    });
    area.addEventListener("blur", function () {
      var original = (row.values && row.values[area.lang]) || "";
      if (area.value !== original) saveCell(row, area);
    });
    tdLoc.appendChild(area);
    var problems = row.findings || [];
    if (problems.length) {
      var issue = el("div", "cell-issue", String(problems[0]));
      issue.title = problems.join("\n");
      if (problems.length > 1) issue.appendChild(el("span", "cell-issue-more", " +" + (problems.length - 1)));
      tdLoc.appendChild(issue);
      tr.classList.add("has-issue");
    }
    tr.appendChild(tdLoc);

    var status = rowStatus(row);
    tr.appendChild(el("td", "c-status")).appendChild(el("span", "pill pill-" + status, status));
    var tdScore = el("td", "c-score");
    tdScore.appendChild(el("span", "score-badge " + risk, scoreText(row.qualityScore)));
    tr.appendChild(tdScore);

    tr.addEventListener("click", function (event) {
      if (event.target && event.target.tagName === "TEXTAREA") return;
      if (event.target && event.target.type === "checkbox") return;
      openRow(row);
    });
    return tr;
  }

  function saveCell(row, area) {
    // One save at a time per cell; what is typed meanwhile is saved after it (code health D2).
    if (area._saving) { area._saveAgain = true; return; }
    area._saving = true;
    area._saveAgain = false;
    var locale = area.lang || state.locale;
    var draft = LLMApi.drafts.get(draftId(row, locale));
    var payload = {
      project: row._project || state.project,
      locale: locale,
      namespace: row.namespace,
      key: row.key,
      value: area.value,
      expectedValue: draft ? draft.base : ((row.values && row.values[locale]) || ""),
    };
    post("/api/save", payload).then(function (data) {
      if (data.conflict) takeConflict(row, locale, data);
      if (!data.ok) throw new Error(data.error || uiT("ed_save_failed", "save failed"));
      state.editedSession[rowId(row)] = true;
      if (!row.values) row.values = {};
      row.values[locale] = payload.value;
      state.seenText[rowId(row)] = payload.value;
      if (area.value === payload.value) LLMApi.drafts.drop(draftId(row, locale));
      else LLMApi.drafts.rebase(draftId(row, locale), payload.value);
      if (!row.statuses) row.statuses = {};
      row.statuses[locale] = "human";
      updateStats();
      var tr = area.closest("tr");
      if (tr) {
        tr.classList.add("is-recent");
        var statusCell = tr.querySelector(".c-status .pill");
        if (statusCell) {
          statusCell.className = "pill pill-human";
          statusCell.textContent = "human";
        }
      }
      scheduleValidate(row);
      area._saving = false;
      if (area._saveAgain && area.value !== payload.value) saveCell(row, area);
    }).catch(function (err) {
      area._saving = false;
      showError(err);
    });
  }

  function closeExpand() {
    var existing = document.getElementById("editor-expand-row");
    if (existing) existing.remove();
    var tbody = document.getElementById("editor-tbody");
    if (tbody) {
      Array.prototype.forEach.call(tbody.querySelectorAll("tr.editor-row.is-active"), function (node) {
        node.classList.remove("is-active");
      });
    }
    state.row = null;
    state._saveFn = null;
    state._revertFn = null;
    state._copySourceFn = null;
  }

  function paintExpand(row) {
    var tbody = document.getElementById("editor-tbody");
    if (!tbody) return;
    var typing = document.activeElement;  // a repaint must not take the cursor away
    var typingId = typing && typing.tagName === "TEXTAREA" && typing.id
      && document.getElementById("editor-pane") && document.getElementById("editor-pane").contains(typing) ? typing.id : "";
    var caret = typingId ? [typing.selectionStart, typing.selectionEnd] : null;
    var existing = document.getElementById("editor-expand-row");
    if (existing) existing.remove();
    var tr = el("tr", "editor-expand-row");
    tr.id = "editor-expand-row";
    var td = el("td", "editor-expand-cell");
    td.colSpan = 6;
    var pane = el("div", "pane editor-expand-pane");
    pane.id = "editor-pane";
    pane.addEventListener("input", function () {
      if (state.row) scheduleValidate(state.row);
    });
    td.appendChild(pane);
    tr.appendChild(td);
    var anchor = null;
    Array.prototype.forEach.call(tbody.querySelectorAll("tr.editor-row"), function (node) {
      if (node.dataset.llmNs === row.namespace && node.dataset.llmKey === row.key) {
        anchor = node;
        node.classList.add("is-active");
      } else {
        node.classList.remove("is-active");
      }
    });
    if (anchor && anchor.nextSibling) tbody.insertBefore(tr, anchor.nextSibling);
    else tbody.appendChild(tr);
    paintPane(row);
    var again = typingId && document.getElementById(typingId);
    if (again) {
      again.focus();
      again.setSelectionRange(caret[0], caret[1]);
    }
  }

  function openRow(row) {
    var open = document.getElementById("editor-expand-row");
    if (open && state.row && rowId(state.row) === rowId(row)) {
      closeExpand();
      return;
    }
    if (lsFlag(FOLLOW_KEY)) {
      // The app in localization mode scrolls to this text (ADR-172).
      post("/api/live/focus", { locale: state.locale, namespace: row.namespace, key: row.key, source: "web" })
        .catch(function () { /* nobody listening */ });
    }
    reloadRow(row);
  }

  /** Load one row and paint its pane; an open pane stays open. */
  function reloadRow(row) {
    state.row = row;
    var project = state.project;
    var locale = state.locale;
    apiGet("/api/messages/row", {
      locales: rowLocales().join(","),
      namespace: row.namespace,
      key: row.key,
    }).then(function (payload) {
      if (!payload.ok) throw new Error(payload.error || uiT("ed_row_failed", "Could not load this row"));
      if (state.project !== project || state.locale !== locale || !state.row) return;  // a late answer
      payload.row._project = project;
      // Another row may have been opened while this request was in flight.
      if (state.row && rowId(state.row) !== rowId(row) && rowId(state.row) !== rowId(payload.row)) {
        return;
      }
      state.row = payload.row;
      paintExpand(payload.row);
    }).catch(function (err) {
      showError(err);
    });
  }

  function pager(counts) {
    var node = el("div", "pager");
    var total = counts.total || 0;
    var page = Math.floor(state.offset / state.limit) + 1;
    var pages = Math.max(1, Math.ceil(total / state.limit));
    var prev = el("button", "btn", "←");
    prev.type = "button";
    prev.setAttribute("aria-label", uiT("ed_aria_prev", "Previous"));
    prev.disabled = state.offset <= 0;
    prev.addEventListener("click", function () {
      state.offset = Math.max(0, state.offset - state.limit);
      refreshList();
    });
    var next = el("button", "btn", "→");
    next.type = "button";
    next.setAttribute("aria-label", uiT("ed_aria_next", "Next"));
    next.disabled = state.offset + state.limit >= total;
    next.addEventListener("click", function () {
      state.offset += state.limit;
      refreshList();
    });
    node.appendChild(prev);
    node.appendChild(el("span", "pager-label", page + " / " + pages));
    node.appendChild(next);
    return node;
  }

  function rowLocales() {
    var primary = state.locale;
    if (!primary) return [];
    var frozen = (state.lite && state.lite.frozenLocales) || [];
    var extra = visibleLocales(state.lite).filter(function (loc) {
      return loc !== primary && frozen.indexOf(loc) < 0;
    });
    return [primary].concat(extra.slice(0, 2));
  }

  function paintPane(row) {
    var pane = document.getElementById("editor-pane");
    if (!pane) return;
    pane.replaceChildren();
    var status = (row.statuses && row.statuses[state.locale]) || "";
    var head = el("div", "editor-keyhead");
    var title = el("div", "editor-keytitle");
    title.appendChild(el("span", "editor-ns", (row.namespace || "") + " · "));
    title.appendChild(el("span", "row-key", row.key));
    head.appendChild(title);
    var headRight = el("div", "editor-keyhead-right");
    if (status) headRight.appendChild(el("span", "pill pill-" + status, statusLabel(status)));
    var closeBtn = el("button", "btn editor-expand-close", uiT("op_close", "Close"));
    closeBtn.type = "button";
    closeBtn.setAttribute("aria-label", uiT("ed_aria_close_details", "Close details"));
    closeBtn.addEventListener("click", function (event) {
      event.preventDefault();
      event.stopPropagation();
      closeExpand();
    });
    headRight.appendChild(closeBtn);
    head.appendChild(headRight);
    pane.appendChild(head);

    var scroll = el("div", "pane-scroll");
    var source = el("div", "source-card");
    var sourceLocale = (state.lite && state.lite.sourceLocale) || "en";
    var srcHead = el("div", "source-label");
    srcHead.appendChild(document.createTextNode(
      uiT("ed_source_locale", "Source ({locale})").replace("{locale}", sourceLocale),
    ));
    var srcText = row.source || "";
    var hasMarkdown = /[*_`#\[\]!]/.test(srcText);
    if (hasMarkdown) {
      var mdToggle = el("button", "btn source-md-toggle", uiT("ed_preview", "Preview"));
      mdToggle.type = "button";
      var mdActive = false;
      var srcRaw = el("div", "source-text");
      phText(srcRaw, srcText);
      var srcMd = el("div", "source-text source-md-preview");
      srcMd.hidden = true;
      srcMd.innerHTML = renderMarkdown(srcText);
      mdToggle.addEventListener("click", function () {
        mdActive = !mdActive;
        srcRaw.hidden = mdActive;
        srcMd.hidden = !mdActive;
        mdToggle.textContent = mdActive
          ? uiT("ed_source_word", "Source")
          : uiT("ed_preview", "Preview");
      });
      srcHead.appendChild(mdToggle);
      source.appendChild(srcHead);
      source.appendChild(srcRaw);
      source.appendChild(srcMd);
    } else {
      source.appendChild(srcHead);
      var plainSrc = el("div", "source-text");
      phText(plainSrc, srcText);
      source.appendChild(plainSrc);
    }
    if (row.note) source.appendChild(el("div", "source-note", row.note));
    var hits = row.glossaryHits || [];
    if (hits.length) {
      var gl = el("div", "glossary-hits");
      hits.forEach(function (hit) {
        var line = el("div", "glossary-hit");
        line.setAttribute("data-target", hit.target || "");
        if (hit.kind === "dnt") line.appendChild(el("span", "gloss-badge", uiT("ed_dnt", "DNT")));
        line.appendChild(el("span", "gloss-term", hit.term));
        if (hit.target) line.appendChild(el("span", "gloss-target", "→ " + hit.target));
        if (hit.forbidden && hit.forbidden.length) {
          line.appendChild(el(
            "span", "gloss-never",
            uiT("ed_never", "never: {list}").replace("{list}", hit.forbidden.join(", ")),
          ));
        }
        if (hit.note) line.appendChild(el("span", "gloss-note", "(" + hit.note + ")"));
        gl.appendChild(line);
      });
      source.appendChild(gl);
    }
    scroll.appendChild(source);

    var tabs = el("div", "tabs");
    [
      { id: "translation", key: "ed_tab_translation" },
      { id: "tm", key: "ed_tab_tm" },
      { id: "history", key: "ed_tab_history" },
      { id: "comments", key: "ed_tab_comments" },
      { id: "diff", key: "ed_tab_diff" },
      { id: "distance", key: "ed_tab_distance" },
    ].forEach(function (item) {
      var button = el(
        "button",
        "tab-btn" + (state.tab === item.id ? " is-active" : ""),
        uiT(item.key),
      );
      button.type = "button";
      button.addEventListener("click", function () {
        state.tab = item.id;
        paintPane(row);
      });
      tabs.appendChild(button);
    });
    scroll.appendChild(tabs);

    var host = el("div", "tab-panel");
    scroll.appendChild(host);
    pane.appendChild(scroll);

    if (state.tab === "history") return paintHistory(host, row);
    if (state.tab === "distance") return paintDistance(host, row);
    if (state.tab === "diff") return paintDiff(host, row);
    if (state.tab === "tm") {
      paintTm(host, row);
      return;
    }
    if (state.tab === "comments") {
      paintComments(host, row);
      return;
    }
    paintTranslation(host, row);
  }

  function paintComments(pane, row) {
    var host = el("div", "");
    host.appendChild(el("p", "empty-state", uiT("ed_loading_tickets", "Loading tickets.")));
    pane.appendChild(host);
    apiGet("/api/review/tickets", {
      locale: state.locale,
      namespace: row.namespace,
      key: row.key,
    }).then(function (data) {
      host.replaceChildren();
      var tickets = data.tickets || [];
      if (!tickets.length) {
        host.appendChild(el("p", "empty-state", uiT("ed_no_tickets", "No review tickets for this key.")));
        return;
      }
      tickets.forEach(function (ticket) {
        host.appendChild(el("h3", "", (ticket.status || "") + " · " + (ticket.reason || "")));
        (ticket.comments || []).forEach(function (item) {
          var block = el("div", "comment");
          block.appendChild(el("div", "", (item.author || "") + " · " + (item.ts || "")));
          block.appendChild(el("div", "", item.body || ""));
          host.appendChild(block);
        });
        var author = document.createElement("input");
        author.type = "text";
        author.placeholder = uiT("ed_author_ph", "author");
        var body = document.createElement("textarea");
        body.placeholder = uiT("ed_comment_ph", "comment");
        var improve = el("label", "field", uiT("ed_also_improve", "Also improve via LLM"));
        var improveBox = document.createElement("input");
        improveBox.type = "checkbox";
        improve.appendChild(improveBox);
        function send(resolve) {
          if (!author.value.trim()) {
            showError(new Error(uiT("ed_author_required", "author is required")));
            return;
          }
          post("/api/review/tickets/" + ticket.id + "/comment", {
            locale: ticket.locale || state.locale,
            author: author.value.trim(),
            body: body.value,
            resolve: !!resolve,
          }).then(function (result) {
            if (!result.ok) throw new Error(result.error || uiT("ed_comment_failed", "Could not save the comment"));
            body.value = "";
            if (resolve && improveBox.checked) {
              var key = (row.namespace ? row.namespace + "." : "") + row.key;
              return post("/api/ops/improve", {
                locales: [state.locale],
                keys: [key],
                confirm: true,
              }).then(function () { paintPane(row); });
            }
            paintPane(row);
          }).catch(showError);
        }
        var actions = el("div", "ops-actions");
        actions.appendChild(action(uiT("ed_post", "Post"), function () { send(false); }));
        actions.appendChild(action(uiT("ed_post_resolve", "Post and resolve"), function () { send(true); }));
        host.appendChild(author);
        host.appendChild(body);
        host.appendChild(actions);
        host.appendChild(improve);
      });
    }).catch(function (err) {
      host.replaceChildren(el("p", "search-error", String(err.message || err)));
    });
  }

  function action(label, fn) {
    var button = el("button", "btn", label);
    button.type = "button";
    button.addEventListener("click", fn);
    return button;
  }

  function showError(err) {
    var pane = document.getElementById("editor-pane")
      || document.getElementById("string-list");
    if (pane) pane.appendChild(el("p", "search-error", String(err.message || err)));
  }

  var helpOpen = false;
  function toggleShortcutHelp(force) {
    helpOpen = force == null ? !helpOpen : !!force;
    var box = document.getElementById("shortcut-help");
    if (!box) {
      box = el("div", "shortcut-help");
      box.id = "shortcut-help";
      box.innerHTML = "<strong>" + uiT("ed_cat_shortcuts", "CAT shortcuts") + "</strong><ul>"
        + "<li>" + uiT("ed_sc_save", "Ctrl+Enter / Ctrl+S — Save") + "</li>"
        + "<li>" + uiT("ed_sc_revert", "Escape — Revert field") + "</li>"
        + "<li>" + uiT("ed_sc_nav", "Alt+↓ / Alt+↑ — Next / previous row") + "</li>"
        + "<li>" + uiT("ed_sc_copy", "Ctrl+Shift+I — Copy source") + "</li>"
        + "<li>" + uiT("ed_sc_help", "? — Toggle this help") + "</li>"
        + "</ul><p>" + uiT(
          "ed_sc_note",
          "Shortcuts (except Save) do not fire inside other fields. Enter in search does not save.",
        ) + "</p>";
      document.body.appendChild(box);
    }
    box.hidden = !helpOpen;
  }

  function moveRow(delta) {
    var list = document.getElementById("string-list");
    if (!list) return;
    var rows = Array.prototype.slice.call(list.querySelectorAll("tr.editor-row[data-llm-key]"));
    if (!rows.length) return;
    var idx = -1;
    if (state.row) {
      var want = rowId(state.row);
      rows.forEach(function (node, i) {
        if ((node.dataset.llmNs + "\t" + node.dataset.llmKey) === want) idx = i;
      });
    }
    var next = rows[Math.max(0, Math.min(rows.length - 1, idx + delta))];
    if (next) next.click();
  }

  var navGen = window.__LLM_NAV_GEN || 0;
  document.addEventListener("keydown", function (event) {
    if ((window.__LLM_NAV_GEN || 0) !== navGen) return;
    var target = event.target || {};
    var action = shortcutAction(event, {
      helpOpen: helpOpen,
      targetTag: target.tagName || "",
      targetId: target.id || "",
      targetType: target.type || "",
    });
    if (!action) return;
    if (action === "help") {
      event.preventDefault();
      toggleShortcutHelp();
      return;
    }
    if (helpOpen) return;
    if (action === "save") {
      event.preventDefault();
      if (typeof state._saveFn === "function") state._saveFn();
      return;
    }
    if (action === "revert") {
      event.preventDefault();
      if (typeof state._revertFn === "function") state._revertFn();
      return;
    }
    if (action === "copySource") {
      event.preventDefault();
      if (typeof state._copySourceFn === "function") state._copySourceFn();
      return;
    }
    if (action === "next") {
      event.preventDefault();
      moveRow(1);
      return;
    }
    if (action === "prev") {
      event.preventDefault();
      moveRow(-1);
    }
  });

  function openAddLocale() {
    var lite = state.lite || {};
    var taken = {};
    allLocales(lite).forEach(function (code) { taken[code] = true; });
    if (lite.sourceLocale) taken[lite.sourceLocale] = true;

    var names = null;
    try {
      if (typeof Intl !== "undefined" && typeof Intl.DisplayNames === "function") {
        names = new Intl.DisplayNames(["en"], { type: "language" });
      }
    } catch (err) { names = null; }
    function localeName(code) {
      if (!names) return code;
      try { return names.of(code) || code; } catch (err) { return code; }
    }
    var codes = {};
    var list = ["en", "de", "pl", "fr", "es", "it", "pt", "nl", "cs", "ru", "ja", "ko", "zh", "ar", "tr", "sv"];
    try {
      if (typeof Intl !== "undefined" && typeof Intl.supportedValuesOf === "function") {
        list = Intl.supportedValuesOf("language");
      }
    } catch (err) { /* keep the short list */ }
    list.forEach(function (code) { codes[code] = true; });
    ["pt-BR", "pt-PT", "zh-Hans", "zh-Hant", "en-GB", "en-US"].forEach(function (code) {
      codes[code] = true;
    });
    var catalog = Object.keys(codes).map(function (code) {
      return { code: code, name: localeName(code) };
    });
    catalog.sort(function (a, b) {
      var an = (a.name || a.code).toLowerCase();
      var bn = (b.name || b.code).toLowerCase();
      if (an < bn) return -1;
      if (an > bn) return 1;
      return a.code < b.code ? -1 : 1;
    });

    window.localePicker(catalog, taken, function (locale, done) {
      post("/api/add-locale", { locale: locale }).then(function (data) {
        if (!data.ok) throw new Error(data.error || uiT("ed_add_locale_failed", "Could not add the locale"));
        done(null);
        return loadLite();
      }).then(function (lt) {
        if (lt) render();
      }).catch(function (ex) { done(String(ex.message || ex)); });
    });
  }

  function boot() {
    state.project = select.value;
    state.selected = {};
    state.row = null;
    state.seenText = {};
    state.listGen = (state.listGen || 0) + 1;
    if (!state.project) {
      body.replaceChildren(el("p", "empty-state", uiT("ed_select_project", "Select a project…")));
      return;
    }
    body.replaceChildren(el("p", "empty-state", uiT("dash_loading", "Loading…")));
    whenMe().then(function (me) {
      state.me = me;
      return loadLite();
    }).then(render).catch(function (err) {
      body.replaceChildren(el("p", "search-error", String(err.message || err)));
    });
  }

  select.addEventListener("change", function () { state.wfSummary = null; boot(); });
  var ready = (window.uiLocale && typeof window.uiLocale.whenReady === "function")
    ? window.uiLocale.whenReady()
    : Promise.resolve();
  ready.then(function () {
    if (select.value) boot();
    else body.replaceChildren(el("p", "empty-state", uiT("ed_select_project", "Select a project…")));
  });
})(typeof window !== "undefined" ? window : globalThis);
