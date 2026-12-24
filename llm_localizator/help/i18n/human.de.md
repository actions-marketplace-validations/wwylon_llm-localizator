# llm-localizator — Leitfaden für Menschen

Dieser Leitfaden richtet sich an die Person, die für die Lokalisierung einer App verantwortlich
ist: was zu entscheiden ist, was ausgeführt wird und wie man die Ergebnisse liest. Agenten
folgen ihren eigenen Regeln in `llm-localizator help agent`. Diese Datei zeigen Sie jederzeit
mit `llm-localizator help human` an.

## Bitten Sie Ihren Coding-Agenten

Sie müssen nicht jeden Befehl selbst ausführen. Installieren Sie das Tool einmal und bitten
Sie dann den Agenten in Ihrem Editor (Cursor, Claude Code, Copilot, …), die Anbindung und
die Prüfungen zu übernehmen. Fügen Sie etwa Folgendes ein:

> llm-localizator is already installed for this project. Run
> `llm-localizator help agent` and follow that guide, then run
> `llm-localizator guide` and tell me the next step. Ask me before changing
> files, installing runtimes, starting servers, or using a cloud engine.

Probieren Sie das Tool aus, bevor Sie Ihre App anbinden: `llm-localizator demo` (Schnelltests)
oder `llm-localizator demo --web` (Review-Oberfläche mit eingebauter Demo samt Screenshots).

Der Agenten-Leitfaden weist den Agenten an, zu fragen, bevor er Ihre App anfasst. Sie
entscheiden weiterhin über die Sprachen, das Glossar, wer die Texte schreibt (`approach`)
und was ausgeliefert wird.

Optional: `llm-localizator skill install` (mit Ihrer Zustimmung) legt kurze Aufgaben-Skills im
Repository ab, damit der Agent beim nächsten Mal das richtige Rezept wählt.

## 1. Wählen Sie, wie lokalisiert wird

Führen Sie `llm-localizator guide <project>` aus (oder öffnen Sie `llm-localizator web`). Die
ersten Fragen lauten, welche Sprachen Sie möchten und wer die Übersetzungen schreibt.
`llm-localizator approach <project>` zeigt die Optionen mit einer Empfehlung für Ihren
Rechner; `--set <id>` speichert Ihre Wahl.

| Vorgehen | Wählen Sie es, wenn | Kosten |
|---|---|---|
| `local`: lokales Modell, in der Warteschlange | Private Texte, kein Budget, eine GPU vorhanden. | kostenlos; langsam (Minuten bis Stunden) |
| `cloud`: Cloud-Modell mit Ausgabenlimit | Keine GPU, viele Texte oder eine Frist; der Text darf den Rechner verlassen. | kostenpflichtig; schnell |
| `agent`: Ihr Coding-Agent schreibt sie | Wenige Texte, ein Agent arbeitet bereits im Repository, kein lokales Modell. | die Tokens des Agenten; keine Modelleinrichtung |
| `human`: menschliche Übersetzer | Rechts-, Marketing- oder Markentexte oder eine Sprache, die Sie nicht prüfen können. | deren Zeit |
| `hybrid`: maschineller Entwurf, menschliche Prüfung | Sprachen, die Nutzer sehen: Entwürfe sind schnell, die Prüfung findet Ein-Wort-Fehler. | gemischt |

`hybrid` ist die sichere Wahl für alles, was Nutzer lesen. Maschinelle Bewertungen finden
nicht jeden Ein-Wort-Fehler (Abschnitt 6).

## 2. Entscheidungen, die nur Sie treffen

- **Welche Sprachen Sie ausliefern** (`[locales] targets`) und welche **eingefroren** sind: nur
  zur Layoutprüfung behalten, etwa Chinesisch für lange Zeichen oder Arabisch für
  Rechts-nach-links. Standardläufe überspringen eingefrorene Sprachen.
- **Glossarbegriffe**: das freigegebene Wort für jeden Produktbegriff sowie verbotene
  Varianten. `llm-localizator glossary-propose` schlägt Kandidaten vor, und
  `llm-localizator glossary-learn <project> --locale pl` schlägt Regeln aus Korrekturen vor, die
  Menschen und Agenten mehr als einmal gemacht haben (zaoferuj → zapowiedź). Sie bestätigen
  jede einzelne; nichts landet von selbst im Glossar.
