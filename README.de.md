# llm-localizator

[English](README.md) · **Deutsch** · [Français](README.fr.md) · [Polski](README.pl.md) · [العربية](README.ar.md)

<!-- mcp-name: io.github.wwylon/llm-localizator -->

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/wwylon/llm-localizator/blob/main/LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
[![PyPI: llm_localizator](https://img.shields.io/pypi/v/llm_localizator.svg)](https://pypi.org/project/llm_localizator/)

**Deine App in jeder Sprache. Geprüft, bevor sie ausgeliefert wird.**

llm-localizator findet UI-Texte, die dein Code nicht übersetzt, übersetzt sie auf deiner eigenen GPU
(oder mit Claude, GPT oder DeepSeek über deinen eigenen Schlüssel) und blockiert kaputte Platzhalter und
Plurale in der CI. Dein Coding-Agent erledigt den größten Teil über MCP; du gibst in der lokalen Prüfoberfläche frei.

Hartcodierte Texte rutschen an Reviews vorbei, eine einfache LLM-Übersetzung zerstört `{placeholders}` und
ICU-Plurale, und ein längeres deutsches Label zeigt sich erst abgeschnitten in der Produktion. llm-localizator
listet den ersten Fall auf, blockiert den zweiten in der CI ganz ohne Modell und markiert den dritten anhand
von Screenshots (als Hinweis).

```bash
pip install llm_localizator
llm-localizator init && llm-localizator translate --locales de && llm-localizator web
```

Der erste Erfolg auf drei Wegen (dahinter stehen dieselben Operationen):

```text
CLI  llm-localizator agent-hardcoded   # list UI text that never went through t()
MCP  llm-localizator mcp               # the same operations as tools for Cursor or Claude Code
Web  llm-localizator web               # review UI on http://127.0.0.1:8770, no account, no upload
```

Website: [llm-localizator.dev](https://llm-localizator.dev/de/). Auf PyPI heißt das Paket `llm_localizator`
(nicht verwandt mit `llm-localize` auf PyPI). Befehl: `llm-localizator`. Wenn dir das Zeit spart, hilft ein ⭐ anderen, es zu finden.

![llm-localizator demo](https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/demo.gif)

Deine Kataloge, dein Glossar und deine Kontextnotizen bleiben in deinem Repository. llm-localizator liest sie
und schreibt Übersetzungen über die Pfade zurück, die du konfigurierst. Keine SaaS-Gebühren pro Platz oder pro Wort.

<p align="center">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-review.png" width="400" alt="Review UI">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-hardcoded.png" width="400" alt="Hardcoded findings">
</p>
<p align="center">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-screens.png" width="400" alt="Screenshot of a page with every string boxed and listed">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-engine.png" width="400" alt="Engine picker">
</p>

## Warum

- **Ein Finder für hartcodierte Texte, der sich selbst misst.** `agent-hardcoded` listet UI-Texte, die nie einen
  Übersetzungsaufruf durchlaufen haben, mit hoher, mittlerer oder niedriger Konfidenz pro Treffer. Er wird an
  unabhängigen Open-Source-Projekten gemessen, die nie zum Abstimmen benutzt wurden, und blind gelabelt.
  Auf den sieben neuesten Held-out-Runden (136 Projekte, 2026-11) lag die **Makro-Precision bei 0,74** —
  abgestimmt auf eine saubere Arbeitsliste statt auf verrauschte Fehlalarme — und der Makro-Recall bei 0,59
  (etwa drei von fünf gelabelten Strings werden gefunden; rechne mit Lücken und nutze die Stufen).
  JavaScript, TSX, HTML, Vue, Svelte, Astro, ERB, XML-UI-Dateien und Godot-Szenen sind auf der
  **unterstützten** Stufe; 40 Sprachen und Formate werden insgesamt gescannt. Stufen, Zahlen und bekannte
  Lücken: [docs/scanners.md](docs/scanners.md). `explain-scan FILE:LINE` erklärt, warum eine Zeile gemeldet
  wurde oder nicht.

  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/scanner-accuracy.svg" width="640" alt="Scanner precision and recall on the seven latest held-out rounds: precision 0.65, 0.70, 0.75, 0.80, 0.84, 0.79 and 0.77, recall 0.59, 0.67, 0.59, 0.68, 0.47, 0.51 and 0.61">
- **Ein lokales Lokalisierungsstudio, kein Diff-Viewer.** Locales nebeneinander, Rollen, Zuweisungen pro Locale,
  Aufgaben mit Fälligkeitsdaten, Veröffentlichung nur nach Freigabe, Übersetzungsspeicher, Glossarpflege,
  Verlauf und Rückübersetzungs-Scores — auf Loopback, ohne Konto, ohne Upload. Änderungen werden in deine
  18 nativen Katalogformate zurückgeschrieben.
- **Ein Screenshot jedes Strings, in jeder Sprache.** `capture-screens` gibt jedem String in der Testsprache
  en-XX eine unsichtbare ID, öffnet deine Seiten im Browser und umrandet jeden String an der Stelle, an der er
  erscheint, pro Sprache. Es markiert Übersetzungen, die nicht passen (abgeschnitten, herausragend, stärker
  umbrochen als Englisch). Läufe lassen sich auf einzelne Seiten beschränken, anhalten, fortsetzen oder nur
  für neue Strings auffrischen. Reviewer sehen die Rahmen im Editor und in einer Galerie; externe Übersetzer
  bekommen sie im Export-ZIP mit einem Offline-Viewer: [docs/cli.md](docs/cli.md#capture-screens).
- **Wähle die Engine, die zu Budget und Hardware passt.** Claude Haiku 5.5 führt jede Rolle ohne GPU aus, für
  etwa $0.12 pro Locale-Durchlauf mit 2.300 Keys; DeepSeek und OpenAI sind ebenfalls eingebaut; lokale
  Ollama-Profile sind für GPUs mit 4, 8 und 16 GB ausgelegt und kosten nichts. `llm-localizator engine recommend`
  wählt anhand deiner API-Keys und deiner GPU eine aus.
- **Für Automatisierung gebaut.** Jeder Befehl läuft über die CLI oder die Web-Oberfläche. Lange
  Übersetzungsläufe können über [tqdaemon](#empfohlen-lange-jobs-mit-tqdaemon) laufen; `check-keys` und
  `validate` sichern die CI ganz ohne Modell ab, und `agent-backlog` plus ein MCP-Server liefern Coding-Agents
  einsatzfertige Aufgaben.

## Schnellstart

```bash
pip install llm_localizator
cd your-project
llm-localizator engine recommend     # which engine fits this machine
llm-localizator init                 # write .llm-localize.toml
llm-localizator translate            # translate missing and stale keys
llm-localizator validate             # placeholders, plurals, glossary (no model)
llm-localizator web                  # review UI on http://127.0.0.1:8770
```

Du weißt nicht, was als Nächstes zu tun ist? `llm-localizator guide` zeigt eine Checkliste und den nächsten
Befehl. Details: [docs/getting-started.md](docs/getting-started.md). Die mitgelieferte Demo ohne Anbindung
deines eigenen Repos ausprobieren: `llm-localizator demo` (oder `demo --web`). Testdaten:
[`examples/demo-app/`](examples/demo-app/).
Lokal ist nichts zu installieren: [Quickstart in Colab öffnen](https://colab.research.google.com/github/wwylon/llm-localizator/blob/main/examples/colab/quickstart.ipynb)
(läuft in deiner eigenen Google-Sitzung).

CI: wiederverwendbare Action und Pre-Commit-Hooks — [docs/ci.md](docs/ci.md). Bei einem unsauberen
Arbeitsbaum beschränken `agent-hardcoded --changed-only` / `validate --changed-only` die Arbeit auf per Git
geänderte Dateien.

### Deinen Coding-Agent fragen

Die meiste CLI musst du selbst nicht bedienen. Nach der Installation fügst du dies in deinem Editor dem Agent ein:

> Installiere llm-localizator für dieses Projekt (`pip install llm_localizator`).
> Führe `llm-localizator skill install` aus (mit meiner Zustimmung) und folge danach
> `llm-localizator help agent`. Optional kannst du vorher `llm-localizator demo` ausprobieren.
> Führe `llm-localizator guide` aus und sag mir den nächsten Schritt. Frag mich, bevor du
> Dateien änderst, Laufzeiten installierst, Server startest oder eine Cloud-Engine nutzt.
> Für MCP: `llm-localizator mcp` (siehe docs/agents.md).

Anleitungen: [für Menschen](docs/operator-guide.md) · [für Agents](docs/agents.md) ·
[für Coding-Agents (Website)](https://llm-localizator.dev/for-coding-agents/).

Lokale Engines brauchen [Ollama](https://ollama.com): installiere es, starte `ollama serve` und führe dann
`ollama pull` für das Modell aus, das die Engine nennt.

### Empfohlen: lange Jobs mit tqdaemon

Ein vollständiger Übersetzungsdurchlauf auf einem lokalen Modell kann Stunden dauern. Wir empfehlen, zum
Ausführen **[tqdaemon](https://tqdaemon.dev/)** zu installieren, unsere kostenlose, MIT-lizenzierte Task-Queue
für Workstations. Er startet jeden Job erst, wenn genug RAM und GPU-Speicher frei sind, sodass ein Durchlauf
nie mit deinen anderen GPU-Aufgaben kollidiert. Läufe laufen weiter, nachdem du das Terminal schließt, und du
kannst sie im Web-Dashboard, mit der `tq`-CLI oder auf der **Queue**-Seite dieser App verfolgen.

```bash
pip install tqdaemon
tq start                             # start the daemon
llm-localizator init --taskqueue     # write the queue blueprints for this project
llm-localizator translate            # now queued; `tq status` to watch
```

**Cloud-Engines und tqdaemon:** Setze den API-Key (zum Beispiel `ANTHROPIC_API_KEY`) global als dauerhafte
Benutzervariable, nicht nur im aktuellen Terminal. Eingereihte Jobs erben die Umgebung des tqdaemon-Prozesses;
nach dem Setzen oder Ändern des Keys startest du ihn deshalb in einem neuen Terminal neu (`tq restart`; der
Befehl bricht ab, solange Tasks laufen). [So setzt du einen Key](docs/configuration.md#setting-an-api-key).

tqdaemon ist optional: ohne ihn läuft jeder Befehl im Vordergrund. Er reiht auch andere schwere Jobs auf deinem
Rechner ein, etwa Training, Batch-Skripte oder KI-Agents. Details zur Einrichtung:
[docs/taskqueue-integration.md](docs/taskqueue-integration.md) ·
[GitHub](https://github.com/wwylon/tqdaemon) · [PyPI](https://pypi.org/project/tqdaemon/).

## GitHub Action

Prüfe Übersetzungen bei jedem Pull Request, ohne Modellaufrufe. In `.github/workflows/translations.yml`:

```yaml
name: translations
on: [pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: wwylon/llm-localizator@v0.6.7
```

Das Repository braucht eine `.llm-localize.toml` (`llm-localizator init`). Der Job schlägt bei Katalogfehlern und
Warnungen fehl; fest eingetragene Texte werden nur gemeldet, solange du nicht `fail-on-hardcoded` setzt.
Eingaben: [docs/ci.md](docs/ci.md).

## Engines

| Engine | Läuft auf | Status | Hinweise |
|--------|-----------|--------|----------|
| `local-8gb` | Ollama, ~6 GB VRAM | Gebenchmarkt | aya-expanse:8b; höchste Werte für die meisten Locales; **nicht-kommerzielle Lizenz** |
| `local-4gb` | Ollama, 4 GB GPU | Gebenchmarkt | translategemma:4b; stark für FR, AR, TH, VI |
| `local-16gb` | Ollama, ~10 GB VRAM | Vorschau | aya übersetzt (**nicht-kommerzielle Lizenz**); qwen2.5:14b bewertet und verbessert sich |
| `hybrid-local-haiku` | Ollama + Cloud | Vorschau | aya übersetzt (**nicht-kommerzielle Lizenz**); Haiku bewertet |
| `claude-haiku` | Cloud, keine GPU | Cloud (BYOK) | ~$0.12 pro Locale-Durchlauf mit 2.300 Keys |
| `deepseek` | Cloud, keine GPU | Vorschau | Starke BT-Werte in einem Polnisch-Smoke-Test |
| `openai` | Cloud, keine GPU | Vorschau | Auf dieser Pipeline noch nicht benchmarkt |

`aya-expanse:8b` ist unter CC-BY-NC 4.0 lizenziert: Verwende es nicht für kommerzielle Produkte ohne Erlaubnis
von Cohere. Prüfe die Lizenz jedes Modells, das du wählst.

`llm-localizator engine list` zeigt den Evidenzstatus jeder Engine und ob dieser Rechner sie ausführen kann.
Cloud-Engines schalten die Cloud nie von selbst ein: sie brauchen `[privacy] allow_cloud = true` und ein
monatliches Budget. Siehe [docs/providers.md](docs/providers.md).

## Formate

JSON (verschachtelt und flach: i18next, next-intl, react-intl, vue-i18n), YAML (Rails), gettext `.po`,
Flutter `.arb`, Android-XML, iOS `.strings` / `.stringsdict` / `.xcstrings`, XLIFF, `.resx`,
Java `.properties`, Qt `.ts`, Laravel- und PHP-Arrays, go-i18n, Chrome-Extension-Messages und CSV.
ICU ist das Austauschmodell, daher sehen Validierung und Prompts unabhängig von der Datei auf dem Datenträger
immer dieselbe Form: [docs/catalog-adapters.md](docs/catalog-adapters.md).

## Als Nächstes

Verfolgt auf der [öffentlichen Roadmap](https://llm-localizator.dev/roadmap/). Highlights:

| Priorität | Punkt |
|-----------|-------|
| Ausgeliefert (Verteilung) | GitHub Action (`.github/actions/check`), Pre-Commit-Hooks, `llms-full.txt`, `--changed-only` / `--paths`, `demo`-CLI |
| Verteilung | MCP-Verzeichniseinträge |
| Produkt | LSP-Diagnosen (SARIF-Ausgabe ist bereits ausgeliefert), ungenutzte-Keys-`gc`, unterstütztes Extrahieren (nur vorgeschlagener Patch — kein stilles Umschreiben des Quelltexts), Overlay-Feinschliff, Kontext-Sammler (Screenshots und Kontext auf dem Bildschirm sind ausgeliefert; Nutzung im Prompt hinter einem Bakeoff), docs/MDX-Adapter, Stylebook-Klarheit, QE-Triage-UX, eigenständige Binaries |
| Auslieferung | Lokaler OTA-Bundle-Compiler für *deinen* S3/R2/Pages (kein gehostetes CDN); Figma-Sync bleibt geparkt |
| Später | Plattformübergreifende Key-Verknüpfung, Branch-Isolation, Locale-Format-Lint, RTL/BiDi-Leitplanken, Formalitätsvarianten |

## Dokumentation

| Zielgruppe | Doku |
|------------|------|
| **Für Menschen** (Entscheidungen, Review, CI) | [docs/operator-guide.md](docs/operator-guide.md) · `llm-localizator help human` |
| **Für Agents** (Regeln, Rezepte, MCP) | [docs/agents.md](docs/agents.md) · `llm-localizator help agent` |
| Erstes Projekt, Schritt für Schritt | [docs/getting-started.md](docs/getting-started.md) |

| Thema | Doku |
|-------|------|
| Die Begriffe der Doku | [docs/concepts.md](docs/concepts.md) |
| Projekt mit bestehenden Übersetzungen | [docs/existing-project.md](docs/existing-project.md) |
| Etwas ist schiefgelaufen | [docs/troubleshooting.md](docs/troubleshooting.md) |
| Cloud-Kosten und Budget | [docs/cost-and-budget.md](docs/cost-and-budget.md) |
| Exit-Codes (Skripte und CI) | [docs/exit-codes.md](docs/exit-codes.md) |
| Agent-Vertrag (JSON, sichere Befehle) | [docs/agent-contract.md](docs/agent-contract.md) |
| Jeder Befehl und jedes Flag | [docs/cli.md](docs/cli.md) |
| Referenz zu `.llm-localize.toml` | [docs/configuration.md](docs/configuration.md) |
| Scanner für hartcodierte Texte | [docs/scanners.md](docs/scanners.md) |
| Screenshots pro String und Layout-Prüfungen | [docs/cli.md#capture-screens](docs/cli.md#capture-screens) |
| Was jede Validierungsregel prüft | [docs/validation-rules.md](docs/validation-rules.md) |
| Katalogformate und Plural-Brücken | [docs/catalog-adapters.md](docs/catalog-adapters.md) |
| Anbieter und Engines | [docs/providers.md](docs/providers.md) |
| Die Web-Oberfläche | [docs/web.md](docs/web.md) |
| Projekte sichern oder auf einen anderen Rechner verschieben (`pack` / `unpack`) | [docs/moving-projects.md](docs/moving-projects.md) |
| Ohne Projekt testen: `llm-localizator demo --web` | [docs/getting-started.md](docs/getting-started.md#try-the-demo-first) |
| CI-Integration | [docs/ci.md](docs/ci.md) |
| VS-Code-Erweiterung und n8n-Node (Entwürfe) | [docs/integrations.md](docs/integrations.md) |
| Browser-Runtime für einfache JS-Apps | [docs/web-runtime.md](docs/web-runtime.md) |
| Queue-Integration (tqdaemon) | [docs/taskqueue-integration.md](docs/taskqueue-integration.md) |
| Modelle auswählen und vergleichen | [docs/model-evaluation.md](docs/model-evaluation.md) |
| Designentscheidungen | [docs/decisions/](docs/decisions/README.md) |

## Transparenz

- Keine Telemetrie, kein Phone-Home. `validate`, `scan`, `status`, `check-keys` und `agent-hardcoded`
  sind lokale Berechnungen ohne Netzwerkzugriff.
- Text verlässt deinen Rechner nur, wenn du eine Cloud-Engine wählst und sie mit `[privacy] allow_cloud = true`
  und einem Budget aktivierst. API-Keys werden aus der Umgebung gelesen.
- Der Review-Server bindet an `127.0.0.1` und braucht für jeden Schreibvorgang ein Token pro Sitzung.
  Siehe [SECURITY.md](SECURITY.md).

## Mitwirken

Issues und Pull Requests sind willkommen: [CONTRIBUTING.md](CONTRIBUTING.md). Der Standard-Testlauf ist
hermetisch (kein Modell, keine GPU, kein Netzwerk): `uv run pytest`.

## Lizenz

[MIT](LICENSE)

## Prüfen

```bash
uv run pytest
```
