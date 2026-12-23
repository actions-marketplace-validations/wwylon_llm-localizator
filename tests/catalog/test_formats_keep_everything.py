"""Code health step 2: saving a catalogue file keeps everything the engine does not translate.

Each file is realistic: comments, odd characters, unknown parts. Files are written and read as bytes, and
content is compared with independent parsers, so an adapter cannot hide a loss from its own ``load``.
"""

from __future__ import annotations

import json
import plistlib
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml

from llm_localizator.catalog import build_catalog

SEP = "\x04"
pytestmark = pytest.mark.filterwarnings("error::UserWarning")

RESX = """<?xml version="1.0" encoding="utf-8"?>
<root>
  <!-- old: <data name="Greeting" xml:space="preserve"><value>Hi</value></data> -->
  <resheader name="version">
    <value>2.0</value>
  </resheader>
  <data name="Greeting" xml:space="preserve">
    <value>Hello {0}</value>
    <comment>Shown on login</comment>
  </data>
  <data name="Raw"><value><![CDATA[a </value></data> b]]></value></data>
  <data name="Logo" type="System.Resources.ResXFileRef, System.Windows.Forms">
    <value>logo.png;System.Drawing.Bitmap</value>
  </data>
  <data name="Bye" xml:space="preserve">
    <value>Bye \u2028 \U0001f600</value>
  </data>
</root>
"""

XLIFF = """<?xml version="1.0" encoding="UTF-8"?>
<xliff version="1.2" xmlns="urn:oasis:names:tc:xliff:document:1.2">
  <file original="app" source-language="en" target-language="pl" datatype="plaintext">
    <header><tool tool-id="x" tool-name="y"/></header>
    <body>
      <!-- was: <trans-unit id="Greeting"><source>Hi</source><target>Hej</target></trans-unit> -->
      <trans-unit id="Greeting" approved="yes"><source>Hello</source><target state="final">Witaj</target></trans-unit>
      <trans-unit id="Raw"><source><![CDATA[a</source>]]></source><target><![CDATA[a</target></trans-unit>b]]></target></trans-unit>
      <trans-unit id="Brand" translate="no"><source>Brand</source></trans-unit>
      <trans-unit id="Bye"><source>Bye</source><target>Pa \U0001f600</target></trans-unit>
    </body>
  </file>
</xliff>
"""

QT = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1" language="pl" sourcelanguage="en">
<!-- <context><name>Main</name><message><source>Greeting</source><translation>Hej</translation></message></context> -->
<context>
    <name>Main</name>
    <!-- <message><source>Greeting</source><translation>Stare</translation></message> -->
    <message>
        <location filename="../main.cpp" line="12"/>
        <source>Greeting</source>
        <translatorcomment>kept</translatorcomment>
        <translation>Witaj</translation>
    </message>
    <message>
        <source>Bye</source>
        <translation>Pa \U0001f600</translation>
    </message>
</context>
</TS>
"""

ANDROID = """<?xml version="1.0" encoding="utf-8"?>
<!-- Copyright -->
<resources xmlns:tools="http://schemas.android.com/tools" xmlns:xliff="urn:oasis:names:tc:xliff:document:1.2">
    <!-- Greets the player -->
    <string name="Greeting" tools:ignore="Typos">Hello</string>
    <color name="accent">#ff0000</color>
    <string name="percent" formatted="false">100% %s</string>
    <string name="wrapped">One
        two
        three</string>
    <string name="spaced">"a  b"</string>
    <string name="emoji">\\uD83D\\uDE00 ok</string>
    <string name="span">Hi <xliff:g id="who" example="Ann">%1$s</xliff:g></string>
    <plurals name="files">
        <!-- counted -->
        <item quantity="one">Issue #%d</item>
        <item quantity="other">Issues #%d</item>
    </plurals>
    <string-array name="days"><item>Mon</item><item>Tue</item></string-array>
    <integer name="max">5</integer>
    <string name="Bye">Bye</string>
</resources>
"""

PROPERTIES = """# Title C:\\temp\\
Greeting=Hello
! section
Bye : Bye \\
    now
empty=

# last comment
"""

STRINGS = """/* Greets */
"Greeting" = "Hello";
// "Greeting" = "Old";
Bye = "Bye \U0001f600";

/* tail */
"""

PHP = """<?php

/* Auth texts */
return [
    // greets
    'Greeting' => 'Hello',
    'nested' => [
        # inner
        "a" => "x $",   // side note
        'b' => 'y',
    ],
    'Bye' => 'It\\'s over',
];
"""

YAML = """# Rails file
pl:
  # greets
  Greeting: Witaj   # side note
  date:
    order: [day, month]
    format: '%d'
  count: 5
  enabled: true
  yes: Tak
  no: "Nie"
  nothing:
  block: |
    line one
    line two
  Bye: 'Pa'
"""

TOML = """# Hugo
Greeting = "Hello" # side note
Bye = "Bye"