- **Zurückgehaltene Entwürfe.** Eine Übersetzung mit einer Bewertung unter
  `[quality] write_floor` oder ein erneuter Lauf, der nicht besser ist als das Vorhandene, wird
  als Entwurf behalten und nicht geschrieben. Prüfen Sie Entwürfe im Web-Editor
  (`llm-localizator draft list`) und nehmen Sie sie an oder lehnen Sie sie ab.
- **Prüfung** kurzer Beschriftungen und Schaltflächen in jeder ausgelieferten Sprache.
- **Ob ein Agent ein App-Repository bearbeiten**, die Laufzeit installieren oder den Server
  Ihrer App für einen Crawl starten darf. Agenten sollen Sie vorher fragen.
- **Modellwechsel** erfolgen nur nach einem Modellvergleich (`llm-localizator bakeoff`, ADR-12).

## 3. Der Ablauf

```bash
llm-localizator demo                              # optional: try the bundled fixture first
llm-localizator init                              # detect the catalogues, write .llm-localize.toml
llm-localizator approach <project> --set hybrid   # who writes the translations
llm-localizator runtime install <project>         # plain JS apps: the shipped i18n.js ([web] runtime_path)
# wire the UI: i18n.t('key') / data-i18n (agents follow `help agent` section 3)
llm-localizator check-keys <project>              # every used key exists; en-XX current
llm-localizator check-roundtrip <project>         # saving keeps everything in your message files
llm-localizator translate <project>               # queued (tqdaemon); `tq status` to watch
llm-localizator validate <project>                # catalogue checks
llm-localizator validate <project> --changed-only # after a PR: only namespaces touching git changes
llm-localizator agent-hardcoded <project> --changed-only
llm-localizator hardcoded-hunt <project> --serve  # en-XX crawl: what is still English on screen
llm-localizator capture-screens <project> start --mode new --serve  # screenshot every string; layout per language
llm-localizator web                               # review and fix in the editor
llm-localizator cycle <project>                   # all of the checks above in one report
llm-localizator review-risk <project> --locale pl # the translations to read first
```

`llm-localizator guide` nennt immer den nächsten Schritt und passt ihn an Ihr Vorgehen an.

**Vor und nach einem großen Lauf.** `preview <project>` zeigt, welche Texte übersetzt würden, warum und was es höchstens
kostet; `translate <project> --preview ID` übersetzt danach genau diese. `undo <project> --run last` zeigt, was der letzte Lauf
geändert hat, und `--confirm` holt die alten Texte zurück. Was Menschen später geändert haben, bleibt. Beides gibt es auch in
der Web-App.

## 4. Ergebnisse lesen

**`check-keys`.**
- `missing`: Der Code verwendet einen Schlüssel, der in `en.json` fehlt; die Seite zeigt den rohen Schlüssel.
- `unused`: ein Schlüssel in `en.json`, den nichts verwendet.
- `stale en-XX`: Führen Sie `llm-localizator pseudo <project> --locale en-XX` aus.

**`check-roundtrip`.** Beim Speichern einer Übersetzung müssen Kommentare, Reihenfolge und alle anderen Inhalte Ihrer Sprachdateien erhalten bleiben.
- `loses`: Diese Datei wird nicht geschrieben, bis Sie entscheiden. Andere Dateien funktionieren wie gewohnt. Ändern Sie
  die Datei oder akzeptieren Sie den Verlust mit `[catalog] allow_lossy_writes = true`.
- `info … kept but not translated`: Das Format enthält Regeln, die das Werkzeug nicht übersetzen kann; sie bleiben unverändert.
- `plural` (Tschechisch, Slowakisch): Eine ältere Version hat die falsche Pluralform gespeichert. Übersetzen Sie diese Texte neu.

**`validate`.** Fehler blockieren die Auslieferung; Warnungen sind einen Blick wert.

