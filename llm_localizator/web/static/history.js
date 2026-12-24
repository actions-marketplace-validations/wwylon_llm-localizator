(function () {
  var page = document.getElementById("page");
  var root = document.getElementById("page-body");
  var select = document.getElementById("project-select");
  if (!page || page.dataset.page !== "history" || !root || !select) return;

  var command = "";
  var list = window.uiEl("div", "");  // history-runs.js adds its own card next to this one
  while (root.firstChild) list.appendChild(root.firstChild);
  root.appendChild(list);

  function uiT(key, fallback) {
    return (window.uiT || function (k, f) { return f != null ? f : k; })(key, fallback);
  }

  function el(tag, className, text) { return window.uiEl(tag, className, text); }

  function filter(commands) {
    var pick = el("select", "pg-select");
    pick.setAttribute("aria-label", uiT("history_filter", "Action"));
    [""].concat(commands).forEach(function (name) {
      var option = el("option", "", name || uiT("history_all", "All actions"));
      option.value = name;
      pick.appendChild(option);
    });
    pick.value = command;
    pick.addEventListener("change", function () {
      command = pick.value;
      load();
    });
    return pick;
  }

  function table(rows) {
    var node = el("table", "hc-table history-table");
    var head = el("tr", "");
    [["history_when", "When"], ["history_filter", "Action"], ["history_source", "From"],
      ["history_locales", "Languages"], ["history_result", "Result"]].forEach(function (col) {
      head.appendChild(el("th", "", uiT(col[0], col[1])));
    });
    var body = el("tbody", "");
    body.appendChild(head);
    rows.forEach(function (row) {
      var tr = el("tr", row.exit === 0 || row.exit === 2 ? "" : "is-bad");
      var when = Date.parse(row.ts);
      tr.appendChild(el("td", "", when ? new Date(when).toLocaleString() : row.ts));
      tr.appendChild(el("td", "", row.command));
      tr.appendChild(el("td", "", row.source + (row.user ? " · " + row.user : "")));
      tr.appendChild(el("td", "", (row.locales || []).join(", ")));
      tr.appendChild(el("td", "", row.summary || (row.exit ? "exit " + row.exit : "")));
      body.appendChild(tr);
    });
    node.appendChild(body);
    return node;
  }

  function load() {
    var params = { project: select.value || "" };
    if (command) params.command = command;
    return LLMApi.apiGet("/api/actions", params).then(function (data) {
      if (!data || data.ok === false || !data.actions) {
        list.replaceChildren(el("p", "empty-state", (data && data.error) || uiT("history_failed", "Could not load history.")));
        return;
      }
      var card = el("div", "settings-card");
      card.appendChild(filter(data.commands || []));
      card.appendChild(data.actions.length ? table(data.actions)
        : el("p", "empty-state", uiT("history_none", "Nothing recorded yet.")));
      list.replaceChildren(card);
    });
  }

  select.addEventListener("change", function () { command = ""; load(); });
  if (LLMApi.onProjectReady) LLMApi.onProjectReady(load);
  else load();
})();