# counted
[reading]
description = "Under the title"
one = "One minute"
other = "{{ .Count }} minutes"
"""

STRINGSDICT = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<!-- greets -->
	<key>Greeting</key>
	<dict>
		<key>NSStringLocalizedFormatKey</key>
		<string>%#@n@</string>
		<key>n</key>
		<dict>
			<key>NSStringFormatSpecTypeKey</key>
			<string>NSStringPluralRuleType</string>
			<key>NSStringFormatValueTypeKey</key>
			<string>lu</string>
			<key>one</key>
			<string>%lu item</string>
			<key>other</key>
			<string>%lu items</string>
		</dict>
	</dict>
	<key>two</key>
	<dict>
		<key>NSStringLocalizedFormatKey</key>
		<string>%#@files@</string>
		<key>files</key>
		<dict>
			<key>NSStringFormatSpecTypeKey</key>
			<string>NSStringPluralRuleType</string>
			<key>NSStringFormatValueTypeKey</key>
			<string>d</string>
			<key>one</key>
			<string>%d file in %#@dirs@</string>
			<key>other</key>
			<string>%d files in %#@dirs@</string>
		</dict>
		<key>dirs</key>
		<dict>
			<key>NSStringFormatSpecTypeKey</key>
			<string>NSStringPluralRuleType</string>
			<key>NSStringFormatValueTypeKey</key>
			<string>d</string>
			<key>other</key>
			<string>%d folders</string>
		</dict>
	</dict>
</dict>
</plist>
"""

PO = """# Translators
msgid ""
msgstr ""
"Content-Type: text/plain; charset=UTF-8\\n"
"Language: pl\\n"
"Plural-Forms: nplurals=3; plural=(n==1 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);\\n"

# note
#. extracted
#: app.py:3
#, python-format
msgid "Greeting"
msgstr "Witaj"

msgid "Bye"
msgstr "Pa"

#~ msgid "gone"
#~ msgstr "stare"
"""

CSV = 'key,note,en,pl\nGreeting,"greets, often",Hello,Witaj\n,,,\n# section,,,\nBye,,Bye,Pa\n'

#: fmt -> (path template, text of the "pl" file, whether an unchanged save keeps every byte)
FILES: dict[str, tuple[str, str]] = {
    "resx": ("app.{locale}.resx", RESX),
    "xliff": ("app.{locale}.xlf", XLIFF),
    "qt-ts": ("app_{locale}.ts", QT),
    "android-xml": ("values-{locale}/strings.xml", ANDROID),
    "properties": ("m_{locale}.properties", PROPERTIES),
    "ios-strings": ("{locale}.lproj/L.strings", STRINGS),
    "php-array": ("{locale}/app.php", PHP),
    "yaml": ("{locale}.yml", YAML),
    "toml": ("{locale}.toml", TOML),
    "ios-stringsdict": ("{locale}.lproj/L.stringsdict", STRINGSDICT),
    "po": ("{locale}.po", PO),
    "csv": ("t.csv", CSV),
}
JSON_FILES: dict[str, tuple[str, object]] = {
    "json-nested": ("{locale}.json", {"Greeting": "Hi", "a": {"n": 1, "l": ["x"], "t": "T"}, "x.y": "dotted", "Bye": "B"}),
    "json-flat": ("{locale}.json", {"$schema": "s", "Greeting": "Hi", "n": 1, "Bye": "B"}),
    "arb": ("app_{locale}.arb", {"@@locale": "pl", "@@author": "Ann", "@@x-team": "core", "Greeting": "Hi",
                                 "@Greeting": {"description": "greets"}, "Bye": "B"}),
    "chrome-messages": ("_locales/{locale}/messages.json", {
        "Greeting": {"message": "Hi $1, $$5 for $who$", "placeholders": {"who": {"content": "$2"}}},
        "odd": {"description": "no message"}, "Bye": {"message": "B"}}),
    "go-i18n": ("{locale}.json", [{"id": "Greeting", "translation": "Hi", "hash": "h"}, {"id": "Bye", "translation": "B"},
                                  {"id": "empty", "description": "no text yet"}]),
    "multilang-json": ("t.json", {"doNotTranslate": ["X"], "ui": {"Greeting": {"en": "Hi", "pl": "Hej"}},
                                  "terms": {"Bye": {"en": "B", "pl": "P", "note": "n"}}}),
    "xcstrings": ("L.xcstrings", {"sourceLanguage": "en", "version": "1.0", "strings": {
        "Greeting": {"comment": "c", "localizations": {"pl": {"stringUnit": {"state": "translated", "value": "Hej"}}}},
        "Bye": {"localizations": {"pl": {"stringUnit": {"state": "needs_review", "value": "Pa"}}}}}}),
}


def _put(root: Path, rel: str, text: str, newline: str = "\n", encoding: str = "utf-8") -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\n", newline).encode(encoding))
    return path


def _open(root: Path, fmt: str, template: str, text: str, **kw):
    path = _put(root, template.replace("{locale}", "pl"), text, **kw)
    return build_catalog(fmt, root, template, "en"), path


# ---------------------------------------------------------------- every format


