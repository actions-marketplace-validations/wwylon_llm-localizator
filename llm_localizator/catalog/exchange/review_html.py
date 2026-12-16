"""``export --format review-html``: one self-contained page a reviewer edits offline (GEN-11 P26, ADR-177).

The page holds the rows as JSON, shows source, note and current translation, and lets the
reviewer edit the translations. "Download review file" saves a normal handoff JSON with only
the changed rows, which ``llm-localizator import`` (or the web Import) merges with the usual
validation. No server, no network, no script from outside the file.
"""

from __future__ import annotations

import json

from ...projects import ProjectConfig
from .review_ticket import DEFAULT_DAYS, issue_ticket, secret_dir

__all__ = ["review_html_text"]

_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:">
<title>Translation review</title>
<style>
body{font:15px/1.45 system-ui,sans-serif;margin:0;color:#1c1d21;background:#f6f6f7}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #ddd;padding:12px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
h1{font-size:17px;margin:0}
main{padding:16px 20px;max-width:1100px}
.row{background:#fff;border:1px solid #e2e2e5;border-radius:6px;padding:12px 14px;margin:0 0 10px}
.key{font:12px ui-monospace,monospace;color:#666}
.src{margin:4px 0 8px;white-space:pre-wrap}
.note{font-size:13px;color:#555;margin:0 0 8px}
label{display:block;font-size:12px;color:#666;margin-top:6px}
textarea{width:100%;box-sizing:border-box;font:inherit;min-height:2.4em;padding:6px;border:1px solid #ccc;border-radius:4px}
textarea.changed{border-color:#3a7d44;background:#f3faf4}
button{font:inherit;padding:6px 14px;border-radius:4px;border:1px solid #3a7d44;background:#3a7d44;color:#fff;cursor:pointer}
input[type=search]{font:inherit;padding:5px 8px;min-width:220px}
#count{color:#555}
label.inline{display:inline;font-size:13px;color:#333;margin:0 0 0 8px}
.approve{display:block;font-size:13px;color:#333;margin-top:4px}
</style></head><body>
<header><h1>Translation review</h1><input type="search" id="filter" placeholder="Filter keys or text">
<span id="ticket"><input type="text" id="reviewer" placeholder="Your name" maxlength="60">
<label class="inline"><input type="checkbox" id="native"> I am a native speaker</label></span>
<span id="count"></span><button id="save" type="button">Download review file</button></header>
<p id="expires" class="note" style="padding:0 20px"></p>
<main id="rows"></main>
<script type="application/json" id="data">__DATA__</script>
<script>
(function () {
  var data = JSON.parse(document.getElementById("data").textContent);
  var edits = {};
  var approved = {};
  var current = {};
  var main = document.getElementById("rows");
  if (!data.ticket) document.getElementById("ticket").hidden = true;
  else document.getElementById("expires").textContent =
    "Tick Approve for each translation you checked and find correct. This review file is valid until " +
    data.ticket.expires.slice(0, 10) + ".";
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function id(row) { return row.namespace + "\\u0000" + row.key; }
  function paintCount() {
    var n = 0, a = 0;
    Object.keys(edits).forEach(function (k) { n += Object.keys(edits[k]).length; });
    Object.keys(approved).forEach(function (k) { a += Object.keys(approved[k]).length; });
    document.getElementById("count").textContent = n + " change(s)" + (data.ticket ? ", " + a + " approved" : "");
  }
  data.rows.forEach(function (row) {
    var box = el("section", "row");
    box.dataset.search = (row.namespace + " " + row.key + " " + row.source + " " +
      data.locales.map(function (l) { return row.targets[l] || ""; }).join(" ")).toLowerCase();
    box.appendChild(el("div", "key", (row.namespace ? row.namespace + "." : "") + row.key));
    box.appendChild(el("div", "src", row.source));
    if (row.note) box.appendChild(el("p", "note", row.note));
    data.locales.forEach(function (loc) {
      var start = row.targets[loc] || "";
      box.appendChild(el("label", null, loc));
      var area = el("textarea");
      area.value = start;
      area.setAttribute("aria-label", row.key + " " + loc);
      var k = id(row);
      current[k] = current[k] || {};
      current[k][loc] = start;
      area.addEventListener("input", function () {
        edits[k] = edits[k] || {};
        current[k][loc] = area.value;
        if (area.value === start) delete edits[k][loc]; else edits[k][loc] = area.value;
        area.classList.toggle("changed", area.value !== start);
        paintCount();
      });
      box.appendChild(area);
      if (data.ticket) {
        var lab = el("label", "approve");
        var tick = el("input");
        tick.type = "checkbox";
        tick.setAttribute("aria-label", "Approve " + row.key + " " + loc);
        tick.addEventListener("change", function () {
          approved[k] = approved[k] || {};
          if (tick.checked) approved[k][loc] = true; else delete approved[k][loc];
          paintCount();
        });
        lab.appendChild(tick);
        lab.appendChild(document.createTextNode(" Approve: this " + loc + " text is correct"));
        box.appendChild(lab);
      }
    });
    main.appendChild(box);
  });
  document.getElementById("filter").addEventListener("input", function (e) {
    var q = e.target.value.toLowerCase();
    Array.prototype.forEach.call(main.children, function (box) {
      box.hidden = q && box.dataset.search.indexOf(q) < 0;
    });
  });
  document.getElementById("save").addEventListener("click", function () {
    var name = document.getElementById("reviewer").value.trim();
    function picked(row) { return approved[id(row)] ? Object.keys(approved[id(row)]) : []; }
    if (data.ticket && !name && data.rows.some(function (row) { return picked(row).length; })) {
      alert("Enter your name first: approvals are recorded with the reviewer's name.");
      return;
    }
    var rows = data.rows.filter(function (row) {
      return (edits[id(row)] && Object.keys(edits[id(row)]).length) || picked(row).length;
    }).map(function (row) {
      var targets = {};
      Object.keys(edits[id(row)] || {}).forEach(function (l) { targets[l] = edits[id(row)][l]; });
      picked(row).forEach(function (l) { targets[l] = current[id(row)][l]; });
      var out = { namespace: row.namespace, key: row.key, source: row.source, targets: targets };
      if (picked(row).length) out.approved = picked(row);
      return out;
    });
    var out = { format: "llm-localizator-handoff", version: 1, source_locale: data.source_locale,
      locales: data.locales, rows: rows };
    if (data.ticket) out.review = { ticket: data.ticket, reviewer: name,
      native_speaker: document.getElementById("native").checked };
    var blob = new Blob([JSON.stringify(out, null, 2) + "\\n"], { type: "application/json" });
    var a = el("a");
    a.href = URL.createObjectURL(blob);
    a.download = "review-" + data.locales.join("-") + ".json";
    document.body.appendChild(a);
    a.click();
    a.remove();
  });
  paintCount();
})();
</script></body></html>
"""


def review_html_text(cfg: ProjectConfig, locales: list[str], rows: list[dict], *,
                     ticket_days: int | None = DEFAULT_DAYS) -> str:
    """The page; with ``ticket_days`` it carries a signed ticket so approvals count on import (ADR-193)."""
    ticket = None
    if ticket_days:
        keys = [f"{row['namespace']}.{row['key']}" if row["namespace"] else row["key"] for row in rows]
        ticket = issue_ticket(secret_dir(cfg), list(locales), keys, days=ticket_days)
    payload = {
        "ticket": ticket,
        "source_locale": cfg.source_locale,
        "locales": list(locales),
        "rows": [
            {
                "namespace": row["namespace"],
                "key": row["key"],
                "source": row["source"],
                "note": row.get("note") or "",
                "targets": {loc: row["targets"].get(loc, "") for loc in locales},
            }
            for row in rows
        ],
    }
    # "<" as \\u003c: no "</script>" or "<!--" can end the data block early
    blob = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    blob = blob.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return _PAGE.replace("__DATA__", blob)
