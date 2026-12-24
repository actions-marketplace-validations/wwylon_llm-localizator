/* Shared fetch / DOM helpers for the review UI (Waves 3 / B1). */
(function (global) {
  "use strict";

  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (key) {
        if (key === "className") node.className = attrs[key];
        else if (key === "text") node.textContent = attrs[key];
        else if (key.slice(0, 2) === "on" && typeof attrs[key] === "function") {
          node.addEventListener(key.slice(2).toLowerCase(), attrs[key]);
        } else if (attrs[key] != null) node.setAttribute(key, attrs[key]);
      });
    }
    (children || []).forEach(function (child) {
      if (child == null) return;
      node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
    });
    return node;
  }

  function project() {
    var sel = document.getElementById("project-select");
    return (sel && sel.value) || (global.__LLM_PROJECT || "");
  }

  function authHeaders(extra) {
    var headers = { "Content-Type": "application/json" };
    if (global.__LLM_TOKEN) headers["X-LLM-Token"] = global.__LLM_TOKEN;
    if (extra) {
      Object.keys(extra).forEach(function (k) { headers[k] = extra[k]; });
    }
    return headers;
  }

  function params(obj) {
    return Object.keys(obj || {})
      .filter(function (k) { return obj[k] != null && obj[k] !== ""; })
      .map(function (k) { return encodeURIComponent(k) + "=" + encodeURIComponent(obj[k]); })
      .join("&");
  }

  function localizeError(data) {
    if (!data || typeof data !== "object" || !data.error_key || !global.uiT) return data;
    var t = global.uiT(data.error_key);
    if (!t || t === data.error_key) return data;
    var args = data.error_args;
    if (args && typeof args === "object") {
      Object.keys(args).forEach(function (k) {
        t = t.split("{" + k + "}").join(String(args[k]));
      });
    }
    data.error = t;
    return data;
  }

  function readJson(r) {
    return r.json().catch(function () { return {}; }).then(function (data) {
      if (data && typeof data === "object") localizeError(data);
      if (!r.ok && data && typeof data === "object") {
        if (!data.error) data.error = "HTTP " + r.status;
        data.status = r.status;
        if (r.status === 401 || r.status === 403) {
          data.authError = true;
          try {
            if (global.LLMChrome && typeof global.LLMChrome.toast === "function") {
              var authKey = r.status === 401 ? "api_sign_in_required" : "api_not_allowed";
              var authMsg = global.uiT ? global.uiT(authKey) : authKey;
              global.LLMChrome.toast(authMsg, "warn");
            }
          } catch (err) { /* ignore */ }
        }
      }
      return data;
    });
  }

  function withSignal(init, signal) {
    init = init || {};
    if (signal) init.signal = signal;
    return init;
  }

  function apiGet(path, query, opts) {
    opts = opts || {};
    var qs = params(query);
    return fetch(
      path + (qs ? "?" + qs : ""),
      withSignal({ headers: authHeaders(opts.headers) }, opts.signal)
    ).then(readJson);
  }

  function apiPost(path, body, opts) {
    opts = opts || {};
    return fetch(path, withSignal({
      method: "POST",
      headers: authHeaders(opts.headers),
      body: JSON.stringify(body || {}),
    }, opts.signal)).then(readJson);
  }

  /** Post many items to a route that takes ``items`` (at most 200 a request), one request after the other.
      Resolves to one result per item, in order; a request that failed gives its error to each of its items. */
  function apiPostItems(path, body, items) {
    var results = [];
    function next(start) {
      if (start >= items.length) return results;
      var part = items.slice(start, start + 200);
      return apiPost(path, Object.assign({}, body, { items: part })).catch(function (err) {
        return { error: String((err && err.message) || err) };
      }).then(function (data) {
        var got = (data && data.results) || [];
        part.forEach(function (_item, i) {
          var result = got[i] || { ok: false, error: (data && data.error) || "failed" };
          localizeError(result);
          results.push(result);
        });
        return next(start + 200);
      });
    }
    return Promise.resolve(next(0));
  }

  function apiBlob(path, query, opts) {
    opts = opts || {};
    var qs = params(query);
    return fetch(
      path + (qs ? "?" + qs : ""),
      withSignal({ headers: authHeaders(opts.headers) }, opts.signal)
    ).then(function (r) {
      if (!r.ok) {
        return r.json().catch(function () { return {}; }).then(function (data) {
          var err = new Error((data && data.error) || ("HTTP " + r.status));
          err.status = r.status;
          throw err;
        });
      }
      return r.blob();
    });
  }

  /**
   * POST with streaming response body (SSE / NDJSON). ``onChunk(text)`` gets
   * each decoded chunk; resolves with the Response when the stream ends.
   */
  function apiStream(path, body, onChunk, opts) {
    opts = opts || {};
    return fetch(path, withSignal({
      method: "POST",
      headers: authHeaders(opts.headers),
      body: JSON.stringify(body || {}),
    }, opts.signal)).then(function (r) {
      if (!r.ok || !r.body || !r.body.getReader) {
        return readJson(r).then(function (data) {
          if (data && data.error) throw new Error(data.error);
          return data;
        });
      }
      var reader = r.body.getReader();
      var decoder = new TextDecoder();
      function pump() {
        return reader.read().then(function (result) {
          if (result.done) {
            var tail = decoder.decode();  // flush a split multi-byte char
            if (tail && onChunk) onChunk(tail);
            return r;
          }
          if (onChunk) onChunk(decoder.decode(result.value, { stream: true }));
          return pump();
        });
      }
      return pump();
    });
  }

  function onProjectReady(fn) {
    var last = null;
    function run() {
      var name = project();
      if (!name || name === last) return;
      last = name;
      fn(name);
    }
    var sel = document.getElementById("project-select");
    if (sel) sel.addEventListener("change", run);
    run();
  }

  /**
   * Per-page load generation: bump on project change / remount so stale
   * responses from a prior project are ignored.
   */
  function requestScope() {
    var gen = 0;
    var controller = null;
    return {
      next: function () {
        gen += 1;
        if (controller) {
          try { controller.abort(); } catch (err) { /* ignore */ }
        }
        controller = typeof AbortController !== "undefined" ? new AbortController() : null;
        return { gen: gen, signal: controller && controller.signal };
      },
      isCurrent: function (token) {
        return token && token.gen === gen;
      },
      signal: function () {
        return controller && controller.signal;
      },
    };
  }

  /**
   * One guard per page (code health E6). ``load(name, promise)`` passes the answer on only when it is still wanted:
   * no newer load was started and the page was not left. ``project()`` is the project whose data is on the screen,
   * so a save goes there and not to the one just picked in the menu.
   */
  function onPage() {
    var nav = global.__LLM_NAV_GEN || 0;
    var latest = 0;
    var shown = "";
    return {
      load: function (name, promise) {
        var mine = (latest += 1);
        function wanted() { return mine === latest && (global.__LLM_NAV_GEN || 0) === nav; }
        return new Promise(function (resolve, reject) {
          promise.then(function (data) {
            if (!wanted()) return;
            shown = name;
            resolve(data);
          }, function (err) { if (wanted()) reject(err); });
        });
      },
      project: function () { return shown || project(); },
    };
  }

  /**
   * Text a person typed and did not save yet. It is kept for this browser tab, so changing a tab, a page of the list
   * or the screen does not lose it. ``base`` is the saved text they started from: a save is refused when it changed.
   */
  var DRAFTS = "llm_drafts";
  function readDrafts() {
    try { return JSON.parse(sessionStorage.getItem(DRAFTS) || "{}") || {}; } catch (err) { return {}; }
  }
  function writeDrafts(all) {
    try { sessionStorage.setItem(DRAFTS, JSON.stringify(all)); } catch (err) { /* storage full or off */ }
  }
  var drafts = {
    id: function () { return JSON.stringify(Array.prototype.slice.call(arguments)); },
    get: function (id) { return readDrafts()[id] || null; },
    keep: function (id, value, base) {
      var all = readDrafts();
      var before = all[id];
      all[id] = { value: value, base: before ? before.base : base };
      writeDrafts(all);
    },
    rebase: function (id, base) {
      var all = readDrafts();
      if (all[id]) { all[id].base = base; writeDrafts(all); }
    },
    drop: function (id) {
      var all = readDrafts();
      if (id in all) { delete all[id]; writeDrafts(all); }
    },
  };

  global.LLMApi = {
    onPage: onPage,
    drafts: drafts,
    el: el,
    project: project,
    authHeaders: authHeaders,
    params: params,
    apiGet: apiGet,
    apiPost: apiPost,
    apiPostItems: apiPostItems,
    apiBlob: apiBlob,
    apiStream: apiStream,
    onProjectReady: onProjectReady,
    requestScope: requestScope,
  };
})(window);