@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize("fmt", sorted(FILES))
def test_unchanged_save_keeps_every_byte(fmt: str, newline: str, tmp_path: Path) -> None:
    template, text = FILES[fmt]
    cat, path = _open(tmp_path, fmt, template, text, newline=newline)
    before = path.read_bytes()
    messages = cat.load("pl", "")
    assert "Greeting" in messages or f"Main{SEP}Greeting" in messages
    cat.save("pl", "", dict(messages))
    assert path.read_bytes() == before


@pytest.mark.parametrize("fmt", sorted(set(FILES) - {"csv", "po"}))
def test_edit_and_delete_touch_only_their_own_entry(fmt: str, tmp_path: Path) -> None:
    template, text = FILES[fmt]
    cat, path = _open(tmp_path, fmt, template, text)
    prefix = f"Main{SEP}" if fmt == "qt-ts" else ""
    messages = dict(cat.load("pl", ""))
    greeting = "{n, plural, one {%lu cat} other {%lu cats}}" if fmt == "ios-stringsdict" else "Changed 'it' & \"that\""
    messages[prefix + "Greeting"] = greeting
    messages.pop(prefix + "Bye", None)
    extra = "{n, plural, one {%d a} other {%d b}}" if fmt == "ios-stringsdict" else "Added"
    messages[prefix + "Added"] = extra
    cat.save("pl", "", dict(messages))
    cat.invalidate()
    assert cat.load("pl", "") == messages
    old = [line.strip() for line in text.split("\n") if line.strip()]
    new = path.read_text(encoding="utf-8")
    changed = [line for line in old if line not in new]
    assert all("Greeting" in x or "Hello" in x or "Bye" in x or "Witaj" in x or "Pa" in x or "item" in x or x == "now"
               for x in changed), changed


@pytest.mark.parametrize("fmt", sorted(JSON_FILES))
def test_json_formats_keep_every_value(fmt: str, tmp_path: Path) -> None:
    template, data = JSON_FILES[fmt]
    cat, path = _open(tmp_path, fmt, template, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    cat.save("pl", "", dict(cat.load("pl", "")))
    assert json.loads(path.read_text(encoding="utf-8")) == data


# ---------------------------------------------------------------- A3 comments and CDATA (E2)


@pytest.mark.parametrize("fmt", ["resx", "xliff", "qt-ts"])
def test_a3_entry_repeated_in_a_comment_is_not_deleted(fmt: str, tmp_path: Path) -> None:
    template, text = FILES[fmt]
    cat, path = _open(tmp_path, fmt, template, text)
    key = f"Main{SEP}Greeting" if fmt == "qt-ts" else "Greeting"
    cat.save("pl", "", {**cat.load("pl", ""), key: "Nowe"})
    cat.invalidate()
    assert cat.load("pl", "")[key] == "Nowe"
    out = path.read_text(encoding="utf-8")
    assert out.count("<!--") == text.count("<!--") and "Nowe" not in out[out.index("<!--"):out.index("-->")]


def test_resx_keeps_bom_and_attributes(tmp_path: Path) -> None:
    text = RESX.replace('<data name="Greeting"', '<data name="Greeting" x="1"')
    cat, path = _open(tmp_path, "resx", "app.{locale}.resx", text, encoding="utf-8-sig", newline="\r\n")
    cat.save("pl", "", {**cat.load("pl", ""), "Greeting": "Nowe"})
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and b'x="1"' in raw
    assert raw.count(b"\n") == raw.count(b"\r\n")


# ---------------------------------------------------------------- A4 YAML


def test_a4_yaml_keeps_lists_numbers_and_word_keys(tmp_path: Path) -> None:
    cat, path = _open(tmp_path, "yaml", "{locale}.yml", YAML)
    messages = cat.load("pl", "")
    assert messages["yes"] == "Tak" and messages["no"] == "Nie"
    cat.save("pl", "", {**messages, "Greeting": "Cześć", "date.new": "No"})
    data = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)["pl"]
    assert data["date"] == {"order": ["day", "month"], "format": "%d", "new": "No"}
    assert data["count"] == "5" and data["enabled"] == "true" and data["yes"] == "Tak"
    typed = yaml.safe_load(path.read_text(encoding="utf-8"))["pl"]
    assert typed["count"] == 5 and typed["enabled"] is True and typed["date"]["new"] == "No"


def test_a4_yaml_norwegian_locale_root(tmp_path: Path) -> None:
    _put(tmp_path, "en.yml", "en:\n  a: Hello\n")
    path = _put(tmp_path, "no.yml", "no:\n  a: Hei\n")
    cat = build_catalog("yaml", tmp_path, "{locale}.yml", "en")
    assert cat.load("no", "") == {"a": "Hei"}
    cat.save("no", "", {"a": "Hallo"})
    assert yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader) == {"no": {"a": "Hallo"}}


