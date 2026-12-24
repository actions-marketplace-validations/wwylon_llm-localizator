/* Editor: Document collections. Loaded after editor-state.js, before editor.js. */
(function (root) {
  var ED = root.LLMEditorParts;
  function action() { return ED.action.apply(this, arguments); }
  function apiGet() { return ED.apiGet.apply(this, arguments); }
  function el() { return ED.el.apply(this, arguments); }
  function paintComments() { return ED.paintComments.apply(this, arguments); }
  function paintHistory() { return ED.paintHistory.apply(this, arguments); }
  function paintLivePreview() { return ED.paintLivePreview.apply(this, arguments); }
  function phText() { return ED.phText.apply(this, arguments); }
  function post() { return ED.post.apply(this, arguments); }
  function showError() { return ED.showError.apply(this, arguments); }
  var state = ED.state;
  function uiT() { return ED.uiT.apply(this, arguments); }
  function updateStats() { return ED.updateStats.apply(this, arguments); }

  ED.loadCollection = loadCollection;

  /** What the screen is about; a late answer for something else is dropped (code health D7). */
  function screenIs(name, path) {
    var project = state.project;
    var locale = state.locale;
    return function () {
      return state.project === project && state.locale === locale && state.collection === name
        && (path == null || state.docPath === path);
    };
  }

  function loadCollection(name) {
    var list = document.getElementById("string-list");
    if (!list) return;
    state.collection = name;
    state.docPath = state.docPath || null;
    state.docSection = state.docSection != null ? state.docSection : null;
    var wanted = screenIs(name);
    apiGet("/api/collection-files", { collection: name, locale: state.locale })
      .then(function (payload) {
        if (!wanted()) return;
        list.replaceChildren();
        var wrap = el("div", "tbl-wrap");
        var table = el("table", "editor-table");
        var thead = el("thead", "");
        var hr = el("tr", "");
        [
          uiT("ed_col_path", "path"),
          state.locale || uiT("ed_col_locale", "locale"),
          uiT("ed_col_coverage", "coverage"),
        ].forEach(function (label) {
          hr.appendChild(el("th", "", label));
        });
        thead.appendChild(hr);
        table.appendChild(thead);
        var tbody = el("tbody", "");
        tbody.id = "editor-tbody";
        (payload.files || []).forEach(function (file) {
          var path = file.path || file;
          var tr = el("tr", "editor-row");
          if (state.docPath === path) tr.classList.add("is-active");
          tr.appendChild(el("td", "", path));
          tr.appendChild(el("td", "", state.locale || ""));
          tr.appendChild(el("td", "", file.coverage != null ? String(file.coverage) : ""));
          tr.addEventListener("click", function () {
            state.docPath = path;
            state.docSection = null;
            state.tab = "translation";
            openCollectionFile(name, path, list);
          });
          tbody.appendChild(tr);
        });
        table.appendChild(tbody);
        wrap.appendChild(table);
        list.appendChild(wrap);
        state.matchingTotal = (payload.files || []).length;
        updateStats();
        if (state.docPath) openCollectionFile(name, state.docPath, list);
      });
  }

  function openCollectionFile(collection, path, list) {
    var wanted = screenIs(collection, path);
    apiGet("/api/collection-file", {
      collection: collection,
      locale: state.locale,
      path: path,
    }).then(function (doc) {
      if (!wanted()) return;
      doc._project = state.project;
      doc._locale = state.locale;
      var host = list || document.getElementById("string-list");
      if (!host) return;
      var existing = document.getElementById("collection-edit");
      if (existing) existing.remove();
      var panel = el("div", "pane editor-expand-pane collection-edit");
      panel.id = "collection-edit";

      var head = el("div", "editor-keyhead");
      head.appendChild(el("div", "editor-keytitle", doc.path || path));
      var back = el("button", "btn", uiT("ed_back_to_files", "Back to files"));
      back.type = "button";
      back.addEventListener("click", function () {
        state.docPath = null;
        state.docSection = null;
        loadCollection(collection);
      });
      head.appendChild(back);
      panel.appendChild(head);

      var sectionWrap = el("div", "tbl-wrap");
      var sectionTable = el("table", "editor-table collection-sections");
      var sh = el("tr", "");
      [
        uiT("ed_col_section", "section"),
        uiT("ed_col_heading", "heading"),
        state.locale || uiT("ed_col_locale", "locale"),
      ].forEach(function (label) {
        sh.appendChild(el("th", "", label));
      });
      var sectionHead = el("thead", "");
      sectionHead.appendChild(sh);
      sectionTable.appendChild(sectionHead);
      var sectionBody = el("tbody", "");
      (doc.sections || []).forEach(function (sec) {
        var tr = el("tr", "editor-row");
        if (state.docSection === sec.index) tr.classList.add("is-active");
        tr.appendChild(el("td", "", String(sec.index)));
        tr.appendChild(el("td", "", sec.heading || ("Section " + sec.index)));
        var snippet = (sec.target || sec.source || "").replace(/\s+/g, " ").trim();
        if (snippet.length > 80) snippet = snippet.slice(0, 80) + "…";
        tr.appendChild(el("td", "", snippet));
        tr.addEventListener("click", function () {
          state.docSection = sec.index;
          state.tab = "translation";
          paintDocSection(panel, doc, sec);
          Array.prototype.forEach.call(sectionBody.querySelectorAll("tr"), function (node) {
            node.classList.remove("is-active");
          });
          tr.classList.add("is-active");
        });
        sectionBody.appendChild(tr);
      });
      sectionTable.appendChild(sectionBody);
      sectionWrap.appendChild(sectionTable);
      panel.appendChild(sectionWrap);

      var detail = el("div", "");
      detail.id = "collection-section-detail";
      panel.appendChild(detail);
      host.appendChild(panel);

      if (state.docSection != null) {
        var match = (doc.sections || []).filter(function (s) { return s.index === state.docSection; })[0];
        if (match) paintDocSection(panel, doc, match);
      } else if ((doc.sections || []).length === 1) {
        state.docSection = doc.sections[0].index;
        paintDocSection(panel, doc, doc.sections[0]);
      }
    }).catch(showError);
  }

  function paintDocSection(panel, doc, sec) {
    var detail = document.getElementById("collection-section-detail");
    if (!detail) return;
    detail.replaceChildren();
    var row = {
      namespace: sec.namespace || doc.namespace,
      key: String(sec.key != null ? sec.key : sec.index),
      source: sec.source || "",
      values: {},
      statuses: {},
      _previewFormat: doc.format || "markdown",
      _collection: doc.collection,
      _path: doc.path,
      _section: sec.index,
    };
    row.values[state.locale] = sec.target || "";
    state.row = row;

    var pane = el("div", "pane editor-expand-pane");
    pane.id = "editor-pane";
    detail.appendChild(pane);

    var scroll = el("div", "pane-scroll");
    var source = el("div", "source-card");
    var sourceLocale = doc.sourceLocale || (state.lite && state.lite.sourceLocale) || "en";
    source.appendChild(el(
      "div", "source-label",
      uiT("ed_source_section", "Source ({locale}) · {heading}")
        .replace("{locale}", sourceLocale)
        .replace("{heading}", sec.heading || ""),
    ));
    var srcRaw = el("div", "source-text");
    phText(srcRaw, sec.source || "");
    source.appendChild(srcRaw);
    scroll.appendChild(source);

    var tabs = el("div", "tabs");
    [
      { id: "translation", key: "ed_tab_translation" },
      { id: "history", key: "ed_tab_history" },
      { id: "comments", key: "ed_tab_comments" },
    ].forEach(function (item) {
      var button = el("button", "tab-btn" + (state.tab === item.id ? " is-active" : ""), uiT(item.key));
      button.type = "button";
      button.addEventListener("click", function () {
        state.tab = item.id;
        paintDocSection(panel, doc, sec);
      });
      tabs.appendChild(button);
    });
    scroll.appendChild(tabs);
    var host = el("div", "tab-panel");
    scroll.appendChild(host);
    pane.appendChild(scroll);

    if (state.tab === "history") return paintHistory(host, row);
    if (state.tab === "comments") return paintComments(host, row);

    var labelRow = el("div", "tr-label");
    labelRow.appendChild(el("span", "source-label", state.locale + " translation"));
    host.appendChild(labelRow);
    var label = el("label", "field field-tall", "");
    var area = document.createElement("textarea");
    area.id = "translation-field";
    area.className = "doc-section-textarea";
    area.dir = "auto";
    area.lang = state.locale;
    area.spellcheck = true;
    area.rows = 16;
    var draftId = LLMApi.drafts.id(doc._project, doc._locale, row.namespace, row.key);
    var draft = LLMApi.drafts.get(draftId);
    area.value = draft ? draft.value : (sec.target || "");
    area.addEventListener("input", function () {
      if (area.value === (sec.target || "")) LLMApi.drafts.drop(draftId);
      else LLMApi.drafts.keep(draftId, area.value, sec.target || "");
    });
    label.appendChild(area);
    host.appendChild(label);

    paintLivePreview(host, row, function () {
      return area.value;
    }, doc.format || "markdown");
    area.addEventListener("input", function () {
      var live = document.getElementById("live-preview");
      if (live && live._refresh) live._refresh();
    });

    var actions = el("div", "actions");
    function doSave() {
      var text = area.value;
      var held = LLMApi.drafts.get(draftId);
      post("/api/collection-file", {
        project: doc._project,
        collection: doc.collection,
        locale: doc._locale,
        path: doc.path,
        section: sec.index,
        text: text,
        expectedValue: held ? held.base : (sec.target || ""),
      }).then(function (data) {
        if (data.conflict) {
          sec.target = data.current || "";
          LLMApi.drafts.rebase(draftId, sec.target);
          data.error = (data.error || "") + " → " + (data.current || "—");
        }
        if (!data.ok) throw new Error(data.error || uiT("ed_save_failed", "save failed"));
        sec.target = text;
        row.values[doc._locale] = text;
        if (area.value === text) LLMApi.drafts.drop(draftId);
        else LLMApi.drafts.rebase(draftId, text);
        showError(uiT("ed_saved_section", "Saved {path}#{index}")
          .replace("{path}", doc.path)
          .replace("{index}", String(sec.index)));
        if (state.docPath !== doc.path || state.locale !== doc._locale || area.value !== text) return;
        openCollectionFile(doc.collection, doc.path, document.getElementById("string-list"));
      }).catch(showError);
    }
    state._saveFn = doSave;
    var saveBtn = action(uiT("wf_save", "Save"), doSave);
    saveBtn.classList.add("btn-primary");
    actions.appendChild(saveBtn);
    host.appendChild(actions);
  }

})(window);