| Code | Schwere | Bedeutung |
|---|---|---|
| V01 | Fehler | Schlüssel fehlt in einer Sprache (bei eingefrorenen Sprachen erwartet) |
| V03 | Fehler | Pluralformen der Sprache fehlen (Polnisch braucht one, few, many, other) |
| V04 | Fehler | eine verbotene Glossar-Variante wurde verwendet, oder einer ganzen Beschriftung fehlt ihr freigegebenes Wort |
| V13 | Warnung | in einem Satz fehlt ein freigegebener Glossarbegriff |
| V43 | Fehler | die Übersetzung steht in Anführungszeichen |
| V46 | Fehler | eine kurze Beschriftung bekam einen langen Satz zurück (das Modell gab seine Anweisungen wieder) |
| V47 | Fehler | die ICU-Struktur hat sich geändert (aus `select` wurde `plural`, oder ein Zweig fehlt) |
| V48 | Warnung | ein Glossarbegriff wird in der App auf mehrere Arten übersetzt |
| V49 | Fehler | die Beschreibung der App ist in die Übersetzung geraten |
| V50 | Fehler | Auszeichnung, die die Quelle nicht hat (`**`, Backticks), oder Text außerhalb einer ICU-Nachricht |
| V51 | Fehler | ein führendes Symbol (`~`, `≈`, `<`) wurde weggelassen oder ausgeschrieben |

**Screenshots** (Läufe → Screenshots oder `capture-screens <project>`): jeder Text mit einem Rahmen auf der Seite, auf der er verwendet wird, in jeder Sprache. Öffnen Sie einen Screenshot, um alle seine Texte zu sehen; rote Rahmen sind Übersetzungen, die nicht passen (abgeschnitten, ragen heraus, mehr Zeilen als Englisch). Probleme, die schon im Englischen bestehen, sind Designfragen, keine Übersetzungsfehler. Der Status nennt den Befehl `improve --keys` für die zu kürzenden Texte. Im Editor zeigt *Wo dieser Text verwendet wird* dieselben Rahmen. Klicken Sie auf einen Rahmen oder Text im Screenshot, um die Übersetzung direkt dort zu korrigieren; *Neu erstellen* nimmt die Seite erneut auf (sofort oder nach der laufenden Aufnahme), und *Titel und Beschreibung hinzufügen* benennt den Bildschirm für alle.

**Lokalisierungsmodus** (reine JavaScript-Apps mit der mitgelieferten Runtime, auf localhost): Drücken Sie *Strg+Umschalt+L* oder klicken Sie auf die runde Schaltfläche *Aa* in Ihrer laufenden App, einmal auf *Verbinden*, dann auf einen beliebigen Text, um ihn direkt zu korrigieren (Enter speichert). Wählen Sie *Auf dem anderen Bildschirm*, um ihn im Editor auf einem zweiten Monitor mit aktiviertem *App folgen* zu öffnen. Eine orange Unterstreichung bedeutet: Die Korrektur ist gespeichert, aber die App liefert noch eine ältere Kopie aus (ein installiertes Paket oder ein Build); sie wird grün, sobald die App sie zeigt. Einrichtung: `docs/web-runtime.md`.

**QA-Crawl-Bericht** (`~/.llm_localize/data/<name>/qa/<ts>/index.md`):
- **Reste**: Text, der unter en-XX noch englisch ist. Als *dynamic* markierte Zeilen stehen
  nicht im Quellcode; sie kommen vom Server oder einer API oder sind Nutzerdaten.
- **Layout**, pro arabischer und chinesischer Seite:
  - Textrichtung;
  - abgeschnittener oder aus dem Bildschirm ragender Text;
  - ein Screenshot der ganzen Seite. Sehen Sie ihn sich an: Text mit gemischter Richtung
    wird nicht automatisch gemessen.

Um den Crawl einzurichten, beschreiben Sie Ihre App einmal in `[qa]`
(`docs/configuration.md#qa`): Basis-URL, Seiten, wie eine Seite die Sprache wechselt und der
Befehl, der sie startet.

### Prüfen in einer Tabelle

```bash
llm-localizator review-risk <project> --locale pl --format csv   # save the output as review.csv
# fill the decision column: keep, suggestion (take the judge's), or your own text
llm-localizator import-review <project> review.csv --locale pl --dry-run
llm-localizator import-review <project> review.csv --locale pl
```

Jede Zeile durchläuft dieselben Prüfungen wie `set` und wird als menschliche Bearbeitung
gekennzeichnet.

### Bevor Sie eine Sprache ausliefern