def test_a4_yaml_shared_anchor_edit_changes_one_key(tmp_path: Path) -> None:
    text = "base: &b\n  ok: OK\n  no way: x\nform:\n  <<: *b\n  title: T\n"
    path = _put(tmp_path, "pl.yml", text)
    cat = build_catalog("yaml", tmp_path, "{locale}.yml", "en")
    messages = dict(cat.load("pl", ""))
    assert messages["form.ok"] == "OK"
    cat.save("pl", "", dict(messages))
    assert path.read_text(encoding="utf-8") == text
    messages["form.ok"] = "Dobrze"
    cat.save("pl", "", dict(messages))
    cat.invalidate()
    assert cat.load("pl", "") == messages


# ---------------------------------------------------------------- A9 stringsdict


def test_a9_nested_rules_are_kept_and_the_rest_loads(tmp_path: Path) -> None:
    cat, path = _open(tmp_path, "ios-stringsdict", "{locale}.lproj/L.stringsdict", STRINGSDICT)
    messages = cat.load("pl", "")
    assert list(messages) == ["Greeting"]
    cat.save("pl", "", {"Greeting": "{n, plural, one {%lu cat} other {%lu cats}}"})
    before, after = plistlib.loads(STRINGSDICT.encode()), plistlib.loads(path.read_bytes())
    assert after["two"] == before["two"]
    assert after["Greeting"]["n"]["one"] == "%lu cat"


def test_a9_new_language_copies_the_number_type(tmp_path: Path) -> None:
    _put(tmp_path, "en.lproj/L.stringsdict", STRINGSDICT)
    cat = build_catalog("ios-stringsdict", tmp_path, "{locale}.lproj/L.stringsdict", "en")
    cat.save("de", "", {"Greeting": "{n, plural, one {%lu Ding} other {%lu Dinge}}"})
    out = plistlib.loads((tmp_path / "de.lproj/L.stringsdict").read_bytes())
    assert out["Greeting"]["n"]["NSStringFormatValueTypeKey"] == "lu"


# ---------------------------------------------------------------- A10 Android


def _android_values(path: Path) -> dict[str, str]:
    return {n.get("name"): "".join(n.itertext()) for n in ET.parse(path).getroot() if n.get("name")}


def test_a10_wrapped_quoted_and_emoji_strings(tmp_path: Path) -> None:
    cat, path = _open(tmp_path, "android-xml", "values-{locale}/strings.xml", ANDROID)
    messages = dict(cat.load("pl", ""))
    assert messages["wrapped"] == "One two three"
    assert messages["spaced"] == "a  b"
    assert messages["emoji"] == "\U0001f600 ok"
    messages.update(spaced="c  d", emoji="\U0001f600 tak")
    cat.save("pl", "", dict(messages))
    cat.invalidate()
    assert cat.load("pl", "") == messages
    values = _android_values(path)
    assert values["spaced"] == '"c  d"' and values["accent"] == "#ff0000" and values["max"] == "5"


@pytest.mark.parametrize("locale,folder", [
    ("zh-Hant", "values-b+zh+Hant"), ("zh-Hant-TW", "values-b+zh+Hant+TW"), ("es-419", "values-b+es+419"),
    ("pt-BR", "values-pt-rBR"), ("de", "values-de")])
def test_a10_folder_names(locale: str, folder: str, tmp_path: Path) -> None:
    _put(tmp_path, "values-en/strings.xml", '<resources><string name="a">A</string></resources>')
    cat = build_catalog("android-xml", tmp_path, "values-{locale}/strings.xml", "en")
    cat.save(locale, "", {"a": "B"})
    assert (tmp_path / folder / "strings.xml").is_file()
    assert cat.locales_present() == [locale]


def test_a10_texts_in_the_old_wrong_folder_are_still_read(tmp_path: Path) -> None:
    _put(tmp_path, "values-en/strings.xml", '<resources><string name="a">A</string></resources>')
    _put(tmp_path, "values-zh-rHANT/strings.xml", '<resources><string name="a">甲</string></resources>')
    cat = build_catalog("android-xml", tmp_path, "values-{locale}/strings.xml", "en")
    assert cat.locales_present() == ["zh-Hant"]
    assert cat.load("zh-Hant", "") == {"a": "甲"}
    cat.save("zh-Hant", "", cat.load("zh-Hant", ""))
    assert _android_values(tmp_path / "values-b+zh+Hant/strings.xml") == {"a": "甲"}


# ---------------------------------------------------------------- A11 Qt

QT_IDS = """<?xml version="1.0" encoding="utf-8"?>
<TS version="2.1" sourcelanguage="en">
<context>
    <name>Main</name>
    <message id="open-file"><source>Open</source><translation>{0}</translation></message>
    <message id="open-door"><source>Open</source><translation>{1}</translation></message>
    <message id="single"><source>Close</source><translation>{2}</translation></message>
</context>
</TS>
"""


