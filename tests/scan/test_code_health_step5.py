"""Scanner findings of the second code health review (step 5: C1-C8, O10). Each case is ordinary code."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from llm_localizator.core.languages import language_for_suffix
from llm_localizator.scan import build_scanner
from llm_localizator.scan.base import ScanResult
from llm_localizator.scan.lexers import iter_literals


def _scan(tmp_path: Path, name: str, text: str, adapter: str = "source"):
    path = tmp_path / "src" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return build_scanner(adapter, tmp_path, ["src"]).scan()


def _texts(result: ScanResult) -> set[str]:
    return {" ".join(h.text.split()) for h in result.hardcoded}


def _literals(suffix: str, text: str) -> list[tuple[int, str]]:
    return list(iter_literals(text, language_for_suffix(suffix)))


def _values(suffix: str, text: str) -> list[str]:
    return [value for _line, value in _literals(suffix, text)]


# --- C1: JSX closing tags are not patterns -----------------------------------


def test_c1_text_after_a_jsx_expression_is_seen(tmp_path) -> None:
    result = _scan(tmp_path, "App.jsx", """export function App({ name, open }) {
  return (
    <div>
      <b>{name}</b> <Tip text={open ? "Close the panel" : "Open the panel"} />
      <Icon name={name} /> <Tip text={open ? "Hide the details" : "Show the details"} />
    </div>
  );
}
""")
    assert {"Close the panel", "Open the panel", "Hide the details", "Show the details"} <= _texts(result)


def test_c1_real_patterns_are_still_skipped() -> None:
    from llm_localizator.scan.js_tokenizer import iter_js_literals

    code = """const a = s.replace(/>/g, "&gt;"); if (x) { y(); }
