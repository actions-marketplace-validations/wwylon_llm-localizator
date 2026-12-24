(function () {
  // Translation runs on the History page: compare two of them, or bring back the texts from before one (ADR-201, ADR-203).
  var page = document.getElementById("page");
  var root = document.getElementById("page-body");
  var select = document.getElementById("project-select");
  if (!page || page.dataset.page !== "history" || !root || !select) return;

  function uiT(key, fallback) { return (window.uiT || function (k, f) { return f != null ? f : k; })(key, fallback); }
  function el(tag, className, text) { return window.uiEl(tag, className, text); }

  function button(label, onClick) {
    var node = el("button", "btn", label);
    node.type = "button";
    node.addEventListener("click", onClick);
    return node;
  }

  function op(name, body) {
    return LLMApi.apiPost("/api/ops/" + name, Object.assign({ project: select.value || "" }, body)).then(function (data) {
      if (!data || data.ok === false) throw new Error((data && (data.error || data.summary)) || "failed");
      return data.data || {};
    });
  }

  function when(ts) {
    var time = Date.parse(ts);
    return time ? new Date(time).toLocaleString() : (ts || "");
  }

  function figure(outcome, name) {
    if (!outcome || !outcome[name]) return "—";
    if (name === "cost") return "$" + Number(outcome.cost.usd).toFixed(4);
    return outcome.score.mean == null ? "—" : Number(outcome.score.mean).toFixed(3);
  }

  function rowsTable(heads, rows) {
    var node = el("table", "hc-table history-table");
    var body = el("tbody", "");
    var head = el("tr", "");
    heads.forEach(function (text) { head.appendChild(el("th", "", text)); });
    body.appendChild(head);
    rows.forEach(function (cells) {
      var tr = el("tr", "");
      cells.forEach(function (cell) {
        var td = el("td", "", typeof cell === "string" ? cell : "");
        if (cell && typeof cell !== "string") td.appendChild(cell);
        tr.appendChild(td);
      });
      body.appendChild(tr);
    });
    node.appendChild(body);
    return node;
  }

  function showCompare(out, ids) {
    op("analytics", { compare: ids, format: "json" }).then(function (data) {
      var c = data.compare;
      var none = uiT("runs_not_recorded", "not recorded");
      out.replaceChildren(rowsTable(["", when(c.a.started_at), when(c.b.started_at)], c.figures.map(function (row) {
        return [uiT("runs_fig_" + row.name, row.label), row.a == null ? none : row.a_text, row.b == null ? none : row.b_text];
      })));
      c.notes.forEach(function (note) { out.appendChild(el("p", "hint", uiT("runs_note_" + note.code, note.text))); });
    }).catch(function (err) { out.replaceChildren(el("p", "search-error", String(err.message || err))); });
  }

  function askUndo(out, run) {
    op("undo", { run: run }).then(function (data) {
      out.replaceChildren(el("p", "", uiT("runs_undo_check", "Texts to bring back: {n}. Left alone because somebody changed or approved them later, or they are gone: {k}.")
        .replace("{n}", String(data.ready.length)).replace("{k}", String(data.kept.length))));
      if (!data.ready.length) return;
      out.appendChild(rowsTable([uiT("runs_text", "Text"), uiT("runs_now", "Now"), uiT("runs_before", "Before the run")],
        data.ready.slice(0, 20).map(function (row) {
          return [row.locale + " " + (row.namespace ? row.namespace + "." : "") + row.key, String(row.from), row.to == null ? "—" : String(row.to)];
        })));
      if (data.ready.length > 20) out.appendChild(el("p", "hint", "… +" + (data.ready.length - 20)));
      var actions = el("div", "settings-actions");
      actions.appendChild(button(uiT("btn_cancel", "Cancel"), function () { out.replaceChildren(); }));
      var go = button(uiT("runs_undo_go", "Bring these texts back"), function () {
        go.disabled = true;
        op("undo", { run: run, confirm: true }).then(function (done) {
          return load().then(function (fresh) {
            if (fresh) fresh.appendChild(el("p", "", uiT("runs_undo_done", "Texts brought back: {n}.").replace("{n}", String(done.restored.length))));
          });
        }).catch(function (err) { out.replaceChildren(el("p", "search-error", String(err.message || err))); });
      });
      go.classList.add("btn-primary");
      actions.appendChild(go);
      out.appendChild(actions);
      go.focus();
    }).catch(function (err) { out.replaceChildren(el("p", "search-error", String(err.message || err))); });
  }

  function paint(card, runs, undoable) {
    var out = el("div", "");
    out.setAttribute("role", "status");
    var picked = [];
    var compare = button(uiT("runs_compare", "Compare"), function () { showCompare(out, picked.slice()); });
    compare.disabled = true;
    card.appendChild(el("h2", "", uiT("runs_title", "Translation runs")));
    card.appendChild(el("p", "hint", uiT("runs_hint", "Tick two runs to compare them.")));
    var heads = ["", uiT("history_when", "When"), uiT("history_filter", "Action"), uiT("history_locales", "Languages"),
      uiT("runs_texts", "Texts"), uiT("runs_score", "Score"), uiT("runs_cost", "Cost"), ""];
    card.appendChild(rowsTable(heads, runs.map(function (run) {
      var tick = el("input", "");
      tick.type = "checkbox";
      tick.disabled = !run.recorded;
      tick.setAttribute("aria-label", uiT("runs_compare", "Compare") + " " + when(run.started_at));
      tick.addEventListener("change", function () {
        picked = picked.filter(function (id) { return id !== run.run_id; });
        if (tick.checked) picked.push(run.run_id);
        compare.disabled = picked.length !== 2;
      });
      return [tick, when(run.started_at), run.command || "", (run.locales || []).join(", "), String(run.texts),
        figure(run.outcome, "score"), figure(run.outcome, "cost"),
        undoable[run.run_id] ? button(uiT("runs_undo", "Undo"), function () { askUndo(out, run.run_id); }) : ""];
    })));
    card.appendChild(compare);
    card.appendChild(out);
    return out;
  }

  var token = 0;

  /** Resolves to the box for messages, or nothing when there is no run (or the project changed meanwhile). */
  function load() {
    var mine = ++token;
    var card = document.getElementById("history-runs");
    if (card) card.remove();
    return Promise.all([op("analytics", { last: 200, runs_only: true, format: "json" }),
      op("undo", {}).catch(function () { return { runs: [] }; })]).then(function (both) {
      if (mine !== token) return null;
      var undoable = {}, seen = {};
      var runs = both[0].runs.runs.map(function (run) {
        seen[run.run_id] = 1;
        var m = run.metrics || {};
        return Object.assign({ recorded: true, texts: m.written != null ? m.written : (m.corrected != null ? m.corrected : (m.updated || 0)) }, run);
      });
      both[1].runs.forEach(function (run) {
        undoable[run.run] = 1;
        // A killed run and an undo have no record of their own, but can be undone.
        if (!seen[run.run]) runs.push({ run_id: run.run, started_at: run.started, command: run.command, locales: run.locales, texts: run.texts });
      });
      if (!runs.length) return null;
      runs.sort(function (a, b) { return Date.parse(b.started_at) - Date.parse(a.started_at); });
      runs = runs.filter(function (run, i) { return i < 10 || undoable[run.run_id]; });
      card = el("div", "settings-card");
      card.id = "history-runs";
      root.insertBefore(card, root.firstChild);
      return paint(card, runs, undoable);
    }).catch(function () { return null; });  // a role without analytics sees the plain history
  }

  if (LLMApi.onProjectReady) LLMApi.onProjectReady(load);
  else {
    select.addEventListener("change", load);
    load();
  }
})();