def test_a11_two_ids_with_one_source_text_are_two_keys(tmp_path: Path) -> None:
    _put(tmp_path, "app_en.ts", QT_IDS.format("", "", ""))
    path = _put(tmp_path, "app_pl.ts", QT_IDS.format("Otwórz plik", "Otwórz drzwi", "Zamknij"))
    cat = build_catalog("qt-ts", tmp_path, "app_{locale}.ts", "en")
    source, target = cat.load("en", ""), cat.load("pl", "")
    assert len(source) == 3 and set(source) == set(target)
    assert f"Main{SEP}Close" in source  # a key without a clash stays as it was
    before = path.read_bytes()
    cat.save("pl", "", dict(target))
    assert path.read_bytes() == before
    cat.save("de", "", {k: v.upper() for k, v in target.items()})
    assert {k: v.upper() for k, v in target.items()} == cat.load("de", "")
    assert 'id="open-door"' in (tmp_path / "app_de.ts").read_text(encoding="utf-8")


def test_a11_untranslated_messages_stay_unfinished(tmp_path: Path) -> None:
    _put(tmp_path, "app_en.ts", QT_IDS.format("", "", ""))
    text = QT_IDS.format("Otwórz plik", "Otwórz drzwi", "").replace(
        "<source>Close</source><translation>", '<source>Close</source><translation type="unfinished">')
    path = _put(tmp_path, "app_pl.ts", text)
    cat = build_catalog("qt-ts", tmp_path, "app_{locale}.ts", "en")
    key = next(k for k, v in cat.load("pl", "").items() if v == "Otwórz plik")
    cat.write("pl", "", {key: "Otwórz"})
    out = path.read_text(encoding="utf-8")
    assert '<source>Close</source><translation type="unfinished"></translation>' in out
    assert "<translation>Otwórz</translation>" in out


# ---------------------------------------------------------------- A12 literal "#"


def test_a12_literal_hash_in_android_and_qt_plurals(tmp_path: Path) -> None:
    cat, path = _open(tmp_path, "android-xml", "values-{locale}/strings.xml", ANDROID)
    messages = dict(cat.load("pl", ""))
    messages["files"] = messages["files"].replace("Issues", "Tickets")
    cat.save("pl", "", messages)
    out = path.read_text(encoding="utf-8")
    assert "Issue #%d" in out and "Tickets #%d" in out
    qt = QT.replace("<message>\n        <source>Bye</source>\n        <translation>Pa \U0001f600</translation>",
                    '<message numerus="yes">\n        <source>Bye</source>\n        <translation><numerusform>Nr #%n</numerusform>'
                    "<numerusform>Nry #%n</numerusform><numerusform>Nrów #%n</numerusform></translation>")
    cat, path = _open(tmp_path, "qt-ts", "app_{locale}.ts", qt)
    key = f"Main{SEP}Bye"
    cat.save("pl", "", {**cat.load("pl", ""), key: cat.load("pl", "")[key].replace("Nrów", "Numerów")})
    assert "Numerów #%n" in path.read_text(encoding="utf-8")


# ---------------------------------------------------------------- A13 smaller losses


def test_a13_multilang_value_stays_in_its_own_section(tmp_path: Path) -> None:
    template, data = JSON_FILES["multilang-json"]
    cat, path = _open(tmp_path, "multilang-json", template, json.dumps(data))
    cat.save("pl", "", {"Greeting": "Cześć", "Bye": "Pa"})
    out = json.loads(path.read_text(encoding="utf-8"))
    assert out["terms"]["Bye"] == {"en": "B", "pl": "Pa", "note": "n"} and "Bye" not in out["ui"]
    cat.save("pl", "", {"Greeting": "Cześć"})
    assert "pl" not in json.loads(path.read_text(encoding="utf-8"))["terms"]["Bye"]


XLIFF_TWO = """<xliff version="1.2">
<file original="a.html" source-language="en"{t}><body>
<trans-unit id="t"><source>One</source>{0}</trans-unit>
<trans-unit id="only"><source>Only</source>{2}</trans-unit>
</body></file>
<file original="b.html" source-language="en"{t}><body>
<trans-unit id="t"><source>Two</source>{1}</trans-unit>
</body></file>
</xliff>
"""


def test_a13_same_unit_id_in_two_files(tmp_path: Path) -> None:
    _put(tmp_path, "m.en.xlf", XLIFF_TWO.format("", "", "", t=""))
    t = ' target-language="pl"'
    path = _put(tmp_path, "m.pl.xlf", XLIFF_TWO.format("<target>Jeden</target>", "<target>Dwa</target>", "<target>Tylko</target>", t=t))
    cat = build_catalog("xliff", tmp_path, "m.{locale}.xlf", "en")
    source, target = cat.load("en", ""), cat.load("pl", "")
    assert sorted(source.values()) == ["One", "Only", "Two"] and set(source) == set(target)
    assert source["only"] == "Only"
    before = path.read_bytes()
    cat.save("pl", "", dict(target))
    assert path.read_bytes() == before
    cat.save("de", "", {k: v.upper() for k, v in target.items()})
    assert cat.load("de", "") == {k: v.upper() for k, v in target.items()}