- [ ] Glossar bestätigt: Produktbegriffe freigegeben, Vorschläge von `glossary-learn` entschieden.
- [ ] `llm-localizator review-risk <project> --locale pl`: jede Zeile mit hohem Risiko gelesen.
- [ ] `llm-localizator cycle <project>` meldet keine Validierungsfehler für die Sprache.
- [ ] Kurze Beschriftungen und Schaltflächen von jemandem gelesen, der die Sprache spricht (Abschnitt 6).
- [ ] Der en-XX-Crawl zeigt kein Englisch außer Namen, Daten und Einheiten.
- [ ] Layout auf der Seite Screenshots geprüft (*Nur mit Layoutproblemen*), für jede ausgelieferte Sprache.
- [ ] Die CI-Befehle aus Abschnitt 5 laufen durch.

## 5. In der CI halten

**Wiederverwendbare GitHub Action** (ohne LLM) — pinnen Sie ein Release-Tag:

```yaml
- uses: actions/checkout@v4
- uses: wwylon/llm-localizator/.github/actions/check@v0.6.14
  with:
    # fail-on-hardcoded: "true"
    # hardcoded-args: "--changed-only --format json"
```

**pre-commit** (`.pre-commit-hooks.yaml` im Wurzelverzeichnis des llm-localizator-Repositorys):

```yaml
repos:
  - repo: https://github.com/wwylon/llm-localizator
    rev: v0.6.14
    hooks:
      - id: llm-localizator-validate
      # - id: llm-localizator-hardcoded   # --changed-only; needs git
      # - id: llm-localizator-doctor
```

Oder nehmen Sie diese Befehle in die Tests der App auf. Jeder endet bei einem Problem mit
einem Code ungleich null:

```bash
llm-localizator validate <project>        # 1 = errors, 2 = warnings only (--strict: warnings fail too)
llm-localizator validate <project> --changed-only   # only namespaces touching git changes
llm-localizator agent-hardcoded <project> --changed-only --format json
llm-localizator runtime check <project>   # the shipped i18n.js is current and unedited
llm-localizator check-keys <project>      # no missing keys, en-XX not stale
llm-localizator check-roundtrip <project> # 1 = saving would lose something in a message file
```

Alle Eingaben und zweispurige Abläufe: `docs/ci.md`. Ein CI-Schritt, der Warnungen dulden
soll, wertet den Exit-Code 2 als Erfolg.

In der Web-Oberfläche finden Sie dieselben Optionen unter Ops → validate / scan /
agent-hardcoded (**Changed only**, **Since**, **Paths**) und unter Hardcoded strings
(**Changed files only**).

## 6. Bekannte Fallen

- **Ein-Wort-Fehler bestehen die Bewertung.** „Zmniejsz“ („verkleinern“) für „groß machen“
  und „Zrzutka“ (eine Geldsammlung) für „Verwerfen“ wurden beide hoch bewertet. Lesen Sie
  kurze Beschriftungen selbst.
- **Veraltetes en-XX** lässt Schlüssel fest eingetragen aussehen. Erzeugen Sie es neu, wenn
  `en.json` wächst.
- **Eingefrorene Sprachen** zeigen viele V01-Fehler „missing“. Das ist erwartet; sie dienen
  der Layoutprüfung.
- **Servertexte stehen nicht in Ihren Katalogen.** API-Meldungen erscheinen im Crawl-Bericht
  als *dynamic* und erfordern eine Änderung auf dem Server.
- **„… is not written: saving would lose …“** Ein Lauf überspringt diese Datei und endet mit Exit-Code 1; die anderen
  Dateien werden geschrieben. Siehe `check-roundtrip` in Abschnitt 4.
- **Das Cloud-Budget ist während eines Laufs aufgebraucht.** Fertige Texte sind gespeichert; der Rest wartet auf den nächsten Lauf.

## 7. Wo was liegt

- Einstellungen: `.llm-localize.toml` im App-Repository. Die Referenz ist
  `docs/configuration.md`.
- Zustand, Bewertungen, Verlauf und Berichte liegen unter `~/.llm_localize/data/<name>/`.
  In das App-Repository wird nur in die Kataloge geschrieben und, falls Sie es installieren,
  `i18n.js`.
- Projekte auf einen anderen Computer umziehen: `llm-localizator pack`, dort
  `unpack`. Siehe `docs/moving-projects.md`.
