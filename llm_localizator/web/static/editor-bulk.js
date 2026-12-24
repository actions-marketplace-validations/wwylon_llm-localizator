/* Editor: Find/replace and the bulk bar. Loaded after editor-state.js, before editor.js. */
(function (root) {
  var ED = root.LLMEditorParts;
  function activeLocales() { return ED.activeLocales.apply(this, arguments); }
  function el() { return ED.el.apply(this, arguments); }
  function post() { return ED.post.apply(this, arguments); }
  function refreshList() { return ED.refreshList.apply(this, arguments); }
  function selectedKeys() { return ED.selectedKeys.apply(this, arguments); }
  function showError() { return ED.showError.apply(this, arguments); }
  var state = ED.state;
  function translateBody() { return ED.translateBody.apply(this, arguments); }
  function uiT() { return ED.uiT.apply(this, arguments); }

  ED.bulkBar = bulkBar;

  function findReplacePanel(bar) {
    var old = document.getElementById("find-replace-panel");
    if (old) { old.remove(); return; }
    var panel = el("div", "bulk fr-panel");
    panel.id = "find-replace-panel";
    var find = el("input", "search-input");
    find.placeholder = uiT("ed_find", "Find");
    var repl = el("input", "search-input");
    repl.placeholder = uiT("ed_replace_with", "Replace with");
    var caseLabel = el("label", "", " " + uiT("ed_match_case", "Match case"));
    var caseBox = document.createElement("input");
    caseBox.type = "checkbox";
    caseLabel.insertBefore(caseBox, caseLabel.firstChild);
    var preview = el("button", "btn", uiT("ed_preview", "Preview"));
    preview.type = "button";
    var apply = el("button", "btn btn-primary", uiT("ed_replace_checked", "Replace checked"));
    apply.type = "button";
    apply.disabled = true;
    var out = el("div", "fr-rows");
    var rows = [];
    var chosen = {};
    selectedKeys().forEach(function (id) { chosen[id.replace(/\t/, ".")] = true; });
    function base() {
      return {
        locale: state.locale, find: find.value, replace: repl.value, case_sensitive: caseBox.checked,
        namespace: state.namespace === "__all__" ? "" : state.namespace, nsPrefix: state.nsPrefix,
      };
    }
    preview.addEventListener("click", function () {
      out.replaceChildren();
      apply.disabled = true;
      post("/api/ops/find-replace", base()).then(function (res) {
        if (!res.ok) { out.appendChild(el("span", "search-error", res.summary || res.error || "failed")); return; }
        rows = (res.data && res.data.rows) || [];
        out.appendChild(el("p", "", res.summary));
        rows.forEach(function (r) {
          var label = el("label", "fr-row");
          var box = document.createElement("input");
          box.type = "checkbox";
          box.dataset.key = r.namespace + "." + r.key;
          box.disabled = !!r.skip;
          box.checked = !r.skip && (!Object.keys(chosen).length || !!chosen[box.dataset.key]);
          label.appendChild(box);
          label.appendChild(el("span", "", " " + box.dataset.key + ": " + r.before + " → " + r.after + (r.skip ? "  [skipped: " + r.skip + "]" : "")));
          out.appendChild(label);
        });
        apply.disabled = !rows.some(function (r) { return !r.skip; });
      }).catch(showError);
    });
    apply.addEventListener("click", function () {
      var keys = Array.prototype.map.call(out.querySelectorAll("input[type=checkbox]:checked"), function (b) { return b.dataset.key; });
      if (!keys.length) return;
      var seen = {};
      rows.forEach(function (r) { seen[r.namespace + "." + r.key] = r.before; });
      if (!window.confirm(
        uiT("ed_replace_confirm", "Replace in {n} string(s) of {locale}? They are saved as your edits.")
          .replace("{n}", String(keys.length))
          .replace("{locale}", state.locale),
      )) return;
      post("/api/ops/find-replace", Object.assign(base(), { keys: keys, expected: seen, confirm: true })).then(function (res) {
        out.replaceChildren(el("p", "", res.summary || res.error || uiT("ed_done", "done")));
        apply.disabled = true;
        refreshList();
      }).catch(showError);
    });
    [find, repl, caseLabel, preview, apply].forEach(function (n) { panel.appendChild(n); });
    panel.appendChild(out);
    bar.parentNode.insertBefore(panel, bar.nextSibling);
  }

  // The selected texts together, 200 a request. Shows how many failed and why; resolves to the failed ones, so
  // they stay selected (code health D4).
  function postSelected(ids, path, body, itemFor) {
    var failed = {};
    var first = "";
    return window.LLMApi.apiPostItems(path, Object.assign({ project: state.project }, body), ids.map(function (id) {
      var parts = id.split("\t");
      return Object.assign({ namespace: parts[0], key: parts[1] }, itemFor ? itemFor(id) : {});
    })).then(function (results) {
      results.forEach(function (result, i) {
        if (result.ok !== false && !result.error) return;
        failed[ids[i]] = true;
        first = first || String(result.error || "failed");
      });
      var n = Object.keys(failed).length;
      // On the bar, not in the list: the refresh that follows redraws the list and would wipe it.
      state.bulkError = n ? n + "/" + ids.length + ": " + first : "";
      return failed;
    });
  }

  function bulkBar() {
    var keys = selectedKeys();
    if (!keys.length) return null;
    var bar = el("div", "bulk bulk-bar");
    if (state.bulkError) {
      var problem = el("span", "search-error", state.bulkError);
      problem.setAttribute("role", "alert");
      bar.appendChild(problem);
      state.bulkError = "";
    }
    bar.appendChild(el("span", "", (keys.length === 1
      ? uiT("ed_selected_one", "{n} string selected")
      : uiT("ed_selected_other", "{n} strings selected")).replace("{n}", String(keys.length))));
    var translate = el("button", "btn", uiT("ed_translate_selected", "Translate selected"));
    translate.type = "button";
    translate.id = "bulk-translate";
    translate.setAttribute("aria-keyshortcuts", "T");
    translate.addEventListener("click", function () {
      var locale = state.locale;
      if ((state.lite.frozenLocales || []).indexOf(locale) >= 0) {
        locale = activeLocales(state.lite)[0] || "";
      }
      var selected = keys.map(function (id) {
        var parts = id.split("\t");
        return parts[0] + "." + parts[1];
      });
      post("/api/ops/estimate-cost", {
        locales: locale ? [locale] : [],
        keys: selected,
      }).then(function (estData) {
        var est = (estData && estData.data) || {};
        if (est.local === false) {
          bar.appendChild(el("span", "", "batch_usd=" + est.batch_usd + " remaining_usd=" + est.remaining_usd));
        }
        return post("/api/ops/translate", translateBody(state.project, locale, selected));
      }).then(function (data) {
        if (!data) return;
        bar.appendChild(el("span", "", data.summary || data.error || "queued"));
      });
    });
    var approve = el("button", "btn btn-primary", uiT("ed_approve_selected", "Approve selected"));
    approve.type = "button";
    approve.id = "bulk-approve";
    approve.setAttribute("aria-keyshortcuts", "A");
    approve.addEventListener("click", function () {
      var locale = state.locale;
      postSelected(keys, "/api/verify", { locale: locale, verify: true }, function (id) {
        return { expectedValue: state.seenText[id] };  // approve only the text that was on the screen
      }).then(function (failed) {
        if (state.locale === locale) state.selected = failed;
        refreshList();
      });
    });
    var exp = el("button", "btn", uiT("ed_export_selection", "Export selection"));
    exp.type = "button";
    exp.addEventListener("click", function () {
      post("/api/export", {
        locales: [state.locale],
        namespace: state.namespace === "__all__" ? "" : state.namespace,
        keys: keys.map(function (id) {
          var parts = id.split("\t");
          return parts[0] + "." + parts[1];
        }),
        format: "csv",
      }).then(function (data) {
        if (!data.ok) throw new Error(data.error || uiT("ed_export_failed", "Export failed"));
        var blob = b64ToBlob(data.file_base64, data.content_type);
        var link = el("a", "", data.filename || "export");
        link.href = URL.createObjectURL(blob);
        link.download = data.filename || "export.csv";
        link.click();
      }).catch(function (err) {
        bar.appendChild(el("span", "search-error", String(err.message || err)));
      });
    });
    var clear = el("button", "btn", uiT("ed_clear", "Clear"));
    clear.type = "button";
    clear.addEventListener("click", function () {
      state.selected = {};
      refreshList();
    });
    function bulkClear(label, extra) {
      var btn = el("button", "btn", label);
      btn.type = "button";
      btn.addEventListener("click", function () {
        var base = Object.assign({
          project: state.project, locale: state.locale,
          namespace: state.namespace === "__all__" ? "" : state.namespace, nsPrefix: state.nsPrefix,
        }, extra);
        post("/api/ops/bulk-clear", base).then(function (preview) {
          var n = preview && preview.data ? preview.data.count : 0;
          if (!preview.ok || !n) {
            bar.appendChild(el("span", "", preview.summary || preview.error || uiT("ed_nothing_to_clear", "nothing to clear")));
            return null;
          }
          if (!window.confirm(
            uiT(
              "ed_bulk_clear_confirm",
              "{label}: {n} key(s) in {locale} go back to the backlog. Human, verified and locked keys are kept. Continue?",
            )
              .replace("{label}", label)
              .replace("{n}", String(n))
              .replace("{locale}", state.locale),
          )) return null;
          return post("/api/ops/bulk-clear", Object.assign({ confirm: true }, base));
        }).then(function (done) {
          if (!done) return;
          bar.appendChild(el("span", "", done.summary || done.error || uiT("ed_done", "done")));
          refreshList();
        }).catch(showError);
      });
      return btn;
    }
    var reverify = el("button", "btn", uiT("ed_reverify", "Re-verify"));
    reverify.type = "button";
    reverify.addEventListener("click", function () {
      post("/api/ops/rescore", {
        project: state.project, locales: [state.locale], confirm: true,
        namespace: state.namespace === "__all__" ? "" : state.namespace, nsPrefix: state.nsPrefix,
      }).then(function (data) {
        bar.appendChild(el("span", "", data.summary || data.error || "queued"));
      }).catch(showError);
    });
    // Daily actions stay on the bar; maintenance actions go under "More".
    var more = el("details", "bulk-more");
    var moreSummary = el("summary", "btn", uiT("ed_more", "More"));
    more.appendChild(moreSummary);
    var moreMenu = el("div", "bulk-more-menu");
    more.appendChild(moreMenu);
    moreMenu.appendChild(reverify);
    moreMenu.appendChild(bulkClear(uiT("ed_clear_stale", "Clear stale"), { stale_to_source: true }));
    moreMenu.appendChild(bulkClear(uiT("ed_purge_old", "Purge old machine text"), { purge_machine_older_than: 90 }));
    moreMenu.appendChild(bulkClear(uiT("ed_requeue_broken", "Requeue broken text"), { invalid: true, latin_leftover: true }));
    var improve = el("button", "btn", uiT("ed_improve_selected", "Improve selected"));
    improve.type = "button";
    improve.addEventListener("click", function () {
      var locale = state.locale;
      post("/api/ops/improve", {
        project: state.project,
        locales: locale ? [locale] : [],
        keys: keys.map(function (id) {
          var parts = id.split("\t");
          return parts[0] + "." + parts[1];
        }),
      }).then(function (data) {
        bar.appendChild(el("span", "", data.summary || data.error || "queued"));
      });
    });
    var reject = el("button", "btn", uiT("ed_reject_selected", "Reject agent edits"));
    reject.type = "button";
    reject.id = "bulk-reject";
    reject.setAttribute("aria-keyshortcuts", "R");
    reject.title = uiT("ed_reject_hint", "Put back the value from before the agent's edit (only unapproved agent strings)");
    reject.addEventListener("click", function () {
      post("/api/agent-batches/reject", {
        locale: state.locale,
        keys: keys.map(function (id) {
          var parts = id.split("\t");
          return { namespace: parts[0], key: parts[1] };
        }),
      }).then(function (data) {
        state.selected = {};
        refreshList();
        if (data && data.skipped && !data.restored && !data.removed) {
          showError(new Error(uiT("ed_reject_none", "Nothing to reject: the selection has no unapproved agent edits.")));
        }
      }).catch(showError);
    });
    bar.appendChild(approve);
    bar.appendChild(reject);
    bar.appendChild(improve);
    bar.appendChild(translate);
    function setLocked(locked) {
      postSelected(keys, "/api/lock", { locale: state.locale, locked: locked }).then(function () { refreshList(); });
    }
    var lock = el("button", "btn", uiT("ed_lock", "Lock"));
    lock.type = "button";
    lock.addEventListener("click", function () { setLocked(true); });
    var unlock = el("button", "btn", uiT("ed_unlock", "Unlock"));
    unlock.type = "button";
    unlock.addEventListener("click", function () { setLocked(false); });
    moreMenu.appendChild(lock);
    moreMenu.appendChild(unlock);
    var fr = el("button", "btn", uiT("ed_find_replace", "Find & replace"));
    fr.type = "button";
    fr.addEventListener("click", function () { findReplacePanel(bar); });
    moreMenu.appendChild(exp);
    moreMenu.appendChild(fr);
    bar.appendChild(more);
    bar.appendChild(clear);
    bar.appendChild(el("span", "bulk-keys", uiT("ed_bulk_keys", "A approve · R reject · T translate · J/K move · Esc clear")));
    return bar;
  }

  // Review shortcuts, only when focus is not in a field: A approves the selection, R rejects agent
  // edits, T translates, E edits the row under the cursor,
  // J/K move between rows (and select the row), Esc clears the selection.
  // The script runs again on each visit to the page: replace the old listener, or "T" starts two jobs (D6).
  if (window.__llmBulkKeys) document.removeEventListener("keydown", window.__llmBulkKeys);
  window.__llmBulkKeys = function (event) {
    var t = event.target;
    var tag = t && t.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (t && t.isContentEditable)) return;
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    var key = event.key;
    var shortcut = { a: "bulk-approve", r: "bulk-reject", t: "bulk-translate" }[String(key).toLowerCase()];
    if (shortcut) {
      var btn = document.getElementById(shortcut);
      if (btn) { event.preventDefault(); btn.click(); }
      return;
    }
    if (key === "Escape" && selectedKeys().length) {
      state.selected = {};
      refreshList();
      return;
    }
    if (String(key).toLowerCase() === "e") {
      // E opens the row under the cursor (J/K) in the editing pane and puts the caret in the translation.
      var current = document.querySelector("#editor-tbody tr.editor-row.is-cursor");
      if (!current) return;
      event.preventDefault();
      current.click();
      window.setTimeout(function () {
        var field = document.getElementById("translation-field");
        if (field) field.focus();
      }, 0);
      return;
    }
    if (key !== "j" && key !== "k") return;
    var rows = Array.prototype.slice.call(document.querySelectorAll("#editor-tbody tr.editor-row"));
    if (!rows.length) return;
    var idx = rows.findIndex(function (r) { return r.classList.contains("is-cursor"); });
    idx = key === "j" ? Math.min(rows.length - 1, idx + 1) : Math.max(0, idx - 1);
    rows.forEach(function (r) { r.classList.remove("is-cursor"); });
    var row = rows[idx];
    row.classList.add("is-cursor");
    row.scrollIntoView({ block: "nearest" });
    var box = row.querySelector('input[type="checkbox"]');
    if (box && !box.checked) box.click();
    event.preventDefault();
  };
  document.addEventListener("keydown", window.__llmBulkKeys);

  function b64ToBlob(b64, type) {
    var binary = atob(b64 || "");
    var bytes = new Uint8Array(binary.length);
    for (var i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
    return new Blob([bytes], { type: type || "application/octet-stream" });
  }

})(window);