def test_a13_ios_unquoted_keys_and_utf16(tmp_path: Path) -> None:
    cat, path = _open(tmp_path, "ios-strings", "{locale}.lproj/L.strings", STRINGS, encoding="utf-16")
    assert cat.load("pl", "") == {"Greeting": "Hello", "Bye": "Bye \U0001f600"}
    cat.save("pl", "", {"Greeting": "Witaj", "Bye": "Pa"})
    raw = path.read_bytes()
    assert raw[:2] in (b"\xff\xfe", b"\xfe\xff")
    out = raw.decode("utf-16")
    assert 'Bye = "Pa";' in out and '"Greeting" = "Witaj";' in out and "/* tail */" in out


def test_a13_properties_comment_ending_in_a_backslash(tmp_path: Path) -> None:
    cat, _path = _open(tmp_path, "properties", "m_{locale}.properties", PROPERTIES + "odd=a\u2028b\u0085c\n")
    assert cat.load("pl", "") == {"Greeting": "Hello", "Bye": "Bye now", "empty": "", "odd": "a\u2028b\u0085c"}


def test_a13_chrome_numbered_substitutions(tmp_path: Path) -> None:
    cat, path = _open(tmp_path, "chrome-messages", "_locales/{locale}/messages.json",
                      json.dumps({"a": {"message": "Hi $1"}, "b": {"message": "Pay $$5"}}))
    cat.save("pl", "", {"a": "Hej $1", "b": cat.load("pl", "")["b"].replace("Pay", "Koszt") + " $"})
    out = json.loads(path.read_text(encoding="utf-8"))
    assert out["a"]["message"] == "Hej $1" and out["b"]["message"] == "Koszt $$5 $$"


def test_csv_without_a_key_column_is_refused_not_emptied(tmp_path: Path) -> None:
    text = "key;en;pl\na;A;B\n"
    cat, path = _open(tmp_path, "csv", "t.csv", text)
    with pytest.raises(ValueError, match="key"):
        cat.save("pl", "", {"a": "C"})
    assert path.read_text(encoding="utf-8") == text


def test_csv_keeps_the_excel_mark(tmp_path: Path) -> None:
    cat, path = _open(tmp_path, "csv", "t.csv", CSV, encoding="utf-8-sig", newline="\r\n")
    cat.save("pl", "", {**cat.load("pl", ""), "Greeting": "Hej"})
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and raw.count(b"\n") == raw.count(b"\r\n") and b"# section" in raw


# ---------------------------------------------------------------- C9 plural slots

CS = "{n, plural, one {# bod} few {# body} many {# bodu} other {# bodů}}"


def test_c9_every_language_writes_the_form_its_rule_selects() -> None:
    """Each slot of our own ``Plural-Forms`` rule must hold the category CLDR gives the same whole number."""
    from llm_localizator.core.locales import profile
    from llm_localizator.core.plural import plural_category
    from llm_localizator.core.plurals import gettext_slot_order, nplurals_from_header

    for loc in "ar cs de en es fr he hr id it ja ko nl pl pt pt-BR ro ru sk sl th tr uk vi zh".split():
        header = profile(loc).gettext_plural_forms or profile("en").gettext_plural_forms
        order = gettext_slot_order(loc, nplurals_from_header(header))
        for n in range(1, 130):
            slot = _c_plural(header, n)
            want = plural_category(loc, n)
            if want in order:
                assert order[slot] == want, (loc, n, order)


def _c_plural(header: str, n: int) -> int:
    import re

    expr = header.split("plural=", 2)[-1].strip().rstrip(";")
    expr = expr.replace("&&", " and ").replace("||", " or ").replace("!=", "__ne__")
    expr = expr.replace("__ne__", "!=")

    def ternary(text: str) -> int:
        text = text.strip()
        while text.startswith("(") and _closes(text) == len(text) - 1:
            text = text[1:-1].strip()
        depth = 0
        for i, ch in enumerate(text):
            depth += {"(": 1, ")": -1}.get(ch, 0)
            if ch == "?" and depth == 0:
                level = 0
                for j in range(i + 1, len(text)):
                    level += {"?": 1, ":": -1}.get(text[j], 0)
                    if level == -1:
                        cond = eval(text[:i], {"__builtins__": {}}, {"n": n})  # noqa: S307 - our own constants
                        return ternary(text[i + 1:j]) if cond else ternary(text[j + 1:])
        assert re.fullmatch(r"[\sn0-9%()<>=!andor]+", text), text
        return int(eval(text, {"__builtins__": {}}, {"n": n}))  # noqa: S307 - our own constants

    return ternary(expr)


def _closes(text: str) -> int:
    depth = 0
    for i, ch in enumerate(text):
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if depth == 0:
            return i
    return -1


@pytest.mark.parametrize("locale", ["cs", "sk"])
def test_c9_czech_and_slovak_po_and_qt(locale: str, tmp_path: Path) -> None:
    po = build_catalog("po", tmp_path, "{locale}.po", "en")
    po.save(locale, "", {"points": CS})
    assert 'msgstr[2] "%(n)s bodů"' in (tmp_path / f"{locale}.po").read_text(encoding="utf-8")
    assert "other {# bodů}" in po.load(locale, "")["points"]
    qt = build_catalog("qt-ts", tmp_path, "{locale}.ts", "en")
    qt.save(locale, "", {"points": CS})
    text = (tmp_path / f"{locale}.ts").read_text(encoding="utf-8")
    assert text.count("<numerusform>") == 3 and "<numerusform>%n bodů</numerusform>" in text


