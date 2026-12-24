/* Editor: The translation tab of the row pane. Loaded after editor-state.js, before editor.js. */
(function (root) {
  var ED = root.LLMEditorParts;
  function action() { return ED.action.apply(this, arguments); }
  function activeLocales() { return ED.activeLocales.apply(this, arguments); }
  function composePluralIcu() { return ED.composePluralIcu.apply(this, arguments); }
  function diffInto() { return ED.diffInto.apply(this, arguments); }
  function el() { return ED.el.apply(this, arguments); }
  function paintLivePreview() { return ED.paintLivePreview.apply(this, arguments); }
  function paintPhPreview() { return ED.paintPhPreview.apply(this, arguments); }
  function phText() { return ED.phText.apply(this, arguments); }
  function post() { return ED.post.apply(this, arguments); }
  function refreshList() { return ED.refreshList.apply(this, arguments); }
  function renderScreenshotLinks() { return ED.renderScreenshotLinks.apply(this, arguments); }
  function rowId() { return ED.rowId.apply(this, arguments); }
  function rowStatus() { return ED.rowStatus.apply(this, arguments); }
  function scheduleValidate() { return ED.scheduleValidate.apply(this, arguments); }
  function scoreClass() { return ED.scoreClass.apply(this, arguments); }
  function scoreText() { return ED.scoreText.apply(this, arguments); }
  function showError() { return ED.showError.apply(this, arguments); }
  var state = ED.state;
  function toggleShortcutHelp() { return ED.toggleShortcutHelp.apply(this, arguments); }
  function translateBody() { return ED.translateBody.apply(this, arguments); }

  ED.currentPayload = currentPayload;
  ED.paintTranslation = paintTranslation;
  ED.uiT = uiT;
  ED.useTranslation = useTranslation;
  ED.wordDiff = wordDiff;

  function savedText(row) {
    return (row.values && row.values[row._locale || state.locale]) || "";
  }

  function draftId(row) { return ED.draftId(row, row._locale || state.locale); }

  function pluralFields() { return document.querySelectorAll("#editor-pane textarea[id^='plural-']"); }

  /** Keep what is typed in the pane until it is saved (code health D8). */
  function keepDraft(row) {
    var plural = pluralFields();
    var typed;
    var changed = false;
    if (plural.length) {
      typed = {};
      Array.prototype.forEach.call(plural, function (area) {
        var name = area.id.slice("plural-".length);
        typed[name] = area.value;
        if (area.value !== ((row.plural.branches && row.plural.branches[name]) || "")) changed = true;
      });
    } else {
      var field = document.getElementById("translation-field");
      if (!field) return;
      typed = field.value;
      changed = typed !== savedText(row);
    }
    if (changed) LLMApi.drafts.keep(draftId(row), typed, savedText(row));
    else LLMApi.drafts.drop(draftId(row));
  }

  function currentPayload(row) {
    // The language and project the fields were painted for: the menus may already show another one.
    var payload = { locale: row._locale || state.locale, namespace: row.namespace, key: row.key };
    if (row._project) payload.project = row._project;
    if (row.plural && row.plural.categories) {
      var branches = {};
      row.plural.categories.forEach(function (name) {
        var field = document.getElementById("plural-" + name);
        branches[name] = field ? field.value : (row.plural.branches[name] || "");
      });
      payload.pluralBranches = branches;
      payload.pluralVariable = row.plural.variable;
      payload.pluralPrefix = row.plural.prefix;
      payload.pluralSuffix = row.plural.suffix;
    } else {
      var field = document.getElementById("translation-field");
      var cell = document.getElementById("cell-" + rowId(row).replace(/\t/g, "__"));
      payload.value = field
        ? field.value
        : (cell ? cell.value : savedText(row));
    }
    // Optimistic concurrency: the server refuses (409) when the stored value is no longer the one we read.
    var draft = LLMApi.drafts.get(draftId(row));
    payload.expectedValue = draft ? draft.base : savedText(row);
    return payload;
  }

  function pluralExamples(locale) {
    var lang = String(locale || "").toLowerCase().split("-")[0];
    if (lang === "pl" || lang === "cs" || lang === "ru") {
      return { one: "1", few: "2, 3, 4", many: "5", other: "1.5" };
    }
    if (lang === "ar") {
      return { zero: "0", one: "1", two: "2", few: "3–10", many: "11–99", other: "100" };
    }
    return { one: "1", other: "2, 5" };
  }

  // Whitespace tokens; scripts written without spaces (CJK, Thai) fall back to graphemes.
  function diffTokens(text) {
    var s = String(text || "");
    if (!/\s/.test(s) && s.length > 1 && window.Intl && Intl.Segmenter) {
      return Array.from(new Intl.Segmenter(undefined, { granularity: "grapheme" }).segment(s), function (p) { return p.segment; });
    }
    return s.split(/(\s+)/);
  }

  var DIFF_CELL_CAP = 160000;

  function wordDiff(a, b) {
    var x = diffTokens(a), y = diffTokens(b);
    if (x.length * y.length > DIFF_CELL_CAP) {
      return a === b ? [{ t: "=", v: String(a || "") }] : [{ t: "-", v: String(a || "") }, { t: "+", v: String(b || "") }];
    }
    var n = x.length, m = y.length, t = [], i, j;
    for (i = 0; i <= n; i++) { t.push(new Array(m + 1).fill(0)); }
    for (i = n - 1; i >= 0; i--) {
      for (j = m - 1; j >= 0; j--) {
        t[i][j] = x[i] === y[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
      }
    }
    var out = [];
    i = 0; j = 0;
    while (i < n && j < m) {
      if (x[i] === y[j]) { out.push({ t: "=", v: x[i] }); i++; j++; }
      else if (t[i + 1][j] >= t[i][j + 1]) { out.push({ t: "-", v: x[i] }); i++; }
      else { out.push({ t: "+", v: y[j] }); j++; }
    }
    while (i < n) out.push({ t: "-", v: x[i++] });
    while (j < m) out.push({ t: "+", v: y[j++] });
    return out;
  }

  function paintSourceBanner(pane, row, retranslate, keyId) {
    var change = row.sourceChange;
    if (!change || !change.prev_src) return;
    var box = el("div", "source-changed-banner");
    box.appendChild(el("strong", "", uiT("ed_english_changed", "English changed")));
    if (change.timestamp) {
      box.appendChild(document.createTextNode(
        " " + uiT("ed_on_date", "on {date}:").replace("{date}", String(change.timestamp).slice(0, 10)) + " ",
      ));
    } else {
      box.appendChild(document.createTextNode(": "));
    }
    wordDiff(change.prev_src, change.next_src).forEach(function (part) {
      if (part.t === "=") phText(box, part.v);
      else phText(box.appendChild(el("span", part.t === "-" ? "diff-del" : "diff-ins")), part.v);
    });
    box.appendChild(document.createTextNode(" "));
    box.appendChild(action(uiT("ed_retranslate", "Retranslate"), retranslate));
    if (keyId && row.values && row.values[state.locale]) {
      var out = el("div", "minimal-edit-result");
      box.appendChild(action(uiT("ed_draft_minimal", "Draft minimal edit"), function () {
        out.textContent = uiT("ed_drafting", "Drafting...");
        post("/api/ops/draft", {
          action: "create", mode: "minimal-edit", locale: state.locale, keys: [keyId],
        }).then(function (res) {
          out.textContent = "";
          var draft = res.data && res.data.drafts && res.data.drafts[0];
          if (!res.ok || !draft) {
            out.textContent = res.summary || res.error || uiT("ed_no_draft", "No draft.");
            return;
          }
          out.appendChild(el(
            "div", "source-label",
            uiT("ed_proposed_edit", "Proposed edit of the current translation"),
          ));
          var line = el("div", "");
          wordDiff(res.data.previous || "", draft.text).forEach(function (part) {
            if (part.t === "=") phText(line, part.v);
            else phText(line.appendChild(el("span", part.t === "-" ? "diff-del" : "diff-ins")), part.v);
          });
          out.appendChild(line);
          if (res.data.humanEdited) {
            out.appendChild(el(
              "div", "source-label",
              uiT(
                "ed_human_edited_draft",
                "This translation was edited by a person; check the draft before using it.",
              ),
            ));
          }
          out.appendChild(action(uiT("ed_use_draft", "Use draft"), function () {
            var field = document.getElementById("translation-field");
            if (field) { field.value = draft.text; field.dispatchEvent(new Event("input")); }
          }));
        });
      }));
      box.appendChild(out);
    }
    pane.appendChild(box);
  }

  function markGlossary() {
    var field = document.getElementById("translation-field");
    if (!field) return;
    var text = field.value.toLowerCase();
    Array.prototype.forEach.call(document.querySelectorAll(".glossary-hit"), function (node) {
      var target = (node.getAttribute("data-target") || "").toLowerCase();
      node.classList.toggle("gloss-missing", !!target && text.indexOf(target) < 0);
    });
  }

  function uiT(key, fallback) {
    var loc = window.uiLocale;
    var value = loc && loc.t ? loc.t(key) : key;
    return value && value !== key ? value : fallback;
  }

  function suggestWhy(why) {
    var d = el("details", "suggest-why");
    d.appendChild(el("summary", "", uiT("suggest_why", "Why this result")));
    function line(label, value) {
      if (!value) return;
      var r = el("div", "suggest-why-row");
      r.appendChild(el("span", "source-label", label));
      r.appendChild(document.createTextNode(" " + value));
      d.appendChild(r);
    }
    line(uiT("suggest_why_model", "Model"), why.model + " (" + why.provider + "), " + why.register);
    line(uiT("suggest_why_context", "Context"), why.context);
    line(uiT("suggest_why_note", "Note"), why.note || why.fileNote);
    line(uiT("suggest_why_glossary", "Glossary"), why.glossary);
    if (why.maxChars) line(uiT("suggest_why_max", "Max length"), String(why.maxChars));
    if (why.pivot) line(uiT("suggest_why_pivot", "Pivot") + " (" + why.pivot.locale + ")", why.pivot.text);
    (why.examples || []).forEach(function (p) { line(uiT("suggest_why_example", "Example"), p.source + " → " + p.target); });
    (why.siblings || []).forEach(function (p) { line(uiT("suggest_why_sibling", "Same screen"), p.source + " → " + p.target); });
    (why.missingContext || []).forEach(function (m) { line(uiT("suggest_why_missing", "Missing context"), m); });
    (why.trace || []).forEach(function (m) { line(uiT("suggest_why_trace", "Retrieval"), m); });
    return d;
  }

  function ambiguityOn() {
    try { return window.localStorage.getItem("llm-ambiguity") === "1"; } catch (e) { return false; }
  }

  function ambiguityBlock(notes) {
    var d = el("div", "ambiguity-notes");
    d.appendChild(el("div", "source-label", uiT("ambiguity_title", "Ambiguous in the source")));
    notes.forEach(function (n) {
      var senses = (n.senses || []).length ? " (" + n.senses.join(" / ") + ")" : "";
      d.appendChild(el("div", "", n.term + senses + " → " + n.chosen));
    });
    return d;
  }

  function paintSuggest(pane, row, keyId) {
    var box = el("div", "suggest-box");
    box.hidden = true;
    var ambLabel = el("label", "diff-toggle");
    var ambBox = el("input", "");
    ambBox.type = "checkbox";
    ambBox.checked = ambiguityOn();
    ambBox.addEventListener("change", function () {
      try { window.localStorage.setItem("llm-ambiguity", ambBox.checked ? "1" : "0"); } catch (e) { /* ignore */ }
    });
    ambLabel.appendChild(ambBox);
    ambLabel.appendChild(document.createTextNode(" " + uiT("ambiguity_flag", "Flag ambiguous terms")));
    var btn = action(uiT("ed_suggest", "Suggest"), function () {
      box.hidden = false;
      box.textContent = uiT("ed_asking_model", "Asking the model…");
      post("/api/ops/suggest", {
        locale: state.locale, namespace: row.namespace, key: row.key, explain: true,
        ambiguity: ambBox.checked,
      }).then(function (data) {
        var res = (data && data.data) || {};
        if (!data.ok || !res.text) throw new Error(data.error || data.summary || uiT("ed_no_suggestion", "No suggestion available"));
        box.textContent = "";
        box.appendChild(el("div", "", res.text));
        if (res.score != null) {
          box.appendChild(el(
            "div", "source-label",
            uiT("ed_score_pct", "score {n}%").replace("{n}", String(Math.round(Number(res.score) * 100))),
          ));
        }
        if (res.explain) box.appendChild(suggestWhy(res.explain));
        if (res.ambiguity && res.ambiguity.length) box.appendChild(ambiguityBlock(res.ambiguity));
        box.appendChild(action(uiT("ed_use_this", "Use this"), function () { useTranslation(res.text); markGlossary(); }));
        var more = action(uiT("ed_more_versions", "More versions"), function () {
          more.disabled = true;
          more.textContent = uiT("ed_asking_models", "Asking other models…");
          post("/api/ops/suggest", {
            locale: state.locale, namespace: row.namespace, key: row.key, alternatives: true,
          }).then(function (d2) {
            var alts = (d2 && d2.data && d2.data.alternatives) || [];
            more.remove();
            if (!alts.length) {
              box.appendChild(el(
                "div", "source-label",
                uiT("ed_no_other_model", "No other model gave a different version"),
              ));
              return;
            }
            showAlts(alts);
          }).catch(function (err) { more.textContent = String(err && err.message || err); });
        });
        box.appendChild(more);
        function showAlts(list) { list.forEach(function (alt) {
          var altBox = el("div", "suggest-alt");
          var scoreBit = alt.score != null
            ? " · " + Math.round(Number(alt.score) * 100) + "%"
            : "";
          altBox.appendChild(el(
            "div", "source-label",
            uiT("ed_alternative", "Alternative · {model}{score}")
              .replace("{model}", alt.model)
              .replace("{score}", scoreBit),
          ));
          var body = el("div", "");
          diffInto(body, res.text, alt.text, true);
          altBox.appendChild(body);
          altBox.appendChild(action(uiT("ed_use_this", "Use this"), function () { useTranslation(alt.text); markGlossary(); }));
          box.appendChild(altBox);
        }); }
      }).catch(function (err) { box.textContent = String(err && err.message || err); });
    });
    pane.appendChild(btn);
    pane.appendChild(ambLabel);
    pane.appendChild(box);
  }

  function keyIdOf(row) { return row.namespace + "." + row.key; }

  function paintNear(pane, row) {
    var current = row.values && row.values[state.locale];
    if (!current || current === row.source) return;
    var box = el("div", "near-box");
    box.hidden = true;
    var base = { project: state.project, locale: state.locale, namespace: row.namespace, key: row.key };
    var btn = action(uiT("ed_apply_similar", "Apply to similar keys"), function () {
      box.hidden = false;
      box.textContent = uiT("ed_looking_similar", "Looking for similar keys…");
      post("/api/ops/apply-near", base).then(function (data) {
        var found = (data && data.data && data.data.candidates) || [];
        box.textContent = "";
        if (!data.ok) throw new Error(data.error || data.summary || "failed");
        if (!found.length) {
          box.appendChild(el("div", "source-label", uiT("ed_no_similar", "No similar keys")));
          return;
        }
        box.appendChild(el("div", "source-label", uiT(
          "ed_apply_similar_help",
          "Copies the saved text of this key onto the keys you tick. Verified, locked and human-edited keys are skipped.",
        )));
        var picks = [];
        found.forEach(function (c) {
          var line = el("label", "near-row" + (c.skip ? " is-skipped" : ""));
          var cb = document.createElement("input");
          cb.type = "checkbox";
          cb.disabled = !!c.skip;
          line.appendChild(cb);
          line.appendChild(el("span", "row-key", Math.round(c.similarity * 100) + "% " + c.namespace + "." + c.key));
          line.appendChild(document.createTextNode(" "));
          diffInto(line, row.source, c.source, true);
          if (c.skip) line.appendChild(el("span", "source-label", " — " + c.skip));
          if (!c.skip) picks.push({ cb: cb, id: c.namespace + "." + c.key });
          box.appendChild(line);
        });
        box.appendChild(action(uiT("ed_apply_ticked", "Apply to ticked"), function () {
          var keys = picks.filter(function (p) { return p.cb.checked; }).map(function (p) { return p.id; });
          if (!keys.length) return;
          var seen = {};
          seen[keyIdOf(row)] = current;
          found.forEach(function (c) { seen[keyIdOf(c)] = c.current || ""; });
          post("/api/ops/apply-near", Object.assign({ keys: keys, expected: seen, confirm: true }, base)).then(function (done) {
            box.appendChild(el("div", "", done.summary || done.error || "done"));
            refreshList();
          }).catch(showError);
        }));
      }).catch(function (err) { box.textContent = String(err && err.message || err); });
    });
    pane.appendChild(btn);
    pane.appendChild(box);
  }

  var DIM_LABELS = {
    placeholder_ok: ["ed_dim_placeholders", "Placeholders"],
    glossary_ok: ["ed_dim_glossary", "Glossary"],
    script_ok: ["ed_dim_script", "Script"],
    consistency: ["ed_dim_consistency", "Consistency"],
    info: ["ed_dim_info", "Information"],
    fluency: ["ed_dim_fluency", "Fluency"],
    terminology: ["ed_dim_terminology", "Terminology"],
    ui: ["ed_dim_ui", "UI fit"],
    placeholders: ["ed_dim_placeholders", "Placeholders"],
    html: ["ed_dim_markup", "Markup"],
    length: ["ed_dim_length", "Length band"],
    bt_overlap: ["ed_dim_bt", "Back-translation"],
  };
  function dimLabel(name) {
    var row = DIM_LABELS[name];
    if (row) return uiT(row[0], row[1]);
    return name.replace(/_ok$/, "").replace(/_/g, " ");
  }

  /** Is this text translated by the next run, and why (ADR-199)? */
  function paintWhy(box, row) {
    var locale = row._locale || state.locale;
    post("/api/ops/explain-skip", { namespace: row.namespace || "", key: row.key, locales: [locale] }).then(function (data) {
      var answer = data.data && data.data.answers && data.data.answers[0];
      if (!answer) throw new Error(data.error || data.summary || "failed");
      box.replaceChildren(el("div", "", (answer.due ? uiT("why_yes", "The next run translates it:") : uiT("why_no", "The next run leaves it alone:"))
        + " " + uiT("why_" + answer.code, answer.reason)));
      answer.notes.forEach(function (note) {
        box.appendChild(el("div", "", uiT("why_note_" + note.code, note.text.split(": ")[0]) + (note.detail ? ": " + note.detail : "")));
      });
      if (answer.last) {
        box.appendChild(el("div", "", uiT("why_last", "Last change:") + " " + new Date(answer.last.ts).toLocaleString()
          + " · " + answer.last.trigger + (answer.last.model ? " · " + answer.last.model : "")));
      }
    }).catch(function (err) { box.textContent = String(err && err.message || err); });
  }

  function paintQuality(pane, row) {
    var card = el("div", "quality-card");
    var head = el("div", "quality-head");
    head.appendChild(el("span", "source-label", uiT("ed_quality_score", "Quality score")));
    head.appendChild(el("span", "quality-value " + scoreClass(row.qualityScore), scoreText(row.qualityScore)));
    card.appendChild(head);
    var meter = el("div", "quality-meter");
    var fill = el("div", "quality-meter-fill " + scoreClass(row.qualityScore));
    var width = 0;
    if (row.qualityScore != null && isFinite(Number(row.qualityScore))) {
      width = Math.round(Math.max(0, Math.min(1, Number(row.qualityScore))) * 100);
    }
    fill.style.width = width + "%";
    meter.appendChild(fill);
    card.appendChild(meter);
    var signals = el("div", "quality-signals");
    (row.qualitySignals || []).forEach(function (sig) {
      signals.appendChild(el("span", "signal", sig));
    });
    card.appendChild(signals);
    var dims = row.qualityDimensions || {};
    var names = Object.keys(dims).filter(function (n) { return isFinite(Number(dims[n])); });
    if (names.length) {
      var dimBox = el("div", "quality-dims");
      names.forEach(function (name) {
        var value = Number(dims[name]);
        var ok = value >= 0.9;
        var label = dimLabel(name);
        var line = el("div", "quality-dim-row " + (ok ? "dim-ok" : "dim-bad"));
        line.appendChild(el("span", "dim-label", label));
        if (/_ok$/.test(name)) {
          line.appendChild(el("span", "dim-mark", ok ? "✓" : "✗"));
        } else {
          var bar = el("span", "dim-bar");
          var fillEl = el("span", "dim-bar-fill");
          fillEl.style.width = Math.round(Math.max(0, Math.min(1, value)) * 100) + "%";
          bar.appendChild(fillEl);
          line.appendChild(bar);
          line.appendChild(el("span", "dim-pct", Math.round(value * 100) + "%"));
        }
        dimBox.appendChild(line);
      });
      var weakest = names.filter(function (n) { return Number(dims[n]) < 0.9; })
        .sort(function (a, b) { return Number(dims[a]) - Number(dims[b]); })[0];
      if (weakest && Number(row.qualityScore) < 0.75) {
        card.appendChild(el("div", "quality-why",
          uiT("ed_weakest", "Weakest: {dim} ({pct}%)")
            .replace("{dim}", dimLabel(weakest))
            .replace("{pct}", String(Math.round(Number(dims[weakest]) * 100)))));
      }
      card.appendChild(dimBox);
    }
    pane.appendChild(card);
  }

  function paintCompare(pane, row) {
    var others = Object.keys(row.values || {}).filter(function (locale) {
      return locale !== state.locale;
    });
    if (!others.length) return;
    var card = el("div", "compare-card");
    card.appendChild(el("div", "source-label", uiT("ed_compare_locales", "Compare locales")));
    var grid = el("div", "compare-grid");
    others.forEach(function (locale) {
      var cell = el("div", "compare-cell");
      cell.appendChild(el("div", "compare-loc", locale));
      var value = (row.values && row.values[locale]) || "";
      cell.appendChild(el("div", "compare-value", value || uiT("missingPlaceholder", "— missing —")));
      var status = (row.statuses && row.statuses[locale]) || "";
      if (status) cell.appendChild(el("div", "compare-meta", status));
      grid.appendChild(cell);
    });
    card.appendChild(grid);
    pane.appendChild(card);
  }

  function paintTranslation(pane, row) {
    row._locale = state.locale;
    row._project = row._project || state.project;
    var draft = LLMApi.drafts.get(draftId(row));
    var qa = el("div", "qa");
    qa.id = "live-qa";
    qa.hidden = true;
    pane.appendChild(qa);

    var keyId = row.namespace ? row.namespace + "." + row.key : row.key;
    if (row.plural && row.plural.categories && row.plural.categories.length) {
      var pluralCard = el("div", "plural-card");
      pluralCard.appendChild(el(
        "div",
        "source-label",
        uiT("ed_plural_forms", "Plural forms — {locale} ({cats})")
          .replace("{locale}", state.locale)
          .replace("{cats}", row.plural.categories.join(" / ")),
      ));
      var examples = pluralExamples(state.locale);
      row.plural.categories.forEach(function (name) {
        var block = el("div", "plural-row");
        var heading = el("div", "plural-head");
        heading.appendChild(el("span", "plural-name", name));
        if (examples[name]) {
          heading.appendChild(el(
            "span", "plural-example",
            uiT("ed_example", "example: {text}").replace("{text}", examples[name]),
          ));
        }
        block.appendChild(heading);
        var area = document.createElement("textarea");
        area.id = "plural-" + name;
        area.dir = "auto";
        area.lang = state.locale;
        area.spellcheck = true;
        area.value = draft && draft.value && typeof draft.value[name] === "string"
          ? draft.value[name] : ((row.plural.branches && row.plural.branches[name]) || "");
        area.addEventListener("input", function () { keepDraft(row); });
        block.appendChild(area);
        pluralCard.appendChild(block);
      });
      pane.appendChild(pluralCard);
      paintLivePreview(pane, row, function () {
        return composePluralIcu(row) || (row.values && row.values[state.locale]) || row.source || "";
      });
      pluralCard.querySelectorAll("textarea").forEach(function (area) {
        area.addEventListener("input", function () {
          var live = document.getElementById("live-preview");
          if (live && live._refresh) live._refresh();
        });
      });
    } else {
      if (row.fallbackValue && !(row.values && row.values[state.locale])) {
        pane.appendChild(el(
          "p",
          "fallback-hint",
          uiT("ed_fallback_from", "Fallback from {locale} (not saved): {value}")
            .replace("{locale}", row.fallbackLocale)
            .replace("{value}", row.fallbackValue),
        ));
      }
      if (rowStatus(row) === "stale") {
        paintSourceBanner(pane, row, function () {
          post("/api/ops/translate", translateBody(state.project, state.locale, [keyId]));
        }, keyId);
      }
      var labelRow = el("div", "tr-label");
      labelRow.appendChild(el("span", "source-label", state.locale + " translation"));
      if (row.propagatedFrom) {
        labelRow.appendChild(el(
          "span", "propagation-badge",
          uiT("ed_propagated", "↗ propagated from {locale}").replace("{locale}", row.propagatedFrom),
        ));
      }
      pane.appendChild(labelRow);
      var label = el("label", "field", "");
      var area = document.createElement("textarea");
      area.id = "translation-field";
      area.dir = "auto";
      area.lang = state.locale;
      area.spellcheck = true;
      area.value = draft && typeof draft.value === "string" ? draft.value : savedText(row);
      area.addEventListener("input", function () { keepDraft(row); });
      label.appendChild(area);
      pane.appendChild(label);
      area.addEventListener("input", markGlossary);
      area.addEventListener("input", function () { paintPhPreview(area); });
      area.addEventListener("input", function () {
        var live = document.getElementById("live-preview");
        if (live && live._refresh) live._refresh();
      });
      setTimeout(markGlossary, 0);
      setTimeout(function () { paintPhPreview(area); }, 0);
      paintLivePreview(pane, row, function () {
        var field = document.getElementById("translation-field");
        return field ? field.value : ((row.values && row.values[state.locale]) || "");
      });
      paintSuggest(pane, row, keyId);
      paintNear(pane, row);
    }

    paintQuality(pane, row);
    paintCompare(pane, row);

    var actions = el("div", "actions");
    function doSave() {
      var payload = currentPayload(row);
      post("/api/save", payload).then(function (data) {
        if (data.conflict) ED.takeConflict(row, payload.locale, data);
        if (!data.ok) throw new Error(data.error || uiT("ed_save_failed", "save failed"));
        state.editedSession[rowId(row)] = true;
        var moved = state.locale !== payload.locale || !state.row || rowId(state.row) !== rowId(row);
        var typing = !moved && JSON.stringify(currentPayload(row)) !== JSON.stringify(payload);
        if (!row.values) row.values = {};
        row.values[payload.locale] = typeof data.value === "string" ? data.value : (payload.value || row.values[payload.locale] || "");
        // Repainting now would drop text typed during the save, here or in another row (code health D2).
        if (typing) { LLMApi.drafts.rebase(draftId(row), row.values[payload.locale]); return; }
        LLMApi.drafts.drop(ED.draftId(row, payload.locale));
        if (moved) return;
        ED.reloadRow(row);  // the pane stays open (code health D8)
        refreshList();
      }).catch(showError);
    }
    state._saveFn = doSave;
    state._revertFn = function () {
      var field = document.getElementById("translation-field");
      if (!field) return;
      field.value = savedText(row);
      field.dispatchEvent(new Event("input", { bubbles: true }));
    };
    state._copySourceFn = function () {
      useTranslation(row.source || "");
    };
    function queueOp(path, body) {
      post(path, body).then(function (data) {
        showError(data.summary || data.error || uiT("ed_queued", "queued"));
      }).catch(showError);
    }
    var saveBtn = action(uiT("wf_save", "Save"), doSave);
    saveBtn.classList.add("btn-primary");
    actions.appendChild(saveBtn);
    actions.appendChild(action(uiT("ed_improve", "Improve"), function () {
      queueOp("/api/ops/improve", { locales: [state.locale], keys: [keyId], confirm: true });
    }));
    actions.appendChild(action(uiT("ed_rescore", "Rescore"), function () {
      queueOp("/api/ops/rescore", { locales: [state.locale], namespace: row.namespace, confirm: true });
    }));
    actions.appendChild(action(uiT("ed_keep_asis", "Keep as-is"), function () {
      post("/api/mark-intentional", { locale: state.locale, namespace: row.namespace, key: row.key });
    }));
    actions.appendChild(el("span", "toolbar-spacer"));
    actions.appendChild(action(uiT("ed_translate_key", "Translate this key"), function () {
      var locale = state.locale;
      if ((state.lite.frozenLocales || []).indexOf(locale) >= 0) locale = activeLocales(state.lite)[0] || locale;
      post("/api/ops/translate", translateBody(state.project, locale, [keyId]));
    }));
    pane.appendChild(actions);

    var secondary = el("div", "actions");
    secondary.appendChild(action(uiT("ed_shortcuts", "Shortcuts (?)"), function () { toggleShortcutHelp(); }));
    secondary.appendChild(action(row.locked ? uiT("ed_unlock", "Unlock") : uiT("ed_lock", "Lock"), function () {
      post("/api/lock", {
        locale: state.locale,
        namespace: row.namespace,
        key: row.key,
        locked: !row.locked,
      }).then(function (data) {
        if (!data.ok) throw new Error(data.error || uiT("ed_lock_failed", "lock failed"));
        ED.reloadRow(row);
      }).catch(showError);
    }));
    secondary.appendChild(action(uiT("ed_verify", "Verify"), function () {
      var locale = row._locale || state.locale;
      post("/api/verify", {
        locale: locale, namespace: row.namespace, key: row.key, verify: true, expectedValue: savedText(row),
      }).then(function (data) {
        if (data.conflict) ED.takeConflict(row, locale, data);
        if (!data.ok) throw new Error(data.error || uiT("ed_save_failed", "save failed"));
        ED.reloadRow(row);
      }).catch(showError);
    }));
    secondary.appendChild(action(uiT("why_btn", "Why this status?"), function () { paintWhy(whyBox, row); }));
    secondary.appendChild(action(uiT("ed_flag_english", "Flag English"), function () {
      var note = window.prompt(uiT("ed_flag_english_prompt", "What is wrong with the English source?"), "");
      if (note === null) return;
      post("/api/ops/flag-source", { namespace: row.namespace, key: row.key, note: note })
        .then(function (data) { showError(data.summary || data.error || uiT("ed_flagged", "Flagged")); })
        .catch(showError);
    }));
    secondary.appendChild(action(uiT("ed_flag_improve", "Flag and improve"), function () {
      post("/api/flag", {
        locale: state.locale,
        namespace: row.namespace,
        key: row.key,
        reason: "flagged from editor",
      }).then(function () {
        return post("/api/ops/improve", {
          project: state.project,
          locales: [state.locale],
          keys: [keyId],
          flagged: true,
        });
      }).then(function (data) {
        showError(data.summary || data.error || uiT("ed_queued", "Queued"));
      }).catch(showError);
    }));
    secondary.appendChild(action(uiT("ed_mark_example", "Mark example"), function () {
      post("/api/mark-example", { locale: state.locale, namespace: row.namespace, key: row.key });
    }));
    pane.appendChild(secondary);
    var whyBox = el("div", "field-hint");
    whyBox.setAttribute("role", "status");
    pane.appendChild(whyBox);

    var note = document.createElement("textarea");
    note.value = row.llmNote || row.note || "";
    note.setAttribute("aria-label", uiT("ed_context_note", "Context note"));
    var saveNote = action(uiT("ed_save_note", "Save note"), function () {
      post("/api/context", { namespace: row.namespace, key: row.key, llmNote: note.value });
    });
    pane.appendChild(el("label", "field", uiT("ed_context_note", "Context note"))).appendChild(note);
    if (row.scanHint) {
      pane.appendChild(el(
        "p", "field-hint",
        uiT("ed_from_last_scan", "From the last scan:") + " " + row.scanHint,
      ));
    }
    pane.appendChild(saveNote);

    var tagsInput = document.createElement("input");
    tagsInput.type = "text";
    tagsInput.value = (row.tags || []).join(", ");
    tagsInput.placeholder = uiT("tags_placeholder", "checkout, legal");
    tagsInput.setAttribute("aria-label", uiT("tags_label", "Tags"));
    pane.appendChild(el("label", "field", uiT("tags_label", "Tags"))).appendChild(tagsInput);
    pane.appendChild(el("p", "hint", uiT("tags_hint", "Run translate or improve on a tag with --tag.")));
    pane.appendChild(action(uiT("tags_save", "Save tags"), function () {
      post("/api/context", {
        namespace: row.namespace, key: row.key,
        tags: tagsInput.value.split(",").map(function (t) { return t.trim(); }).filter(Boolean),
      });
    }));

    var file = document.createElement("input");
    file.type = "file";
    file.accept = "image/png,image/jpeg";
    file.setAttribute("aria-label", uiT("shots_upload_label", "Attach a screenshot"));
    var uploadNote = el("p", "hint");
    uploadNote.setAttribute("role", "status");
    file.addEventListener("change", function () {
      var chosen = file.files && file.files[0];
      if (!chosen) return;
      uploadNote.className = "hint";
      uploadNote.textContent = uiT("shots_uploading", "Uploading…");
      var reader = new FileReader();
      reader.onload = function () {
        var text = String(reader.result || "");
        var comma = text.indexOf(",");
        post("/api/screenshot-upload", {
          namespace: row.namespace,
          key: row.key,
          screen: row.screen || row.key,
          data: comma >= 0 ? text.slice(comma + 1) : text,
        }).then(function (res) {
          if (!res || !res.ok) {
            uploadNote.className = "search-error";
            uploadNote.textContent = uiT("shots_upload_failed", "Screenshot not saved:") + " "
              + ((res && (res.error || res.message)) || "");
            return;
          }
          file.value = "";
          uploadNote.textContent = uiT("shots_upload_done", "Screenshot attached. It is shown below.");
          var old = document.getElementById("shot-links");
          if (old) old.remove();
          renderScreenshotLinks(pane, row);
        }, function (err) {
          uploadNote.className = "search-error";
          uploadNote.textContent = uiT("shots_upload_failed", "Screenshot not saved:") + " "
            + String((err && err.message) || err);
        });
      };
      reader.readAsDataURL(chosen);
    });
    pane.appendChild(el("label", "field", uiT("shots_upload_label", "Attach a screenshot"))).appendChild(file);
    pane.appendChild(uploadNote);
    renderScreenshotLinks(pane, row);
    scheduleValidate(row);
    applyStoredInsert();
  }

  function applyStoredInsert(attempt) {
    var stored;
    try { stored = sessionStorage.getItem("llm_tm_insert"); } catch (err) { return; }
    if (!stored) return;
    var field = insertTarget();
    if (!field) {
      // Row / plural fields may paint after the TM "Use" click — retry briefly.
      if ((attempt || 0) < 8) {
        window.requestAnimationFrame(function () { applyStoredInsert((attempt || 0) + 1); });
      }
      return;
    }
    field.value = stored;
    try { sessionStorage.removeItem("llm_tm_insert"); } catch (err) { /* ignore */ }
    field.dispatchEvent(new Event("input", { bubbles: true }));
  }

  function insertTarget() {
    var active = document.activeElement;
    if (active && active.id && active.id.indexOf("plural-") === 0) return active;
    return document.getElementById("plural-other") || document.getElementById("translation-field");
  }

  function useTranslation(text) {
    var field = insertTarget();
    if (!field) return;
    field.value = text;
    field.dispatchEvent(new Event("input", { bubbles: true }));
  }

})(window);
