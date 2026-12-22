/* Screenshots page (ADR-170): capture where each string is used, follow the run, stop and resume. */
(function () {
  var page = document.getElementById("page");
  var root = document.getElementById("page-body");
  var select = document.getElementById("project-select");
  if (!page || page.dataset.page !== "screens" || !root || !select) return;

  var timer = null;
  var chosenPages = null;
  var chosenLocales = null;

  function uiT(key, fallback) {
    return (window.uiT || function (k, f) { return f != null ? f : k; })(key, fallback);
  }

  function el(tag, className, text) { return window.uiEl(tag, className, text); }

  function fill(text, values) {
    return Object.keys(values).reduce(function (out, name) {
      return out.split("{" + name + "}").join(String(values[name]));
    }, text);
  }

  function op(body) {
    return LLMApi.apiPost("/api/ops/capture-screens", Object.assign({ project: select.value || "" }, body));
  }

  function button(label, cls, fn) {
    var b = el("button", "btn" + (cls ? " " + cls : ""), label);
    b.type = "button";
    b.addEventListener("click", function () {
      b.disabled = true;
      Promise.resolve(fn()).catch(showError).then(function () { b.disabled = false; });
    });
    return b;
  }

  function showError(err) {
    root.appendChild(el("p", "search-error", String((err && err.message) || err)));
  }

  function after(res) {
    if (res && res.ok === false) throw new Error(res.summary || res.error || "failed");
    gallery.locales = null;  // merged or pruned: rebuild the gallery too
    return load();
  }

  function checklist(name, items, chosen, onChange) {
    var box = el("fieldset", "screens-pick");
    box.appendChild(el("legend", "", name));
    items.forEach(function (item) {
      var label = el("label", "screens-check");
      var input = document.createElement("input");
      input.type = "checkbox";
      input.value = item;
      input.checked = chosen.indexOf(item) >= 0;
      input.addEventListener("change", function () {
        var picked = Array.prototype.filter.call(box.querySelectorAll("input"), function (i) { return i.checked; })
          .map(function (i) { return i.value; });
        onChange(picked);
      });
      label.appendChild(input);
      label.appendChild(document.createTextNode(" " + item));
      box.appendChild(label);
    });
    return box;
  }

  function start(mode) {
    var body = { action: "start", mode: mode };
    if (chosenPages && chosenPages.length) body.pages = chosenPages;
    if (chosenLocales && chosenLocales.length) body.locales = chosenLocales;
    return op(body).then(after);
  }

  function countsCard(data) {
    var c = data.counts || {};
    var card = el("div", "settings-card screens-counts");
    card.appendChild(el("h3", "", uiT("screens_title", "Screenshots of every string")));
    card.appendChild(el("p", "", fill(uiT("screens_have", "{n} of {total} strings have a screenshot ({images} images)."),
      { n: c.located || 0, total: c.strings || 0, images: c.images || 0 })));
    var facts = el("ul", "screens-facts");
    facts.appendChild(el("li", "", fill(uiT("screens_new", "{n} new texts without a screenshot"), { n: c["new"] || 0 })));
    facts.appendChild(el("li", "", fill(uiT("screens_stale", "{n} outdated screenshots"), { n: c.stale || 0 })));
    card.appendChild(facts);
    card.appendChild(el("p", "field-hint", uiT("screens_how",
      "The capture opens each page in a browser in en-XX, where every string carries an invisible id, then in each language. It stores the place of each string and checks that translations fit.")));
    return card;
  }

  // (f) How far the capture is: units done plus the share of the current page's click states.
  function progressBlock(p) {
    var box = el("div", "screens-progress");
    if (!p) return box;
    var bar = document.createElement("progress");
    bar.max = 100;
    bar.value = Math.round((p.fraction || 0) * 100);
    bar.setAttribute("aria-label", uiT("screens_progress", "Capture progress"));
    box.appendChild(bar);
    var phase = {
      keys: uiT("screens_phase_keys", "finding strings"),
      start: uiT("screens_phase_start", "opening the page"),
      capture: p.steps > 1
        ? fill(uiT("screens_phase_capture_n", "capturing state {n} of {total}"), { n: (p.step || 0) + 1, total: p.steps })
        : uiT("screens_phase_capture", "capturing"),
    }[p.phase] || "";
    var bits = [[p.locale, p.page].filter(Boolean).join(" · "), phase, bar.value + "%"].filter(Boolean);
    if (p.eta != null) {
      bits.push(p.eta >= 90
        ? fill(uiT("screens_eta_min", "about {n} min left"), { n: Math.max(1, Math.round(p.eta / 60)) })
        : fill(uiT("screens_eta_s", "about {n} s left"), { n: p.eta }));
    }
    box.appendChild(el("p", "hint", bits.join(" — ")));
    return box;
  }

  // (e) Requests made while a capture ran; the running capture takes them in order when it ends.
  function waitingList(items) {
    var box = el("div", "screens-waiting");
    if (!items || !items.length) return box;
    box.appendChild(el("h4", "", fill(uiT("screens_waiting", "Waiting to run ({n})"), { n: items.length })));
    var list = el("ul", "screens-facts");
    items.forEach(function (r) {
      var li = el("li", "", [(r.pages || []).join(", ") || uiT("screens_all_pages", "all pages"),
        (r.locales || []).join(", ")].filter(Boolean).join(" · "));
      li.appendChild(document.createTextNode(" "));
      li.appendChild(button(uiT("screens_remove", "Remove"), "btn-small", function () {
        return op({ action: "dequeue", request: r.id }).then(after);
      }));
      list.appendChild(li);
    });
    box.appendChild(list);
    return box;
  }

  // (e) Recapture some pages now, or after the running capture. The source language is the layout baseline.
  function regenerate(pages, locale) {
    var locales = [gallery.source || ""];
    if (locale && locale !== gallery.source) locales.push(locale);
    return op({ action: "start", mode: "all", pages: pages, locales: locales.filter(Boolean), queue: true })
      .then(function (res) {
        if (res && res.ok === false) throw new Error(res.summary || res.error || "failed");
        flash(res.summary || uiT("screens_regen_started", "Capture started."));
        return load();
      });
  }

  var notice = null;
  function flash(text) {
    notice = { text: text, until: Date.now() + 10000 };
  }

  function noticeCard() {
    if (!notice || Date.now() > notice.until) return null;
    var note = el("p", "settings-card screens-flash", notice.text);
    note.setAttribute("role", "status");
    return note;
  }

  function runCard(data) {
    var card = el("div", "settings-card screens-run");
    var run = data.run;
    if (data.running && run) {
      var done = run.units.filter(function (u) { return u.status === "done"; }).length;
      card.appendChild(el("p", "", fill(uiT("screens_running", "Capturing: {done} of {total} pages done."),
        { done: done, total: run.units.length })));
      card.appendChild(progressBlock(data.progress));
      card.appendChild(button(uiT("screens_stop", "Stop"), "", function () { return op({ action: "stop" }).then(after); }));
      card.appendChild(el("p", "field-hint", uiT("screens_stop_hint", "Stop ends after the page in progress; you can resume later.")));
      card.appendChild(waitingList(data.waiting));
      return card;
    }
    if (!data.script) {
      card.appendChild(el("p", "field-hint", uiT("screens_no_script",
        "Capture needs the engine checkout with experiments/ and Playwright (extra e2e).")));
      return card;
    }
    if (!(data.qaPages || []).length) {
      card.appendChild(el("p", "field-hint", uiT("screens_no_qa",
        "Add a [qa] section with base_url and pages to .llm-localize.toml first.")));
      return card;
    }
    if (chosenPages === null) chosenPages = data.qaPages.slice();
    if (chosenLocales === null) chosenLocales = [data.source].concat(data.active || []);
    card.appendChild(checklist(uiT("screens_pages", "Pages"), data.qaPages, chosenPages,
      function (v) { chosenPages = v; }));
    card.appendChild(checklist(uiT("screens_locales", "Languages"), data.locales || [], chosenLocales,
      function (v) { chosenLocales = v; }));
    var actions = el("div", "actions");
    var c = data.counts || {};
    actions.appendChild(button(fill(uiT("screens_run_new", "Capture {n} new texts"), { n: c["new"] || 0 }),
      "btn-primary", function () { return start("new"); }));
    actions.appendChild(button(fill(uiT("screens_run_stale", "Update {n} outdated"), { n: c.stale || 0 }),
      "", function () { return start("stale"); }));
    actions.appendChild(button(uiT("screens_run_all", "Capture all again"), "", function () { return start("all"); }));
    card.appendChild(actions);
    card.appendChild(el("p", "field-hint", uiT("screens_app_hint",
      "The app must be running at the [qa] base_url.")));
    card.appendChild(waitingList(data.waiting));
    if (data.resumable && run) {
      var done2 = run.units.filter(function (u) { return u.status === "done"; }).length;
      card.appendChild(el("p", "", fill(uiT("screens_stopped", "The last capture stopped after {done} of {total} pages."),
        { done: done2, total: run.units.length })));
      var more = el("div", "actions");
      more.appendChild(button(uiT("screens_resume", "Resume"), "", function () { return op({ action: "resume" }).then(after); }));
      more.appendChild(button(uiT("screens_use_partial", "Use what was captured"), "",
        function () { return op({ action: "merge" }).then(after); }));
      card.appendChild(more);
      run.units.filter(function (u) { return u.status === "failed"; }).forEach(function (u) {
        card.appendChild(el("p", "search-error", u.id + ": " + (u.error || "")));
      });
    }
    return card;
  }

  function layoutCard(data) {
    var layout = (data.counts || {}).layout || {};
    var locales = Object.keys(layout);
    if (!locales.length) return null;
    var card = el("div", "settings-card screens-layout");
    card.appendChild(el("h3", "", uiT("screens_layout", "Translations that do not fit")));
    locales.sort().forEach(function (loc) {
      var kinds = layout[loc];
      var line = Object.keys(kinds).sort().map(function (kind) {
        return uiT("shots_layout_" + kind, kind) + " " + kinds[kind].length;
      }).join(", ");
      card.appendChild(el("p", "", loc + ": " + line));
    });
    card.appendChild(button(uiT("screens_ingest", "Send to the review queue"), "", function () {
      return op({ action: "ingest" }).then(after);
    }));
    return card;
  }

  // ---- Gallery: every kept screenshot, and for each one the texts on it (ADR-170) ----
  var statusArea = el("div", "screens-status");
  var galleryArea = el("div", "settings-card screens-gallery");
  var gallery = { locale: "", filter: "", problemsOnly: false, tiles: [], open: -1, key: "", editing: "" };
  var wasRunning = false;

  function loadImage(img, name) {
    LLMApi.apiBlob("/api/screenshot", { project: select.value || "", capture: name })
      .then(function (blob) { if (blob) img.src = URL.createObjectURL(blob); })
      .catch(function () { img.alt = name; });
  }

  function box(region, cls) {
    var mark = el("div", "shot-region" + (cls ? " " + cls : ""));
    mark.style.left = region.x * 100 + "%";
    mark.style.top = region.y * 100 + "%";
    mark.style.width = region.w * 100 + "%";
    mark.style.height = region.h * 100 + "%";
    return mark;
  }

  // Catalogue values may carry markup ("llm<span class=...>"); show the words, as on screen.
  function plain(text) {
    return String(text).replace(/<[^>]*>/g, "");
  }

  function editorHref(item) {
    var q = new URLSearchParams({ locale: gallery.locale, key: item.key });
    if (item.namespace) q.set("namespace", item.namespace);
    if (select.value) q.set("project", select.value);
    return "/app/editor?" + q.toString();
  }

  function matches(tile) {
    if (gallery.problemsOnly && !tile.problems) return false;
    var f = gallery.filter;
    if (!f) return true;
    if ([tile.page, tile.title, tile.description].some(function (v) { return v && v.toLowerCase().indexOf(f) >= 0; })) {
      return true;
    }
    return tile.texts.some(function (t) {
      return [t.label, t.source, t.target].some(function (v) { return v && v.toLowerCase().indexOf(f) >= 0; });
    });
  }

  function textMatches(t) {
    var f = gallery.filter;
    return !!f && [t.label, t.source, t.target].some(function (v) { return v && v.toLowerCase().indexOf(f) >= 0; });
  }

  function galleryControls(locales) {
    var bar = el("div", "screens-gallery-bar");
    var pick = document.createElement("select");
    pick.setAttribute("aria-label", uiT("screens_locales", "Languages"));
    locales.forEach(function (loc) {
      var o = document.createElement("option");
      o.value = loc;
      o.textContent = loc;
      o.selected = loc === gallery.locale;
      pick.appendChild(o);
    });
    pick.addEventListener("change", function () { gallery.locale = pick.value; gallery.open = -1; fetchTiles(); });
    var search = document.createElement("input");
    search.type = "search";
    search.value = gallery.filter;
    search.placeholder = uiT("screens_search", "Search page, key or text");
    search.setAttribute("aria-label", search.placeholder);
    search.addEventListener("input", function () { gallery.filter = search.value.trim().toLowerCase(); renderGallery(); });
    var only = el("label", "screens-check");
    var cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = gallery.problemsOnly;
    cb.addEventListener("change", function () { gallery.problemsOnly = cb.checked; renderGallery(); });
    only.appendChild(cb);
    only.appendChild(document.createTextNode(" " + uiT("screens_only_problems", "Only with layout problems")));
    var all = el("label", "screens-check");
    var boxesCb = document.createElement("input");
    boxesCb.type = "checkbox";
    boxesCb.checked = showAllBoxes();
    boxesCb.addEventListener("change", function () {
      try { localStorage.setItem(BOXES_KEY, boxesCb.checked ? "1" : "0"); } catch (err) { /* private mode */ }
      var big = galleryArea.querySelector(".screens-big");
      if (big) big.classList.toggle("show-all", boxesCb.checked);
    });
    all.appendChild(boxesCb);
    all.appendChild(document.createTextNode(" " + uiT("screens_show_boxes", "Show all boxes")));
    bar.appendChild(pick);
    bar.appendChild(search);
    bar.appendChild(only);
    bar.appendChild(all);
    return bar;
  }

  // (a) Boxes are faint until hovered; this keeps them all visible, as before.
  var BOXES_KEY = "llm_screens_all_boxes";
  function showAllBoxes() {
    try { return localStorage.getItem(BOXES_KEY) === "1"; } catch (err) { return false; }
  }

  function canEdit() {
    var me = window.__LLM_ME || null;
    return !(me && me.authenticated && me.role === "Viewer");
  }

  function thumb(tile, index) {
    var b = el("button", "screens-thumb");
    b.type = "button";
    var wrap = el("div", "shot-wrap");
    var img = document.createElement("img");
    img.alt = uiT("shots_alt", "Screenshot of {page}").replace("{page}", tile.page);
    img.loading = "lazy";
    wrap.appendChild(img);
    b.appendChild(wrap);
    var cap = el("span", "screens-thumb-cap", tile.title || tile.page);
    if (tile.title) cap.title = tile.page;
    b.appendChild(cap);
    var meta = fill(uiT("screens_texts_on", "{n} texts"), { n: tile.texts.length });
    var line = el("span", "hint", meta);
    if (tile.problems) {
      line.appendChild(document.createTextNode(" · "));
      line.appendChild(el("span", "screens-bad", fill(uiT("screens_problems", "{n} do not fit"), { n: tile.problems })));
    }
    b.appendChild(line);
    b.addEventListener("click", function () { openTile(index); });
    loadImage(img, tile.image);
    return b;
  }

  function openTile(index) {
    gallery.open = index;
    var tile = gallery.tiles[index];
    if (tile) history.replaceState(null, "", "#shot=" + encodeURIComponent(tile.image) + "&locale=" + encodeURIComponent(gallery.locale));
    renderGallery();
    galleryArea.scrollIntoView({ block: "start" });
  }

  function viewer(tile, index, visible) {
    var view = el("div", "screens-viewer");
    var nav = el("div", "actions");
    nav.appendChild(button(uiT("screens_back", "All screenshots"), "", function () {
      gallery.open = -1;
      history.replaceState(null, "", location.pathname + location.search);
      renderGallery();
    }));
    var pos = visible.indexOf(index);
    var prev = button(uiT("screens_prev", "Previous"), "", function () { openTile(visible[pos - 1]); });
    prev.disabled = pos <= 0;
    var next = button(uiT("screens_next", "Next"), "", function () { openTile(visible[pos + 1]); });
    next.disabled = pos < 0 || pos >= visible.length - 1;
    nav.appendChild(prev);
    nav.appendChild(next);
    nav.appendChild(button(uiT("screens_regenerate", "Regenerate"), "", function () {
      return regenerate([tile.page], tile.locale);
    }));
    view.appendChild(nav);
    view.appendChild(screenHeader(tile));

    var editable = canEdit() && tile.locale !== (gallery.source || "");
    var body = el("div", "screens-viewer-body");
    var wrap = el("div", "shot-wrap screens-big" + (showAllBoxes() ? " show-all" : ""));
    var img = document.createElement("img");
    img.alt = uiT("shots_alt", "Screenshot of {page}").replace("{page}", tile.page);
    wrap.appendChild(img);
    loadImage(img, tile.image);
    var list = el("ol", "screens-texts");
    list.setAttribute("aria-label", uiT("screens_texts_title", "Texts on this screenshot"));
    var rows = [];

    function pickText(i, edit) {
      var t = tile.texts[i];
      gallery.key = t.label;
      rows.forEach(function (r, j) { r.classList.toggle("is-current", j === i); });
      if (edit && editable) openEditor(rows[i], t, tile);
      rows[i].scrollIntoView({ block: "nearest", behavior: "smooth" });
    }

    tile.texts.forEach(function (t, i) {
      var bad = (t.findings || []).length > 0;
      var marks = (t.regions || []).map(function (r, j) {
        var m = box(r, (bad ? "is-problem " : "") + "is-numbered is-pickable");
        // The innermost (smallest) box sits on top, so a click picks the text under the pointer.
        m.style.zIndex = String(10 + Math.round((1 - Math.min(1, (r.w || 0) * (r.h || 0))) * 1000));
        m.title = plain(t.target != null ? t.target : t.source || t.label);
        if (j === 0) m.appendChild(el("span", "screens-num", String(i + 1)));
        m.addEventListener("click", function () { pickText(i, true); });
        m.addEventListener("mouseenter", function () { row.classList.add("is-hot"); });
        m.addEventListener("mouseleave", function () { row.classList.remove("is-hot"); });
        wrap.appendChild(m);
        return m;
      });
      var row = el("li", "screens-text" + (textMatches(t) ? " is-match" : "") + (gallery.key === t.label ? " is-current" : ""));
      row.value = i + 1;
      rows.push(row);
      var main = el("div", "screens-text-main");
      main.appendChild(el("span", "screens-text-target", t.target != null ? plain(t.target) : uiT("screens_no_text", "(no translation)")));
      if (tile.locale !== (gallery.source || "") && t.source != null) {
        main.appendChild(el("span", "hint screens-text-source", plain(t.source)));
      }
      if (editable) {
        main.classList.add("is-editable");
        main.title = uiT("screens_click_to_edit", "Click to edit");
        main.addEventListener("click", function () { pickText(i, true); });
      }
      row.appendChild(main);
      var meta = el("div", "screens-text-meta");
      var link = el("a", "screens-key", t.label);
      link.href = editorHref(t);
      link.title = uiT("screens_open_editor", "Open in the editor");
      meta.appendChild(link);
      if (t.role) meta.appendChild(el("span", "hint", t.role));
      (t.stale || []).forEach(function (reason) {
        var text = reason === "english_changed"
          ? uiT("shots_stale_en", "English changed since this screenshot")
          : uiT("shots_stale_text", "The translation changed since this screenshot");
        meta.appendChild(el("span", "pill pill-stale", text));
      });
      (t.findings || []).forEach(function (f) {
        meta.appendChild(el("span", "pill pill-missing", uiT("shots_layout_" + f.kind, f.kind) + (f.px ? " " + f.px + "px" : "")));
      });
      if (t.edited) {
        meta.appendChild(button(uiT("screens_regenerate_this", "Regenerate this screenshot"), "btn-small", function () {
          return regenerate([tile.page], tile.locale);
        }));
      }
      row.appendChild(meta);
      function on() { marks.forEach(function (m) { m.classList.add("is-hot"); }); row.classList.add("is-hot"); }
      function off() { marks.forEach(function (m) { m.classList.remove("is-hot"); }); row.classList.remove("is-hot"); }
      row.addEventListener("mouseenter", on);
      row.addEventListener("mouseleave", off);
      link.addEventListener("focus", on);
      link.addEventListener("blur", off);
      list.appendChild(row);
      if (gallery.editing === t.label && editable) openEditor(row, t, tile);
    });
    body.appendChild(wrap);
    var side = el("div", "screens-side");
    side.appendChild(el("h4", "", fill(uiT("screens_texts_count", "{n} texts on this screenshot"), { n: tile.texts.length })));
    if (editable) side.appendChild(el("p", "hint", uiT("screens_edit_hint", "Click a box or a text to edit it here.")));
    side.appendChild(list);
    body.appendChild(side);
    view.appendChild(body);
    var current = rows.filter(function (r) { return r.classList.contains("is-current"); })[0];
    if (current) setTimeout(function () { current.scrollIntoView({ block: "nearest" }); }, 0);
    return view;
  }

  // (d) The screen's title and description, shared by every tile of the same page state.
  function screenHeader(tile) {
    var head = el("div", "screens-head");
    var title = el("h3", "", (tile.title || tile.page) + " · " + tile.locale);
    head.appendChild(title);
    if (tile.title) head.appendChild(el("p", "hint", tile.page));
    if (tile.description) head.appendChild(el("p", "screens-desc", tile.description));
    if (!canEdit()) return head;
    head.appendChild(button(tile.title || tile.description
      ? uiT("screens_note_edit", "Edit title and description")
      : uiT("screens_note_add", "Add a title and description"), "btn-small", function () {
      var form = el("div", "screens-note-form");
      var name = document.createElement("input");
      name.type = "text";
      name.maxLength = 200;
      name.value = tile.title || "";
      name.placeholder = uiT("screens_note_title", "Title, e.g. Checkout › Payment");
      name.setAttribute("aria-label", uiT("screens_note_title_label", "Screen title"));
      var about = document.createElement("textarea");
      about.rows = 3;
      about.maxLength = 2000;
      about.value = tile.description || "";
      about.placeholder = uiT("screens_note_desc", "What this screen is for (optional)");
      about.setAttribute("aria-label", uiT("screens_note_desc_label", "Screen description"));
      form.appendChild(name);
      form.appendChild(about);
      form.appendChild(el("p", "field-hint", uiT("screens_note_hint",
        "Shown to people browsing screenshots, and to the model when [prompt] ui_context is on.")));
      var actions = el("div", "actions");
      actions.appendChild(button(uiT("screens_save", "Save"), "btn-primary", function () {
        var step = Number(String(tile.screen || "").split("#").pop()) || 0;
        return op({ action: "note", page: tile.page, step: step, title: name.value, description: about.value })
          .then(function (res) {
            if (res && res.ok === false) throw new Error(res.summary || res.error || "failed");
            var note = (res && res.data && res.data.note) || {};
            gallery.tiles.forEach(function (t) {
              if (t.screen === tile.screen) { t.title = note.title || ""; t.description = note.description || ""; }
            });
            renderGallery();
          });
      }));
      actions.appendChild(button(uiT("screens_cancel", "Cancel"), "", function () { form.replaceWith(again); }));
      form.appendChild(actions);
      var again = head.querySelector(".screens-note-btn");
      if (again) again.replaceWith(form);
      name.focus();
    }));
    head.lastChild.classList.add("screens-note-btn");
    return head;
  }

  // (b) Basic editing in place; the editor link stays for plural forms, history and checks.
  function openEditor(row, t, tile) {
    if (row.querySelector(".screens-edit")) return;
    gallery.editing = t.label;
    var form = el("div", "screens-edit");
    var area = document.createElement("textarea");
    area.rows = Math.min(6, Math.max(2, Math.ceil(String(t.target || t.source || "").length / 40)));
    area.value = t.target != null ? t.target : "";
    area.setAttribute("aria-label", fill(uiT("screens_edit_label", "Translation of {key}"), { key: t.label }));
    var err = el("p", "search-error");
    err.hidden = true;
    function close() { gallery.editing = ""; form.remove(); }
    function save() {
      var value = area.value;
      return LLMApi.apiPost("/api/save", {
        project: select.value || "", locale: tile.locale, namespace: t.namespace || "", key: t.key, value: value,
      }).then(function (res) {
        if (!res || res.ok === false) throw new Error((res && (res.error || res.summary)) || "save failed");
        t.target = value;
        t.edited = true;
        if ((t.stale || []).indexOf("text_changed") < 0) t.stale = (t.stale || []).concat(["text_changed"]);
        gallery.editing = "";
        renderGallery();
      }).catch(function (e) {
        err.hidden = false;
        err.textContent = String((e && e.message) || e);
      });
    }
    area.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); save(); }
      if (ev.key === "Escape") { ev.preventDefault(); close(); }
    });
    form.appendChild(area);
    form.appendChild(err);
    var actions = el("div", "actions");
    actions.appendChild(button(uiT("screens_save", "Save"), "btn-primary", save));
    actions.appendChild(button(uiT("screens_cancel", "Cancel"), "", function () { close(); }));
    var adv = el("a", "screens-advanced", uiT("screens_advanced", "Advanced editing ↗"));
    adv.href = editorHref(t);
    actions.appendChild(adv);
    form.appendChild(actions);
    form.appendChild(el("p", "field-hint", uiT("screens_edit_keys", "Ctrl+Enter saves, Esc cancels.")));
    row.appendChild(form);
    area.focus();
  }

  function renderGallery() {
    var keep = galleryArea.querySelector(".screens-gallery-bar");
    var focused = document.activeElement;
    var refocus = keep && keep.contains(focused) ? focused.type || focused.tagName : null;
    galleryArea.replaceChildren(el("h3", "", uiT("screens_browse", "Browse screenshots")));
    galleryArea.appendChild(galleryControls(gallery.locales || [gallery.locale]));
    if (refocus) {
      var again = galleryArea.querySelector(refocus === "search" ? "input[type=search]" : refocus === "checkbox" ? "input[type=checkbox]" : "select");
      if (again) { again.focus(); if (again.type === "search") again.setSelectionRange(again.value.length, again.value.length); }
    }
    var visible = [];
    gallery.tiles.forEach(function (tile, i) { if (matches(tile)) visible.push(i); });
    if (gallery.open >= 0 && gallery.tiles[gallery.open]) {
      galleryArea.appendChild(viewer(gallery.tiles[gallery.open], gallery.open, visible));
      return;
    }
    if (!gallery.tiles.length) {
      galleryArea.appendChild(el("p", "empty-state", uiT("screens_none", "No screenshots for this language yet.")));
      return;
    }
    var shown = el("div", "screens-showing");
    shown.appendChild(el("p", "hint", fill(uiT("screens_showing", "{n} of {total} screenshots"),
      { n: visible.length, total: gallery.tiles.length })));
    var pages = [];
    visible.forEach(function (i) { if (pages.indexOf(gallery.tiles[i].page) < 0) pages.push(gallery.tiles[i].page); });
    if (pages.length) {
      shown.appendChild(button(fill(uiT("screens_regenerate_pages", "Regenerate these ({n} pages)"), { n: pages.length }),
        "btn-small", function () { return regenerate(pages, gallery.locale); }));
    }
    galleryArea.appendChild(shown);
    var grid = el("div", "screens-grid");
    visible.forEach(function (i) { grid.appendChild(thumb(gallery.tiles[i], i)); });
    galleryArea.appendChild(grid);
  }

  function fetchTiles(openImage) {
    var asked = select.value + "|" + gallery.locale;
    return LLMApi.apiGet("/api/screens", { project: select.value || "", view: "tiles", locale: gallery.locale })
      .then(function (res) {
        if (select.value + "|" + gallery.locale !== asked) return;  // superseded
        gallery.tiles = (res && res.tiles) || [];
        gallery.source = res && res.source;
        if (openImage) {
          gallery.open = -1;
          gallery.tiles.forEach(function (t, i) { if (t.image === openImage && gallery.open < 0) gallery.open = i; });
        }
        renderGallery();
      })
      .catch(function (err) { galleryArea.replaceChildren(el("p", "search-error", String(err && err.message || err))); });
  }

  function startGallery(data) {
    var locales = data.locales || [];
    gallery.locales = locales;
    var hash = new URLSearchParams(location.hash.replace(/^#/, ""));
    var query = new URLSearchParams(location.search);
    var wanted = hash.get("locale") || query.get("locale");
    gallery.key = query.get("key") || "";
    // "All screenshots of this text" (editor): no screenshot chosen, so show the ones that hold this key.
    if (gallery.key && !hash.get("shot") && !gallery.filter) gallery.filter = gallery.key.toLowerCase();
    if (!gallery.locale || locales.indexOf(gallery.locale) < 0) {
      gallery.locale = wanted && locales.indexOf(wanted) >= 0 ? wanted : (data.active || [])[0] || data.source || locales[0] || "";
    }
    return fetchTiles(hash.get("shot") || "");
  }

  function load() {
    if (timer) { clearTimeout(timer); timer = null; }
    if (!root.contains(statusArea)) root.replaceChildren(statusArea, galleryArea);
    var asked = select.value;
    return op({ action: "status" }).then(function (res) {
      if (select.value !== asked) return;  // the project changed while this was loading
      var data = (res && res.data) || {};
      if (!res || res.ok === false) {
        statusArea.replaceChildren(el("p", "empty-state", (res && (res.summary || res.error)) || uiT("screens_failed", "Could not load the capture status.")));
        return;
      }
      var parts = [noticeCard(), countsCard(data), runCard(data), layoutCard(data)].filter(Boolean);
      statusArea.replaceChildren.apply(statusArea, parts);
      // Build the gallery once per project, and again when a capture finishes.
      if (!gallery.locales || (wasRunning && !data.running)) startGallery(data);
      wasRunning = !!data.running;
      if (data.running) timer = setTimeout(load, 1500);
    });
  }

  select.addEventListener("change", function () {
    chosenPages = null; chosenLocales = null;
    gallery = { locale: "", filter: "", problemsOnly: false, tiles: [], open: -1, key: "", editing: "" };
    load();
  });
  // Links from the editor carry ?project=; switch to it once the selector is filled.
  var linked = new URLSearchParams(location.search).get("project");
  function first() {
    var want = linked;
    linked = null;
    if (want && select.value !== want &&
        Array.prototype.some.call(select.options, function (o) { return o.value === want; })) {
      select.value = want;
      select.dispatchEvent(new Event("change", { bubbles: true }));  // the listener reloads
      return;
    }
    load();
  }
  if (LLMApi.onProjectReady) LLMApi.onProjectReady(function () { return linked ? first() : load(); });
  else load();
})();