def test_c9_qt_writes_three_polish_forms(tmp_path: Path) -> None:
    qt = build_catalog("qt-ts", tmp_path, "{locale}.ts", "en")
    qt.save("pl", "", {"p": "{n, plural, one {# plik} few {# pliki} many {# plików} other {# pliku}}"})
    text = (tmp_path / "pl.ts").read_text(encoding="utf-8")
    assert text.count("<numerusform>") == 3 and "pliku" not in text


# ---------------------------------------------------------------- TOML


def test_toml_new_plain_text_goes_before_the_tables(tmp_path: Path) -> None:
    cat, path = _open(tmp_path, "toml", "{locale}.toml", TOML)
    cat.save("pl", "", {**cat.load("pl", ""), "zzz": "New"})
    text = path.read_text(encoding="utf-8")
    assert tomllib.loads(text)["zzz"] == "New" and "# side note" in text and "# counted" in text


# ---------------------------------------------------------------- the round-trip check (ADR-194)


@pytest.mark.parametrize("fmt", sorted({**FILES, **JSON_FILES}))
def test_check_finds_no_loss_in_any_format(fmt: str, tmp_path: Path) -> None:
    from llm_localizator.catalog.roundtrip import inventory, lost_on_save

    template, data = {**JSON_FILES, **FILES}[fmt]
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    cat, path = _open(tmp_path, fmt, template, text)
    before = path.read_bytes()
    assert len(inventory(path)) > 2
    assert lost_on_save(cat, "pl", "") == []
    assert path.read_bytes() == before


def _dropping(cat):
    """An adapter that loses comments, as several did before."""
    from llm_localizator.catalog.properties import PropertiesCatalog

    def save(self, locale, namespace, messages):
        path = self.path_for(locale, namespace)
        path.write_text("".join(f"{k}={v}\n" for k, v in messages.items()), encoding="utf-8")
        self._bust_cache(path)

    return type("Lossy", (PropertiesCatalog,), {"save": save})(cat.root, cat.path_template, cat.source_locale)


def test_a_write_that_would_lose_content_is_refused(tmp_path: Path) -> None:
    from llm_localizator.catalog.roundtrip import LossyWriteError, lost_on_save

    good, path = _open(tmp_path, "properties", "m_{locale}.properties", "# keep me\nGreeting=Hello\n")
    other = _put(tmp_path, "m_de.properties", "Greeting=Hallo\n")
    cat = _dropping(good)
    assert lost_on_save(cat, "pl", "") == ["# keep me"]
    before = path.read_bytes()
    with pytest.raises(LossyWriteError, match="keep me.*allow_lossy_writes"):
        cat.save("pl", "", {"Greeting": "Hej"})
    assert path.read_bytes() == before
    cat.save("de", "", {"Greeting": "Moin"})  # other files work as usual
    assert "Moin" in other.read_text(encoding="utf-8")
    cat.allow_lossy = True
    cat.save("pl", "", {"Greeting": "Hej"})
    assert path.read_text(encoding="utf-8") == "Greeting=Hej\n"


def _project(root: Path, fmt: str, path: str, extra: str = ""):
    from llm_localizator.projects import load_config

    config = root / ".llm-localize.toml"
    config.write_text(f'[project]\nname = "demo"\n[catalog]\nformat = "{fmt}"\npath = "{path}"\n{extra}'
                      '[locales]\ntargets = ["cs"]\n', encoding="utf-8")
    return load_config(config)


def test_setting_reaches_the_catalogue(tmp_path: Path) -> None:
    from llm_localizator.catalog import catalog_for

    assert catalog_for(_project(tmp_path, "po", "{locale}.po")).allow_lossy is False
    assert catalog_for(_project(tmp_path, "po", "{locale}.po", "allow_lossy_writes = true\n")).allow_lossy is True


def test_c9_files_with_the_wrong_third_form_are_found(tmp_path: Path) -> None:
    from llm_localizator.catalog import HistoryStore, make_history_event
    from llm_localizator.ops.roundtrip import op_check_roundtrip

    cfg = _project(tmp_path, "po", "{locale}.po")
    cat = build_catalog("po", tmp_path, "{locale}.po", "en")
    cat.save("en", "", {"points": "{n, plural, one {# point} other {# points}}"})
    cat.save("cs", "", {"points": CS})
    HistoryStore(cfg.history_root()).append("cs", make_history_event(
        namespace="", key="points", prev=None, next_text=CS, model="m", status="done", src_sha="x", trigger="translate"))
    assert op_check_roundtrip(cfg).ok
    path = tmp_path / "cs.po"
    path.write_bytes(path.read_bytes().replace("bodů".encode(), b"bodu"))  # what 0.6.12 wrote
    result = op_check_roundtrip(cfg)
    assert result.exit_code == 1 and result.data["wrong_plurals"] == ["cs\tpoints"]


