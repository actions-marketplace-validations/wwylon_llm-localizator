/* Editor: Memory, live preview, history and diff. Loaded after editor-state.js, before editor.js. */
(function (root) {
  var ED = root.LLMEditorParts;
  function action() { return ED.action.apply(this, arguments); }
  function apiGet() { return ED.apiGet.apply(this, arguments); }
  function currentPayload() { return ED.currentPayload.apply(this, arguments); }
  function el() { return ED.el.apply(this, arguments); }
  function fullEditDistance() { return ED.fullEditDistance.apply(this, arguments); }
  function post() { return ED.post.apply(this, arguments); }
  var state = ED.state;
  function uiT() { return ED.uiT.apply(this, arguments); }
  function useTranslation() { return ED.useTranslation.apply(this, arguments); }
  function wordDiff() { return ED.wordDiff.apply(this, arguments); }

  ED.composePluralIcu = composePluralIcu;
  ED.diffInto = diffInto;
  ED.paintDiff = paintDiff;
  ED.paintDistance = paintDistance;
  ED.paintHistory = paintHistory;
  ED.paintLivePreview = paintLivePreview;
  ED.paintPhPreview = paintPhPreview;
  ED.paintTm = paintTm;
  ED.phText = phText;
  ED.scheduleValidate = scheduleValidate;

  function paintTm(pane, row) {
    var box = el("div", "tm-panel");
    pane.appendChild(box);
    var search = { text: "", fuzzy: false, min: "0.55" };

    function controls() {
      var bar = el("div", "tm-search");
      var input = el("input", "");
      input.type = "search";
      input.placeholder = uiT("ed_search_memory", "Search the memory");
      input.setAttribute("aria-label", uiT("ed_search_memory", "Search the memory"));
      input.value = search.text;
      var mode = el("select", "pc-select");
      [
        ["substring", uiT("ed_mode_contains", "Contains")],
        ["fuzzy", uiT("ed_mode_overlap", "Word overlap")],
      ].forEach(function (m) {
        var o = el("option", "", m[1]);
        o.value = m[0];
        mode.appendChild(o);
      });
      mode.value = search.fuzzy ? "fuzzy" : "substring";
      mode.setAttribute("aria-label", uiT("ed_search_mode", "Search mode"));
      var min = el("input", "tm-min");
      min.type = "number";
      min.min = "0.1"; min.max = "1"; min.step = "0.05";
      min.value = search.min;
      min.disabled = !search.fuzzy;
      min.title = uiT("ed_min_overlap_title", "Minimum word overlap (0.1 to 1)");
      min.setAttribute("aria-label", uiT("ed_min_overlap_aria", "Minimum overlap"));
      mode.addEventListener("change", function () { min.disabled = mode.value !== "fuzzy"; });
      var go = el("button", "btn", uiT("ed_search_btn", "Search"));
      go.type = "button";
      function run() {
        search.text = input.value.trim();
        search.fuzzy = mode.value === "fuzzy";
        search.min = min.value || "0.55";
        load();
      }
      go.addEventListener("click", run);
      input.addEventListener("keydown", function (e) { if (e.key === "Enter") run(); });
      [input, mode, min, go].forEach(function (n) { bar.appendChild(n); });
      return bar;
    }

    function load() {
      box.replaceChildren(el("p", "excerpt", uiT("ed_loading_matches", "Loading matches…")));
      var args = {
        locale: state.locale,
        query: search.text || row.source || "",
        namespace: row.namespace,
        key: row.key,
        limit: "20",
      };
      if (search.fuzzy) { args.mode = "fuzzy"; args.min_similarity = search.min; }
      apiGet("/api/tm/concordance", args).then(function (payload) { show(payload); }).catch(function (err) {
        box.replaceChildren(el("p", "search-error", String(err.message || err)));
      });
    }

    function show(payload) {
      box.replaceChildren();
      box.appendChild(controls());
      box.appendChild(el("h3", "", search.fuzzy
        ? uiT("ed_memory_fuzzy", "Memory (word overlap)")
        : uiT("ed_memory", "Memory")));
      var current = (row.values && row.values[state.locale]) || "";
      if (current) box.appendChild(diffToggle(function () { show(payload); }));
      (payload.data && payload.data.matches || []).forEach(function (hit) {
        box.appendChild(matchLine(hit.source, hit.translation, hit.superseded, hit.translation, current));
      });
      if (!(payload.data && payload.data.matches && payload.data.matches.length)) {
        box.appendChild(el("p", "excerpt", uiT("ed_no_memory", "No memory matches.")));
      }
      box.appendChild(el("h3", "", uiT("ed_same_source", "Same source")));
      var siblings = (payload.data && payload.data.siblings) || [];
      siblings.forEach(function (hit) {
        box.appendChild(matchLine(hit.namespace + "." + hit.key, hit.translation, false, hit.translation));
      });
      if (!siblings.length) box.appendChild(el("p", "excerpt", uiT("ed_no_other_keys", "No other keys.")));
    }
    load();
  }

  // Text with placeholders wrapped in .ph spans (placeholders.js); plain text if it did not load.
  function phText(parent, text) {
    if (window.LLMPlaceholders) window.LLMPlaceholders.render(parent, text || "");
    else parent.appendChild(document.createTextNode(text || ""));
    return parent;
  }

  // Read-only highlighted copy of the target under the textarea.
  function paintPhPreview(area) {
    var box = document.getElementById("ph-preview");
    if (!box) {
      box = el("div", "ph-preview");
      box.id = "ph-preview";
      box.dir = "auto";
      area.parentNode.parentNode.insertBefore(box, area.parentNode.nextSibling);
    }
    box.replaceChildren();
    var has = window.LLMPlaceholders && window.LLMPlaceholders.tokenize(area.value).some(function (t) { return t.kind !== "text"; });
    box.hidden = !has;
    if (has) phText(box, area.value);
  }

  function composePluralIcu(row) {
    if (!(row.plural && row.plural.categories && row.plural.categories.length)) return "";
    var variable = row.plural.variable || "count";
    var parts = row.plural.categories.map(function (name) {
      var field = document.getElementById("plural-" + name);
      var body = field ? field.value : ((row.plural.branches && row.plural.branches[name]) || "");
      return name + " {" + body + "}";
    });
    return (row.plural.prefix || "") +
      "{" + variable + ", plural, " + parts.join(" ") + "}" +
      (row.plural.suffix || "");
  }

  function defaultSampleValue(name) {
    var n = String(name || "").toLowerCase();
    if (/^(count|n|num|number|qty|quantity|total|size|len|length)$/.test(n)) return "1";
    if (/^(mean|avg|average|ms|p95|pct|percent|ratio|rate)$/.test(n)) return "12.4";
    if (n === "gender" || n === "form") return "other";
    return "Sample";
  }

  function previewStorageKey(row) {
    return "llm-preview-values:" + (row.namespace || "") + "\t" + (row.key || "");
  }

  function loadSampleValues(row, names) {
    var stored = {};
    try {
      stored = JSON.parse(sessionStorage.getItem(previewStorageKey(row)) || "{}") || {};
    } catch (e) { stored = {}; }
    var out = {};
    (names || []).forEach(function (name) {
      out[name] = stored[name] != null && stored[name] !== ""
        ? String(stored[name])
        : defaultSampleValue(name);
    });
    return out;
  }

  function saveSampleValues(row, values) {
    try { sessionStorage.setItem(previewStorageKey(row), JSON.stringify(values || {})); }
    catch (e) { /* ignore */ }
  }

  // Interactive ICU / markdown / HTML preview (trusted HTML from /api/preview only).
  function paintLivePreview(pane, row, getText, formatHint) {
    var box = el("div", "live-preview");
    box.id = "live-preview";
    box.appendChild(el("div", "source-label", uiT("ed_preview", "Preview")));
    var fields = el("div", "preview-fields");
    var out = el("div", "preview-html");
    out.setAttribute("aria-live", "polite");
    var samplesBtn = el("button", "btn preview-samples-btn", uiT("ed_all_plural_samples", "All plural samples"));
    samplesBtn.type = "button";
    samplesBtn.hidden = true;
    var mode = "filled";
    var timer = null;
    var knownNames = [];

    function collectValues() {
      var values = {};
      Array.prototype.forEach.call(fields.querySelectorAll("input[data-ph]"), function (input) {
        values[input.getAttribute("data-ph")] = input.value;
      });
      return values;
    }

    function ensureFields(names) {
      var same = names.length === knownNames.length &&
        names.every(function (n, i) { return n === knownNames[i]; });
      if (same) return false;
      knownNames = names.slice();
      fields.replaceChildren();
      if (!names.length) {
        fields.hidden = true;
        samplesBtn.hidden = true;
        return false;
      }
      fields.hidden = false;
      var values = loadSampleValues(row, names);
      names.forEach(function (name) {
        var label = el("label", "preview-field");
        label.appendChild(el("span", "", name));
        var input = document.createElement("input");
        input.type = "text";
        input.setAttribute("data-ph", name);
        input.value = values[name] != null ? values[name] : defaultSampleValue(name);
        input.addEventListener("input", function () {
          saveSampleValues(row, collectValues());
          schedule();
        });
        label.appendChild(input);
        fields.appendChild(label);
      });
      samplesBtn.hidden = !names.length;
      saveSampleValues(row, collectValues());
      return true;
    }

    function guessFormat(text) {
      if (formatHint) return formatHint;
      if (row._previewFormat) return row._previewFormat;
      if (/\{[\w]+\s*,\s*(plural|select|selectordinal)\s*,/.test(text) || /\{[A-Za-z_]\w*\}/.test(text)) {
        return "icu";
      }
      if (/^\s*</.test(text)) return "html";
      if (/[*_`#\[]/.test(text)) return "markdown";
      return "icu";
    }

    function refresh() {
      var text = getText ? getText() : "";
      var fmt = guessFormat(text);
      var values = collectValues();
      var body = {
        text: text,
        locale: state.locale,
        format: fmt,
        values: values,
        mode: mode,
      };
      post("/api/preview", body).then(function (data) {
        if (!data || !data.ok) {
          out.textContent = (data && data.error) || uiT("ed_preview_failed", "Preview failed");
          return;
        }
        if (fmt === "icu") {
          if (ensureFields(data.placeholders || [])) {
            schedule();
            return;
          }
        } else {
          knownNames = [];
          fields.replaceChildren();
          fields.hidden = true;
          samplesBtn.hidden = true;
        }
        // Sandboxed iframe for HTML (and any server-rendered markup) so a
        // catalogue XSS cannot reach window.__LLM_TOKEN on the parent page.
        out.replaceChildren();
        if (!data.html) {
          out.textContent = text ? uiT("ed_no_preview", "(no preview)") : "";
          return;
        }
        if (fmt === "html" || /<[a-z]/i.test(data.html)) {
          var frame = document.createElement("iframe");
          frame.setAttribute("sandbox", "");
          frame.setAttribute("title", "preview");
          frame.style.width = "100%";
          frame.style.border = "0";
          frame.style.minHeight = "4rem";
          frame.srcdoc = data.html;
          out.appendChild(frame);
        } else {
          // Never trust non-HTML preview markup in the parent document.
          out.textContent = data.html;
        }
      }).catch(function (err) {
        out.textContent = String(err.message || err);
      });
    }

    function schedule() {
      if (timer) clearTimeout(timer);
      timer = setTimeout(refresh, 180);
    }

    samplesBtn.addEventListener("click", function () {
      mode = mode === "samples" ? "filled" : "samples";
      samplesBtn.textContent = mode === "samples"
        ? uiT("ed_single_sample", "Single sample")
        : uiT("ed_all_plural_samples", "All plural samples");
      refresh();
    });

    box.appendChild(fields);
    box.appendChild(samplesBtn);
    box.appendChild(out);
    box._refresh = schedule;
    pane.appendChild(box);
    refresh();
  }

  // "Highlight differences" is a per-viewer preference; storage may be blocked.
  function diffModeOn() {
    try { return window.localStorage.getItem("llm-diff-mode") !== "0"; } catch (e) { return true; }
  }

  function diffToggle(onChange) {
    var label = el("label", "diff-toggle");
    var box = el("input", "");
    box.type = "checkbox";
    box.checked = diffModeOn();
    box.addEventListener("change", function () {
      try { window.localStorage.setItem("llm-diff-mode", box.checked ? "1" : "0"); } catch (e) { /* ignore */ }
      onChange();
    });
    label.appendChild(box);
    label.appendChild(document.createTextNode(" " + uiT("ed_highlight_diff", "Highlight differences")));
    return label;
  }

  // Render `to` with the words that differ from `from` marked; `both` also shows removed words.
  function diffInto(parent, from, to, both) {
    wordDiff(from, to).forEach(function (part) {
      if (part.t === "=") phText(parent, part.v);
      else if (part.t === "+") phText(parent.appendChild(el("span", "diff-ins")), part.v);
      else if (both) phText(parent.appendChild(el("span", "diff-del")), part.v);
    });
    return parent;
  }

  function matchLine(title, body, superseded, useText, compareTo) {
    var line = el("p", superseded ? "tm-hit is-superseded" : "tm-hit");
    line.appendChild(el("span", "row-key", title));
    line.appendChild(document.createTextNode(" "));
    if (compareTo && body && diffModeOn()) diffInto(line, compareTo, body, false);
    else phText(line, body || "");
    if (superseded) line.appendChild(el("span", "", " " + uiT("ed_superseded", "(superseded)")));
    if (useText) {
      line.appendChild(document.createTextNode(" "));
      line.appendChild(action(uiT("ed_use", "Use"), function () { useTranslation(useText); }));
    }
    return line;
  }

  var validateTimer = 0;
  function scheduleValidate(row) {
    clearTimeout(validateTimer);
    validateTimer = setTimeout(function () {
      post("/api/validate-key", currentPayload(row)).then(function (data) {
        var qa = document.getElementById("live-qa");
        if (!qa) return;
        qa.replaceChildren();
        var findings = data.errors || [];
        if (!findings.length) {
          qa.hidden = true;
          return;
        }
        qa.hidden = false;
        findings.forEach(function (item) {
          var kind = item.id === "V04" ? "qa-error" : "qa-warn";
          var line = el("p", kind);
          var code = String(item.id || "");
          var anchor = "checks.md#" + code.toLowerCase();
          if (data.docsUrl && code) {
            var link = el("a", "qa-code", code);
            link.href = data.docsUrl + "/" + anchor;
            link.target = "_blank";
            link.rel = "noopener";
            line.appendChild(link);
          } else {
            var plain = el("span", "qa-code", code);
            plain.title = "docs/" + anchor;
            line.appendChild(plain);
          }
          line.appendChild(document.createTextNode(" " + (item.message || "")));
          qa.appendChild(line);
        });
      });
    }, 300);
  }

  function paintDistance(pane, row) {
    apiGet("/api/history", { locale: state.locale, namespace: row.namespace, key: row.key })
      .then(function (payload) {
        var events = payload.events || [];
        if (!events.length) {
          pane.appendChild(el("p", "empty-state", uiT("ed_no_history", "No history.")));
          return;
        }
        events.forEach(function (event) {
          var delta = "";
          if (typeof event.prev === "string" && typeof event.next === "string") {
            delta = String(fullEditDistance(event.prev, event.next));
          }
          pane.appendChild(el(
            "p",
            "",
            (event.ts || "") + " " + (event.editedByName || event.provider || "")
              + " " + (event.trigger || "") + " Δ " + delta,
          ));
        });
      });
  }

  function paintHistory(pane, row) {
    apiGet("/api/history", { locale: state.locale, namespace: row.namespace, key: row.key })
      .then(function (payload) {
        var current = (row.values && row.values[state.locale]) || "";
        var machine = "";
        (payload.events || []).forEach(function (event) {
          if (!machine && event.provider && event.provider !== "human" && event.provider !== "agent") {
            machine = event.next || "";
          }
        });
        if (!machine && (payload.events || []).length) {
          machine = (payload.events[0].next || payload.events[0].prev || "");
        }
        var dist = fullEditDistance(machine, current);
        var distLine = el(
          "p", "edit-distance",
          uiT("ed_edit_distance", "Edit distance (machine → current): {n}").replace("{n}", String(dist)),
        );
        distLine.dataset.editDistance = String(dist);
        pane.appendChild(distLine);
        var changed = payload.sourceChange && payload.sourceChange.prev_src
          ? { prevSource: payload.sourceChange.prev_src, nextSource: payload.sourceChange.next_src,
              ts: payload.sourceChange.timestamp }
          : (payload.events || []).filter(function (event) {
              return event.prevSource && event.nextSource;
            })[0];
        if (changed) {
          var why = el(
            "p",
            "source-changed",
            uiT(
              "ed_source_changed",
              "English changed from “{prev}” to “{next}” on {date}.",
            )
              .replace("{prev}", changed.prevSource)
              .replace("{next}", changed.nextSource)
              .replace("{date}", String(changed.ts || "").slice(0, 10)),
          );
          why.dataset.sourceChanged = "1";
          pane.appendChild(why);
        }
        if ((payload.events || []).length) pane.appendChild(diffToggle(function () {
          pane.replaceChildren();
          paintHistory(pane, row);
        }));
        (payload.events || []).forEach(function (event) {
          var line = el("p", "history-event");
          var who = event.editedByName || event.provider || "";
          var meta = String(event.ts || "").slice(0, 16).replace("T", " ")
            + " " + who + (event.trigger ? " (" + event.trigger + ")" : "") + " ";
          line.appendChild(el("span", "history-meta", meta));
          if (diffModeOn() && typeof event.prev === "string" && typeof event.next === "string") {
            diffInto(line.appendChild(el("span", "history-text")), event.prev, event.next, true);
          } else {
            phText(line.appendChild(el("span", "history-text")), event.next || "");
          }
          var restore = el("button", "btn", uiT("ed_restore", "Restore"));
          restore.type = "button";
          restore.addEventListener("click", function () {
            post("/api/revert", {
              locale: state.locale,
              namespace: row.namespace,
              key: row.key,
              value: event.next || event.prev || "",
            }).then(function () {
              LLMApi.drafts.drop(ED.draftId(row, state.locale));  // the restored text is what was asked for
              ED.reloadRow(row);
            });
          });
          line.appendChild(restore);
          pane.appendChild(line);
        });
      });
  }

  function paintDiff(pane, row) {
    apiGet("/api/history", { locale: state.locale, namespace: row.namespace, key: row.key })
      .then(function (payload) {
        var machine = "";
        (payload.events || []).forEach(function (event) {
          if (!machine && event.provider && event.provider !== "human") machine = event.next || "";
        });
        var current = (row.values && row.values[state.locale]) || "";
        var out = el("div", "diff-view");
        pane.appendChild(diffToggle(draw));
        pane.appendChild(out);
        function draw() {
          out.replaceChildren();
          if (!machine) {
            out.appendChild(el("p", "excerpt", uiT("ed_no_machine", "(no machine version)")));
          }
          if (machine && diffModeOn()) {
            diffInto(out.appendChild(el("p", "")), machine, current, true);
            return;
          }
          if (machine) phText(out.appendChild(el("p", "excerpt")), machine);
          phText(out.appendChild(el("p", "")), current);
        }
        draw();
      });
  }

})(window);
