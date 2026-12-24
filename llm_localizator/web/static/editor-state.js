/* Editor modules share one namespace. Loaded first, so each page visit starts with fresh state. */
(function (root) {
  var ED = (root.LLMEditorParts = {});
  ED.state = {
    project: "",
    lite: null,
    namespace: "__all__",
    nsPrefix: "",
    collection: "messages",
    locale: "",
    compare: [],
    only: "needs_review",
    mode: "exact",
    query: "",
    fields: { key: true, source: true, translation: true, notes: false },
    offset: 0,
    limit: 250,
    selected: {},
    seenText: {},
    editedSession: {},
    matchingTotal: 0,
    row: null,
    tab: "translation",
    deepKey: "",
    me: null,
    searchSuppressFocus: false,
  };
})(window);