# ---------------------------------------------------------------- A6 fragments of a plural text


def test_a6_a_stray_brace_is_a_failure_not_english() -> None:
    from llm_localizator.pipeline.translate_icu import _clean_llm_output, _safe_glue_output

    assert _safe_glue_output("You have ", "Masz {n} ") is None
    assert _safe_glue_output("You have ", "Masz ") == "Masz "
    assert _clean_llm_output("Fragment: x\nJeden\nDwa\n", "One\nTwo") == "Jeden\nDwa"
    assert _clean_llm_output("Jeden\nExplanation", "One") == "Jeden"


def test_po_with_three_forms_in_a_two_form_language(tmp_path: Path) -> None:
    """Django's es, it, fr and pt files: the middle form is for millions."""
    text = ('msgid ""\nmsgstr ""\n"Plural-Forms: nplurals=3; plural=n == 1 ? 0 : n != 0 && n % 1000000 == 0 ? 1 : 2;\\n"\n\n'
            'msgid "%d year"\nmsgid_plural "%d years"\nmsgstr[0] "%d año"\nmsgstr[1] "%d de años"\nmsgstr[2] "%d años"\n')
    cat, path = _open(tmp_path, "po", "{locale}.po", text)
    path = path.rename(tmp_path / "es.po")
    loaded = cat.load("es", "")["%d year"]
    assert "many {%d de años}" in loaded and "other {%d años}" in loaded
    cat.save("es", "", {"%d year": loaded})
    assert path.read_text(encoding="utf-8") == text
    cat.save("es", "", {"%d year": loaded.replace("%d años", "%d AÑOS")})
    assert 'msgstr[1] "%d de años"\nmsgstr[2] "%d AÑOS"' in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("fmt,target", [
    ("json-nested", "{}"), ("json-nested", '{"a": null, "b": {}}'), ("yaml", "a:\nb: {}\n"), ("yaml", ""), ("po", "")])
def test_an_empty_language_file_can_be_filled(fmt: str, target: str, tmp_path: Path) -> None:
    ext = {"yaml": "yml", "po": "po"}.get(fmt, "json")
    source = {"po": 'msgid "a"\nmsgstr "A"\n', "yaml": "a: A\nb:\n  c: C\n"}.get(fmt, '{"a": "A", "b": {"c": "C"}}')
    _put(tmp_path, f"en.{ext}", source)
    _put(tmp_path, f"pl.{ext}", target)
    cat = build_catalog(fmt, tmp_path, f"{{locale}}.{ext}", "en")
    cat.write("pl", "", {"a": "Ą"})
    assert cat.load("pl", "")["a"] == "Ą"


def test_old_encodings_take_letters_they_do_not_have(tmp_path: Path) -> None:
    (tmp_path / "en.properties").write_bytes(b"a=A\n")
    (tmp_path / "pl.properties").write_bytes("# caf\xe9\na=A\n".encode("iso-8859-1"))
    cat = build_catalog("properties", tmp_path, "{locale}.properties", "en")
    cat.save("pl", "", {"a": "Łódź مرحبا"})
    raw = (tmp_path / "pl.properties").read_bytes()
    assert raw.startswith("# caf\xe9".encode("iso-8859-1")) and b"\\u0141" in raw
    assert cat.load("pl", "") == {"a": "Łódź مرحبا"}


def test_js_module_loses_nothing_in_silence(tmp_path: Path) -> None:
    text = "// header\nexport default {\n  // about a\n  a: 'A',\n  n: { b: 'B' },\n};\n"
    for name in ("en", "pl"):
        _put(tmp_path, f"{name}.js", text)
    cat = build_catalog("js-module", tmp_path, "{locale}.js", "en")
    try:
        cat.save("pl", "", {"a": "Ą", "n.b": "B"})
    except ValueError as exc:
        assert "would lose" in str(exc) and (tmp_path / "pl.js").read_text(encoding="utf-8") == text
    else:
        after = (tmp_path / "pl.js").read_text(encoding="utf-8")
        assert "// header" in after and "// about a" in after and "Ą" in after


def test_a_plural_that_gains_forms_keeps_its_attributes(tmp_path: Path) -> None:
    _put(tmp_path, "values/strings.xml", '<resources><plurals name="p"><item quantity="other">%d x</item></plurals></resources>')
    _put(tmp_path, "values-pl/strings.xml",
         '<resources><plurals name="p" tools:ignore="X" xmlns:tools="t"><item quantity="other">%d x</item></plurals></resources>')
    cat = build_catalog("android-xml", tmp_path, "values-{locale}/strings.xml", "en")
    new = "{n, plural, one {# a} few {# b} many {# c} other {# d}}"
    cat.save("pl", "", {"p": new})
    assert 'tools:ignore="X"' in cat.path_for("pl").read_text(encoding="utf-8")
    assert cat.load("pl", "") == {"p": new}
