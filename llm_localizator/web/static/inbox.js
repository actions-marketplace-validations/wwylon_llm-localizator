/* Agent inbox on Home (ADR-164): what the coding agent changed that no person has
   approved yet, grouped into batches, with a risk summary and three actions —
   review in the editor, approve the batch, or send the agent a note. */
(function () {
  "use strict";

  var mount = document.getElementById("agent-inbox");
  if (!mount) return;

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

  function when(ts) {
    var d = new Date(ts);
    if (isNaN(d.getTime())) return ts || "";
    return d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
  }

  function chip(cls, n, label) {
    return el("span", "inbox-risk " + cls, String(n) + " " + label);
  }

  function approveBatch(batch, button) {
    var high = batch.risk.high || 0;
    var msg = uiT("inbox_approve_confirm", "Approve {n} strings in {locale}?").
      replace("{n}", String(batch.total)).replace("{locale}", batch.locale);
    if (high) {
      msg += " " + uiT("inbox_approve_high", "{n} of them look risky.").replace("{n}", String(high));
    }
    if (!window.confirm(msg)) return;
    button.disabled = true;
    LLMApi.apiPostItems("/api/verify", { project: project(), locale: batch.locale, verify: true },
      batch.keys.map(function (k) { return { namespace: k.namespace, key: k.key, expectedValue: k.value }; })
    ).then(load, load);
  }

  function rejectBatch(batch, button) {
    var msg = uiT("inbox_reject_confirm", "Undo the agent's {n} edits in {locale}? Each string goes back to its value before the agent changed it.")
      .replace("{n}", String(batch.total)).replace("{locale}", batch.locale);
    if (!window.confirm(msg)) return;
    button.disabled = true;
    LLMApi.apiPost("/api/agent-batches/reject", {
      project: project(), locale: batch.locale,
      keys: batch.keys.map(function (k) { return { namespace: k.namespace, key: k.key }; }),
    }).then(load, load);
  }

  function noteForm(batch, card) {
    if (card.querySelector(".inbox-note")) return;
    var form = el("form", "inbox-note");
    var label = el("label", "", uiT("inbox_note_label", "Note for the agent"));
    var area = document.createElement("textarea");
    area.rows = 3;
    area.required = true;
    area.placeholder = uiT("inbox_note_ph", "e.g. Polish UI uses informal \"ty\"; redo the plural for {n} items.");
    label.appendChild(area);
    form.appendChild(label);
    var send = el("button", "btn btn-primary", uiT("inbox_note_send", "Send note"));
    send.type = "submit";
    var status = el("span", "inbox-note-status", "");
    form.appendChild(send);
    form.appendChild(status);
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var first = batch.keys[0];
      LLMApi.apiPost("/api/review/tickets", {
        project: project(),
        locale: batch.locale,
        namespace: first.namespace,
        key: first.key,
        reason: "for-agent",
        title: area.value.trim().split("\n")[0].slice(0, 80),
        description: area.value.trim(),
      }).then(function (res) {
        status.textContent = res && res.ok
          ? uiT("inbox_note_sent", "Sent. The agent gets it with its next agent-backlog.")
          : (res && res.error) || "error";
        if (res && res.ok) area.disabled = send.disabled = true;
      });
    });
    card.appendChild(form);
    area.focus();
  }

  function batchCard(batch) {
    var card = el("article", "inbox-batch");
    var main = el("div", "inbox-batch-main");
    var meta = el("div", "inbox-batch-meta");
    meta.appendChild(el("span", "inbox-agent", batch.agent));
    meta.appendChild(el("span", "inbox-when", batch.locale + " · " + when(batch.ended)));
    main.appendChild(meta);
    main.appendChild(el("h3", "inbox-batch-title",
      uiT("inbox_batch_title", "{n} strings waiting for your review").replace("{n}", String(batch.total))));
    var risks = el("div", "inbox-risks");
    if (batch.risk.high) risks.appendChild(chip("is-high", batch.risk.high, uiT("inbox_risk_high", "high risk")));
    if (batch.risk.mid) risks.appendChild(chip("is-mid", batch.risk.mid, uiT("inbox_risk_mid", "to check")));
    if (batch.risk.unscored) risks.appendChild(chip("is-none", batch.risk.unscored, uiT("inbox_risk_none", "not scored")));
    if (batch.risk.ok) risks.appendChild(chip("is-ok", batch.risk.ok, uiT("inbox_risk_ok", "look fine")));
    main.appendChild(risks);
    var worst = batch.keys.slice(0, 3).map(function (k) { return (k.namespace ? k.namespace + "." : "") + k.key; });
    if (worst.length) {
      main.appendChild(el("p", "inbox-keys", uiT("inbox_worst", "Start with:") + " " + worst.join(", ")));
    }
    card.appendChild(main);

    var actions = el("div", "inbox-actions");
    var note = el("button", "btn", uiT("inbox_note", "Send note to agent"));
    note.type = "button";
    note.addEventListener("click", function () { noteForm(batch, card); });
    var approve = el("button", "btn", uiT("inbox_approve", "Approve all"));
    approve.type = "button";
    approve.addEventListener("click", function () { approveBatch(batch, approve); });
    var reject = el("button", "btn btn-danger-quiet", uiT("inbox_reject", "Reject all"));
    reject.type = "button";
    reject.addEventListener("click", function () { rejectBatch(batch, reject); });
    var review = el("a", "btn btn-primary", uiT("inbox_review", "Review {n} strings").replace("{n}", String(batch.total)));
    review.href = href("/app/editor") + "?locale=" + encodeURIComponent(batch.locale);
    actions.appendChild(note);
    actions.appendChild(reject);
    actions.appendChild(approve);
    actions.appendChild(review);
    card.appendChild(actions);
    return card;
  }

  function render(data) {
    mount.replaceChildren();
    var batches = (data && data.batches) || [];
    var notes = (data && data.notes) || [];
    var head = el("div", "inbox-head");
    head.appendChild(el("h2", "", uiT("inbox_title", "Agent inbox")));
    head.appendChild(el("p", "page-sub", batches.length
      ? uiT("inbox_sub", "Work your coding agent did that nobody has approved yet. Riskiest strings first.")
      : uiT("inbox_empty", "Nothing from the agent is waiting. New agent edits show up here for approval.")));
    if (window.LLMHelp) head.appendChild(window.LLMHelp.helpBtn("inbox:general"));
    mount.appendChild(head);
    // Three batches keep Home readable; the rest are one click away.
    var SHOWN = 3;
    batches.slice(0, SHOWN).forEach(function (b) { mount.appendChild(batchCard(b)); });
    if (batches.length > SHOWN) {
      var rest = batches.slice(SHOWN);
      var more = el("button", "btn inbox-more", uiT("inbox_show_all", "Show all {n} batches")
        .replace("{n}", String(batches.length)));
      more.type = "button";
      more.addEventListener("click", function () {
        rest.forEach(function (b) { mount.insertBefore(batchCard(b), more); });
        more.remove();
      });
      mount.appendChild(more);
    }
    if (notes.length) {
      var open = el("p", "inbox-open-notes",
        uiT("inbox_open_notes", "{n} note(s) to the agent are still open.").replace("{n}", String(notes.length)));
      var link = el("a", "", uiT("inbox_see_notes", "See them in Review → Discussions"));
      link.href = href("/app/review");
      open.appendChild(document.createTextNode(" "));
      open.appendChild(link);
      mount.appendChild(open);
    }
    mount.hidden = false;
    var badge = document.getElementById("inbox-badge");
    if (badge) {
      badge.hidden = !(data && data.pendingBatches);
      badge.textContent = data && data.pendingBatches ? String(data.pendingBatches) : "";
    }
  }

  // The project select fires "change" while the startup poll below also loads: without this
  // guard Home asked the server for the same batches twice at once.
  var inflight = "";
  function load() {
    var proj = project();
    if (!window.LLMApi || !proj || inflight === proj) return;
    inflight = proj;
    LLMApi.apiGet("/api/agent-batches", { project: proj }).then(function (data) {
      if (data && data.ok) render(data);
    }).catch(function () {}).then(function () { inflight = ""; });
  }

  var sel = document.getElementById("project-select");
  if (sel) sel.addEventListener("change", load);
  // The project list fills asynchronously; try until it has a value.
  var tries = 0;
  (function wait() {
    if (project()) return load();
    if (tries++ < 40) setTimeout(wait, 100);
  })();
  window.LLMInbox = { reload: load };
})();