/["']/.test(s); const b = [/<\\/b>"/, "after"]; const c = n < 3 ? /'/ : "last";
"""
    assert [lit.text for lit in iter_js_literals(code)] == ["&gt;", "after", "last"]


def test_c1_a_backtick_or_an_address_in_jsx_text_does_not_hide_the_file() -> None:
    from llm_localizator.scan.js_tokenizer import iter_js_literals

    code = """const A = () => <p>Press ` to open, see http://a.example/x {label("one")}</p>;
const b = label("two");
"""
    assert [lit.text for lit in iter_js_literals(code)] == ["one", "two"]


def test_c1_a_function_whose_name_starts_with_new_keeps_its_name() -> None:
    from llm_localizator.scan.js_tokenizer import iter_js_literals

    assert [lit.callee for lit in iter_js_literals('newsletter("a"); new Dialog("b"); new  ui.Box("c")')] == [
        "newsletter", "Dialog", "ui.Box"]


# --- C2: attributes and scripts in HTML --------------------------------------


@pytest.mark.parametrize(("name", "adapter"), [("a.html", "source"), ("a.tsx", "source")])
def test_c2_an_attribute_text_may_hold_an_apostrophe(tmp_path, name, adapter) -> None:
    html = """<form>\n  <input placeholder="What's your name?">\n  <input title='Say "hello" to them'>\n</form>\n"""
    if name.endswith("tsx"):
        html = "export const F = () => (\n" + html.replace('name?">', 'name?" />').replace("them'>", "them' />") + ");\n"
    texts = _texts(_scan(tmp_path, name, html, adapter))
    assert {"What's your name?", 'Say "hello" to them'} <= texts
    assert "What" not in texts


def test_c2_script_and_style_code_is_not_page_text(tmp_path) -> None:
    result = _scan(tmp_path, "a.html", """<body>
<p>Welcome to the shop</p>
<script>
  if (items > max count && total < limit) { run(); }
  if (a > this is code < b) {}
  show("Your cart is empty");
</script>
<style>
  main > section and more < x {}
</style>
<p>See you soon again</p>
</body>
""")
    texts = _texts(result)
    assert {"Welcome to the shop", "See you soon again", "Your cart is empty"} <= texts
    assert not [t for t in texts if "code" in t or "count" in t or "section" in t]


def test_c2_text_in_the_strings_of_a_script_is_still_seen(tmp_path) -> None:
    result = _scan(tmp_path, "a.html", """<script>
  box.innerHTML = ok ? '' : '<div class="empty">// No matching notes</div>';
</script>
""")
    assert "// No matching notes" in _texts(result)


def test_c2_joined_markup_and_bound_attributes_are_code(tmp_path) -> None:
    js = """box.innerHTML = '<a title="' + user.name + '" aria-label="Open the page of ' + user.name + '">x</a>';\n"""
    assert not [t for t in _texts(_scan(tmp_path, "a.js", js)) if "user.name" in t]
    vue = """<template>
  <button :title="open ? t('list.hide') : t('list.show')">x</button>
  <button :title="open ? 'Hide the list' : 'Show the list'">x</button>
</template>
"""
    texts = _texts(_scan(tmp_path, "b.vue", vue))
    assert {"Hide the list", "Show the list"} <= texts
    assert not [t for t in texts if "t(" in t or "?" in t]


def test_c1_a_quoted_word_does_not_replace_its_sentence(tmp_path) -> None:
    result = _scan(tmp_path, "a.tsx", """export const A = () => (
  <p>
    The page says "Not connected" when the server is away.
  </p>
);
""")
    assert _texts(result) == {'The page says "Not connected" when the server is away.'}


# --- C3: strings and comments of each language -------------------------------


@pytest.mark.parametrize(("suffix", "code", "expected"), [
    (".cpp", """char q = '"'; say("Hello there"); char e = '\\''; say("Bye"); long n = 1'000'000; say("Big");""",
     ["Hello there", "Bye", "Big"]),
    (".cpp", 'auto s = R"(raw "text" here)"; say("next");', ['raw "text" here', "next"]),
    (".cs", 'var a = \"\"\"\n  He said "hi" to us\n  \"\"\"; Say("next");', ['He said "hi" to us', "next"]),
    (".cs", 'var a = $\"\"\"Hello {name}, "friend" of us\"\"\"; Say("next");', ['Hello {name}, "friend" of us', "next"]),
    (".cs", 'var a = \"\"\"\"Three \"\"\" inside\"\"\"\"; Say("next");', ['Three \"\"\" inside', "next"]),
    (".cs", 'var a = $"Name: {row["name"]} saved"; Say("next");', ["Name: {…} saved", "next"]),
    (".cs", 'var a = $"{{literal}} {count} files"; Say("next");', ["{{literal}} {count} files", "next"]),
    (".php", """<?php echo 'First line\nsecond line'; echo "Third\nfourth"; say('next');""",
     ["First line\nsecond line", "Third\nfourth", "next"]),
    (".php", "<p>Don't stop</p>\n<?php say('Hello there'); ?>\n<p>It's fine</p>\n<?php say('next'); ?>",
     ["Hello there", "next"]),
    (".php", r"<?php use_it('App\Models\User'); say('It\'s here');", [r"App\Models\User", "It's here"]),
    (".dart", "var a = '''It's\na \"long\" text'''; say('next');", ["It's a \"long\" text", "next"]),
    (".dart", r"var a = r'C:\new'; say('next');", [r"C:\new", "next"]),
    (".rs", 'let a = "First line\n  second line"; say("next");', ["First line\n  second line", "next"]),
    (".rs", 'let a = r#"He said "hi" to us"#; say("next");', ['He said "hi" to us', "next"]),
    (".rs", """fn f<'a>(x: &'a str) { say("Hello"); let c = '"'; say("next"); }""", ["Hello", "next"]),
    (".rs", '/* outer /* "inner" */ "still a comment" */ say("next");', ["next"]),
    (".swift", 'let a = #"He said "hi" to us"#; say("next")', ['He said "hi" to us', "next"]),
    (".swift", 'let a = """\n  It is "quoted" here\n  """; say("next")', ['It is "quoted" here', "next"]),
    (".lua", '--[[ don\'t say("this")\n say("or this") ]] say("next")', ["next"]),
    (".lua", '--[==[ say("this") ]] say("or this") ]==] say("next") -- "end"', ["next"]),
    (".lua", 'local a = [[A long\ntext]] say("next")', ["A long text", "next"]),
    (".rb", '=begin\nsay "this"\nit\'s old\n=end\nsay "next"\n', ["next"]),
    (".go", 'r := \'"\'; say("Hello"); s := `raw\ntext`; say("next")', ["Hello", "raw\ntext", "next"]),
    (".java", 'char q = \'"\'; String s = "Caf\\u00e9 \\ud83d\\ude00"; say("next");', ["Café \U0001f600", "next"]),
    (".kt", 'val a = "Hello $name, welcome"; say("next")', ["Hello $name, welcome", "next"]),
    (".kt", 'val a = "Total: ${if (n > 1) "many" else "one"} files"; say("next")', ["Total: {…} files", "next"]),
])
def test_c3_the_reader_follows_the_string_rules_of_the_language(suffix, code, expected) -> None:
    assert _values(suffix, code) == expected


def test_c3_line_numbers_stay_right_after_long_strings() -> None:
    assert _literals(".rs", 'let a = "one\ntwo";\n/* x\n */\nsay("next");') == [(1, "one\ntwo"), (5, "next")]


def test_c3_terminal_colours_are_not_part_of_the_text(tmp_path) -> None:
    result = _scan(tmp_path, "main.rs", 'fn main() { println!("\\x1b[31mThe file could not be read\\x1b[0m"); }')
    assert _texts(result) == {"The file could not be read"}


def test_c3_go_output_with_line_breaks_keeps_its_confidence(tmp_path) -> None:
    (tmp_path / "go.mod").write_text("module x\nrequire github.com/spf13/cobra v1.8.0\n", encoding="utf-8")
    result = _scan(tmp_path, "main.go", 'package main\nfunc main() { fmt.Printf("\\n## Project details\\n") }\n')
    assert [h.confidence for h in result.hardcoded] == ["high"]


def test_c3_a_ruby_heredoc_keeps_what_stands_before_it(tmp_path) -> None:
    result = _scan(tmp_path, "agent.rb", """class Agent
  description <<~MD
    The agent publishes posts from the events it receives.

    It needs a key.
  MD
end
""")
    assert [(h.line, h.confidence) for h in result.hardcoded] == [(2, "high")]


def test_c5_font_names_are_not_labels(tmp_path) -> None:
    result = _scan(tmp_path, "a.js", 'const fonts = ["Roboto Mono", "Roboto", "Arial", "sans-serif"];')
    assert not _texts(result)


def test_c3_a_stray_quote_does_not_hide_the_file() -> None:
    assert _values(".go", 'x := "broken\nsay("next")') == ["next"]


# --- C4: Razor directives ----------------------------------------------------


def test_c4_using_directives_do_not_hide_the_page(tmp_path) -> None:
    result = _scan(tmp_path, "Index.cshtml", """@using Shop.Models
@model Cart
<h1>Your shopping cart</h1>
<p>Write to help@example.com for help</p>
@using (Html.BeginForm()) {
  <p>Fill in the form below</p>
}
@if (Model.Empty) {
  <p>There is nothing here yet</p>
}
""")
    texts = _texts(result)
    assert {"Your shopping cart", "Fill in the form below", "There is nothing here yet",
            "Write to help@example.com for help"} <= texts


def test_c4_blade_keeps_an_email_address(tmp_path) -> None:
    result = _scan(tmp_path, "a.blade.php", "<p>Write to help@example.com for help</p>\n@if ($x)\n<p>Shown now</p>\n@endif\n")
    assert {"Write to help@example.com for help", "Shown now"} <= _texts(result)


# --- C5: one label inside another --------------------------------------------


def test_c5_a_label_that_contains_another_is_reported_too(tmp_path) -> None:
    result = _scan(tmp_path, "a.js", """const columns = [{ label: "Name" }, { label: "Display Name" }, { label: "Email" }];\n""")
    assert {"Name", "Display Name", "Email"} <= _texts(result)


# --- C6: keys in calls over several lines ------------------------------------


@pytest.mark.parametrize(("name", "code", "key"), [
    ("a.tsx", "const { t } = useTranslation(\n  'shop'\n);\nconst a = t(\n  'cart.title',\n  { n: 1 },\n);\n", "shop.cart.title"),
    ("a.py", "msg = gettext(\n    'Save the file'\n)\n", "Save the file"),
    ("a.php", "<?php echo __(\n    'auth.failed'\n);\n", "auth.failed"),
    ("a.php", "<?php echo __(\n    'Save now',\n    'my-plugin'\n);\n", "my-plugin.Save now"),
    ("a.html", "<p>{% trans\n  'Read more' %}</p>\n", "Read more"),
])
def test_c6_library_keys_over_several_lines_are_used(tmp_path, name, code, key) -> None:
    result = _scan(tmp_path, name, code)
    assert key in {f"{u.namespace}.{u.key}" if u.namespace else u.key for u in result.usages}


def test_c6_next_intl_keys_over_several_lines_are_used(tmp_path) -> None:
    result = _scan(tmp_path, "a.tsx", """export function Cart() {
  const t = useTranslations(
    "cart"
  );
  return <p>{t(
    "title",
    { n: 1 }
  )}</p>;
}
""", "next-intl")
    assert ("cart", "title", 5, "Cart") in {(u.namespace, u.key, u.line, u.component) for u in result.usages}


def test_c6_plain_js_keys_over_several_lines_are_used(tmp_path) -> None:
    result = _scan(tmp_path, "a.js", "show(i18n.t(\n  'cart.title',\n  { n: 1 }\n));\n", "raw-js")
    assert ("cart", "title") in {(u.namespace, u.key) for u in result.usages}


# --- C8: Python --------------------------------------------------------------


def test_c8_python_log_texts_are_not_reported(tmp_path) -> None:
    texts = _texts(_scan(tmp_path, "a.py", '''import logging
logger = logging.getLogger(__name__)
def run(name):
    logger.info("Could not read the "
                "settings file today")
    logger.warning(f"The user {name} was not found here")
    logging.error(
        "The connection was closed too early"
    )
    return {"message": "Your settings were saved"}
'''))
    assert "Your settings were saved" in texts
    assert not [t for t in texts if "read" in t or "user" in t or "connection" in t or "settings file" in t]


def test_c8_python_escapes_and_joined_strings_are_read_as_python_does() -> None:
    code = '''"""Docstring."""
a = "Caf\\u00e9 \\x41 \\N{BULLET}"
b = ("Your changes "
     "were saved")
c = r"C:\\new"
d = f"Hello {name}, {count:.2f} left"
def f():
    """Not shown."""
'''
    assert _literals(".py", code) == [
        (2, "Café A •"), (3, "Your changes were saved"), (5, r"C:\new"), (6, "Hello {name}, {count:.2f} left")]


def test_c8_a_file_python_cannot_read_still_gives_its_texts() -> None:
    assert _values(".py", 'print "Old style"\nx = "Caf\\u00e9"\n') == ["Old style", "Café"]


def test_c8_a_joined_text_inside_gettext_is_routed(tmp_path) -> None:
    texts = _texts(_scan(tmp_path, "a.py", '''from flask_babel import gettext as _
def f():
    flash(_("Your changes were "
            "saved just now"))
    return _(
        "Please open the settings page"
    )
'''))
    assert not texts


# --- C7 and O10: the stored scan ---------------------------------------------


@pytest.fixture
def shop(tmp_path, make_config):
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.js").write_text('alert("Your cart is empty");\n', encoding="utf-8")
    (src / "b.js").write_text('alert("Please sign in first");\n', encoding="utf-8")

    def config(**over):
        return make_config(tmp_path, scan_adapter="source", scan_src_dirs=["src"], **over)

    return SimpleNamespace(root=tmp_path, src=src, config=config)


def _run(cfg, **req):
    from llm_localizator.ops.agent_hardcoded import AgentHardcodedRequest, op_agent_hardcoded

    return op_agent_hardcoded(cfg, AgentHardcodedRequest(**req))


def _found(result) -> set[str]:
    return {h["text"] for h in result.data["hits"]}


def test_c7_a_run_for_some_paths_sees_changed_settings(shop) -> None:
    (shop.src / "a.js").write_text('say(txt("Your cart is empty"));\n', encoding="utf-8")
    assert "Your cart is empty" in _found(_run(shop.config()))
    assert _found(_run(shop.config(scan_t_functions=["txt"]), paths=["src/a.js"])) == set()


@pytest.mark.parametrize("name", ["requirements.txt", "pyproject.toml", "setup.cfg"])
def test_c7_a_changed_dependency_list_makes_the_scan_old(shop, name) -> None:
    from llm_localizator.ops.agent_hardcoded import _settings_key

    before = _settings_key(shop.config(), "source")
    (shop.root / name).write_text("PySide6\n", encoding="utf-8")
    assert _settings_key(shop.config(), "source") != before


def test_c7_a_file_that_crashed_is_read_again(shop, monkeypatch) -> None:
    from llm_localizator.scan.raw_js import RawJsScanner

    real = RawJsScanner.scan_text

    def broken(self, rel, *args):
        if rel.endswith("a.js"):
            raise RuntimeError("boom")
        return real(self, rel, *args)

    monkeypatch.setattr(RawJsScanner, "scan_text", broken)
    assert "Your cart is empty" not in _found(_run(shop.config()))
    monkeypatch.setattr(RawJsScanner, "scan_text", real)
    assert "Your cart is empty" in _found(_run(shop.config()))


def test_o10_a_limited_scan_does_not_replace_the_full_one(shop) -> None:
    from llm_localizator.ops.agent_hardcoded import scan_cache_status

    _run(shop.config())
    full = scan_cache_status(shop.config())
    limited = _run(shop.config(), limit=1)
    assert len(_found(limited)) == 1
    after = scan_cache_status(shop.config())
    assert after["total"] == full["total"] == 2 and not after["stale"]
    raw = json.loads((shop.config().state_root() / "scan_cache.json").read_text(encoding="utf-8"))
    assert raw["limit"] is None


def test_o10_a_limited_scan_alone_leaves_no_stored_scan(shop) -> None:
    from llm_localizator.ops.agent_hardcoded import scan_cache_status

    _run(shop.config(), limit=1)
    assert scan_cache_status(shop.config())["cached"] is False


def test_c7_a_changed_language_table_makes_the_scan_old(shop, monkeypatch) -> None:
    from llm_localizator.core import languages
    from llm_localizator.ops.agent_hardcoded import _settings_key

    before = _settings_key(shop.config(), "source")
    monkeypatch.setattr(languages, "_LANGUAGES", languages._LANGUAGES[:-1])
    assert _settings_key(shop.config(), "source") != before


def test_o10_paths_reach_the_queued_command() -> None:
    from llm_localizator.projects.taskqueue import _apply_extra_args

    assert _apply_extra_args(["run-agent-hardcoded", "shop", "--llm"], {"--paths": "src/a.js\nsrc/b c.js"}) == [
        "run-agent-hardcoded", "shop", "--llm", "--paths", '"src/a.js"', '"src/b c.js"']


def test_o10_a_queued_scan_keeps_its_paths(shop, monkeypatch) -> None:
    from llm_localizator.projects import taskqueue

    sent = {}
    monkeypatch.setattr(taskqueue, "tq_available", lambda: True)
    monkeypatch.setattr(taskqueue, "submit", lambda cfg, job, overrides: sent.update(overrides) or SimpleNamespace(
        exit_code=0, message="", task_ids=[]))
    result = _run(shop.config(), llm=True, submit=True, paths=["src/a.js"])
    assert (not result.ok and not sent) or "src/a.js" in " ".join(map(str, sent.values()))


def test_c8_a_bad_escape_in_the_file_is_not_our_warning(recwarn) -> None:
    from llm_localizator.scan import py_sinks

    assert py_sinks._parse('PATTERN = "\\d+ step5"\n') is not None
    assert not recwarn.list
