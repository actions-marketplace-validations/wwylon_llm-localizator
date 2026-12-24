<p align="center"><img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/logo-512.png" width="96" alt="llm_localizator logo"></p>

# llm-localizator

<!-- mcp-name: io.github.wwylon/llm-localizator -->

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/wwylon/llm-localizator/blob/main/LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
[![PyPI: llm_localizator](https://img.shields.io/pypi/v/llm_localizator.svg)](https://pypi.org/project/llm_localizator/)
[![wwylon/llm-localizator MCP server](https://glama.ai/mcp/servers/wwylon/llm-localizator/badges/score.svg)](https://glama.ai/mcp/servers/wwylon/llm-localizator)

**Find every untranslated text in your code. Draft it with the right model. A human approves before it ships.**

llm-localizator finds the UI text your code forgot to send through translation, drafts translations
with the model that fits each kind of text (a cloud model such as Claude, GPT or DeepSeek, or a local
one), and gives translators and reviewers one place to fix and approve them. CI blocks broken
placeholders and plurals with no model at all.

Machine translation is a draft, not a finished text. Short UI labels often come out fine; marketing
and legal text usually need a better model, a few rounds and a native speaker's pass. The tool is
built for that loop: compare models on your own text, see the cost first, edit, approve.

Three problems it solves:
- **Hardcoded strings slip past review.** `agent-hardcoded` lists them, with a confidence per hit.
- **A plain LLM translation breaks `{placeholders}` and ICU plurals.** `validate` blocks that in CI.
- **A longer German label only shows up cut off in production.** `capture-screens` flags it from
  screenshots (advisory).

```bash
pip install llm_localizator
llm-localizator init && llm-localizator translate --locales de && llm-localizator web
```

The first win, three ways (same operations behind each):

```text
CLI  llm-localizator agent-hardcoded   # list UI text that never went through t()
MCP  llm-localizator mcp               # the same operations as tools for Cursor or Claude Code
Web  llm-localizator web               # review UI on http://127.0.0.1:8770, no account, no upload
```

Site: [llm-localizator.dev](https://llm-localizator.dev/). On PyPI the package is `llm_localizator`
(not related to `llm-localize` on PyPI). Command: `llm-localizator`. If it saves you time, a ⭐ helps others find it.

![llm-localizator demo](https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/demo.gif)

Your catalogues, glossary and context notes stay in your repository; llm-localizator reads them and
writes translations back through the paths you configure. No per-seat or per-word SaaS fees.

<p align="center">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-review.png" width="400" alt="Review UI">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-hardcoded.png" width="400" alt="Hardcoded findings">
</p>
<p align="center">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-screens.png" width="400" alt="Screenshot of a page with every string boxed and listed">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-engine.png" width="400" alt="Engine picker">
</p>

## Why

- **A hardcoded-string finder that measures itself.** `agent-hardcoded` lists UI text that never
  went through a translation call, with high, medium or low confidence per hit. It is
  benchmarked on held-out open-source projects that were never used to tune it, labelled blind.
  On the seven latest held-out rounds (136 projects, 2026-11) **macro precision was 0.74** —
  tuned for a clean worklist rather than noisy false positives — and macro recall 0.59
  (about three in five labelled strings found; expect misses, use tiers). JavaScript, TSX, HTML,
  Vue, Svelte, Astro, ERB, XML UI files and Godot scenes are at the **supported** tier; 40
  languages and formats are scanned in all. Tiers, numbers and known gaps:
  [docs/scanners.md](docs/scanners.md). `explain-scan FILE:LINE` says why a line was or was not
  reported.

  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/scanner-accuracy.svg" width="640" alt="Scanner precision and recall on the seven latest held-out rounds: precision 0.65, 0.70, 0.75, 0.80, 0.84, 0.79 and 0.77, recall 0.59, 0.67, 0.59, 0.68, 0.47, 0.51 and 0.61">
- **A workbench for human translators and reviewers.** Side-by-side locales, roles, per-locale
  assignments, tasks with due dates, approve-only publishing, translation memory, glossary
  editing, history and back-translation scores — on loopback, no account, no upload. Outside
  translators get an XLIFF export or a self-contained review page (`export --format review-html`),
  and their work imports back. Edits
  write back to your 18 native catalogue formats.
- **A screenshot of every string, in every language.** `capture-screens` gives each string an
  invisible id in the en-XX test language, opens your pages in a browser and boxes each string
  where it appears, per language. It flags translations that do not fit (cut off, sticking out,
  wrapping more than English). Runs can be limited to some pages, stopped, resumed, or refreshed
  only for new strings. Reviewers see the boxes in the editor and a gallery; outside translators
  get them in the export zip with an offline viewer: [docs/cli.md](docs/cli.md#capture-screens).
- **The right model for the job, local or cloud.** No single model translates everything well, and
  a small local model can produce fluent but wrong text. Set a model per language, compare models
  on your own strings with `bakeoff` (validator results and a quality score side by side), and get
  a cost quote before a run (`estimate-cost`). Claude, OpenAI and DeepSeek are built in; local
  Ollama models remain an option when text must not leave the machine. `llm-localizator engine
  recommend` suggests a starting point from your API keys and GPU.
- **Built for automation.** Every command runs from the CLI or the web UI. Long translation
  runs can go through [tqdaemon](#recommended-run-long-jobs-with-tqdaemon), `check-keys` and
  `validate` gate CI with no model, and `agent-backlog` plus an MCP server give coding agents
  paste-ready work.

## Quick start

```bash
pip install llm_localizator
cd your-project
llm-localizator engine recommend     # which engine fits this machine
llm-localizator init                 # write .llm-localize.toml
llm-localizator translate            # translate missing and stale keys
llm-localizator validate             # placeholders, plurals, glossary (no model)
llm-localizator web                  # review UI on http://127.0.0.1:8770
```

Not sure what to do next? `llm-localizator guide` prints a checklist and the next command.
Details: [docs/getting-started.md](docs/getting-started.md). Try the bundled demo without
wiring your own repo: `llm-localizator demo` (or `demo --web`). Fixture:
[`examples/demo-app/`](examples/demo-app/).
Nothing to install locally: [open the quickstart in Colab](https://colab.research.google.com/github/wwylon/llm-localizator/blob/main/examples/colab/quickstart.ipynb)
(runs in your own Google session).

CI: reusable Action and pre-commit hooks — [docs/ci.md](docs/ci.md). On a dirty tree,
`agent-hardcoded --changed-only` / `validate --changed-only` limit work to git-changed files.

### Ask your coding agent

You can skip most of the CLI yourself. After install, paste this to the agent in your editor:

> Install llm-localizator for this project (`pip install llm_localizator`).
> Run `llm-localizator skill install` (with my OK), then follow
> `llm-localizator help agent`. Optionally try `llm-localizator demo` first.
> Run `llm-localizator guide` and tell me the next step. Ask me before changing
> files, installing runtimes, starting servers, or using a cloud engine.
> For MCP: `llm-localizator mcp` (see docs/agents.md).

Guides: [for people](docs/operator-guide.md) · [for agents](docs/agents.md) ·
[for coding agents (site)](https://llm-localizator.dev/for-coding-agents/).

Local engines need [Ollama](https://ollama.com): install it, run `ollama serve`, then
`ollama pull` the model the engine names.

### Recommended: run long jobs with tqdaemon

A full translation sweep on a local model can take hours. We recommend installing
**[tqdaemon](https://tqdaemon.dev/)**, our free, MIT-licensed task queue for workstations, to run it.
It starts each job only when there is enough RAM and GPU memory, so a sweep never collides
with your other GPU work. Runs continue after you close the terminal, and you can follow them in
its web dashboard, the `tq` CLI, or this app's **Queue** page.

```bash
pip install tqdaemon
tq start                             # start the daemon
llm-localizator init --taskqueue     # write the queue blueprints for this project
llm-localizator translate            # now queued; `tq status` to watch
```

**Cloud engines and tqdaemon:** set the API key (for example `ANTHROPIC_API_KEY`) globally, as a
permanent user variable, not only in your current terminal. Queued jobs get the environment of the
tqdaemon process, so after setting or changing the key, restart it from a new terminal
(`tq restart`; it refuses while tasks are running).
[How to set a key](docs/configuration.md#setting-an-api-key).

tqdaemon is optional: without it, every command runs in the foreground. It also queues
any other heavy jobs on your machine, such as training, batch scripts, or AI agents.
Setup details: [docs/taskqueue-integration.md](docs/taskqueue-integration.md) ·
[GitHub](https://github.com/wwylon/tqdaemon) · [PyPI](https://pypi.org/project/tqdaemon/).

## GitHub Action

Check translations on every pull request, with no model calls. In `.github/workflows/translations.yml`:

```yaml
name: translations
on: [pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: wwylon/llm-localizator@v0.6.14
```

The repository needs a `.llm-localize.toml` (`llm-localizator init`). The job fails on catalogue errors and
warnings; hardcoded strings are only reported unless you set `fail-on-hardcoded`. Inputs:
[docs/ci.md](docs/ci.md).

## Engines

| Engine | Runs on | Status | Notes |
|--------|---------|--------|-------|
| `local-8gb` | Ollama, ~6 GB VRAM | Benchmarked | aya-expanse:8b; highest scores for most locales; **non-commercial licence** |
| `local-4gb` | Ollama, 4 GB GPU | Benchmarked | translategemma:4b; strong for FR, AR, TH, VI |
| `local-16gb` | Ollama, ~10 GB VRAM | Preview | aya translates (**non-commercial licence**); qwen2.5:14b scores and improves |
| `hybrid-local-haiku` | Ollama + cloud | Preview | aya translates (**non-commercial licence**); Haiku scoring |
| `claude-haiku` | Cloud, no GPU | Cloud (BYOK) | ~$0.12 per 2,300-key locale sweep |
| `deepseek` | Cloud, no GPU | Preview | Strong BT scores in a Polish smoke test |
| `openai` | Cloud, no GPU | Preview | Not benchmarked on this pipeline yet |

`aya-expanse:8b` is licensed CC-BY-NC 4.0: do not use it for commercial products without Cohere's
permission. Check the licence of any model you choose.

`llm-localizator engine list` shows each engine's evidence status and whether this machine can run
it. Cloud engines never switch cloud on by themselves: they need `[privacy] allow_cloud = true`
and a monthly budget. See [docs/providers.md](docs/providers.md).

## Formats

JSON (nested and flat: i18next, next-intl, react-intl, vue-i18n), YAML (Rails), gettext `.po`,
Flutter `.arb`, Android XML, iOS `.strings` / `.stringsdict` / `.xcstrings`, XLIFF, `.resx`,
Java `.properties`, Qt `.ts`, Laravel and PHP arrays, go-i18n, Chrome extension messages and CSV.
Saving changes only the texts: comments, order and unknown parts of your files stay, and a file that would
lose something is not written (`llm-localizator check-roundtrip`).
ICU is the interchange model, so validation and prompts see one shape whatever is on disk:
[docs/catalog-adapters.md](docs/catalog-adapters.md).

## Coming next

Tracked on the [public roadmap](https://llm-localizator.dev/roadmap/). Highlights:

| Priority | Item |
|----------|------|
| Shipped (distribution) | GitHub Action (`.github/actions/check`), pre-commit hooks, `llms-full.txt`, `--changed-only` / `--paths`, `demo` CLI |
| Distribution | MCP directory listings |
| Product | LSP diagnostics (SARIF output already ships), unused-key `gc`, assisted extract (proposed patch only — no silent source rewrite), overlay polish, context harvester (screenshots and on-screen context shipped; prompt use behind a bakeoff), docs/MDX adapter, stylebook clarity, QE triage UX, standalone binaries |
| Delivery | Local OTA bundle compiler for *your* S3/R2/Pages (no hosted CDN); Figma sync stays parked |
| Later | Cross-platform key linking, branch isolation, locale format lint, RTL/BiDi guardrails, formality variants |

## Documentation

| Audience | Doc |
|----------|-----|
| **For people** (decisions, review, CI) | [docs/operator-guide.md](docs/operator-guide.md) · `llm-localizator help human` |
| **For agents** (rules, recipes, MCP) | [docs/agents.md](docs/agents.md) · `llm-localizator help agent` |
| First project, step by step | [docs/getting-started.md](docs/getting-started.md) |

| Topic | Doc |
|-------|-----|
| The words the docs use | [docs/concepts.md](docs/concepts.md) |
| Project that already has translations | [docs/existing-project.md](docs/existing-project.md) |
| Something went wrong | [docs/troubleshooting.md](docs/troubleshooting.md) |
| Cloud cost and budget | [docs/cost-and-budget.md](docs/cost-and-budget.md) |
| Exit codes (scripts and CI) | [docs/exit-codes.md](docs/exit-codes.md) |
| Agent contract (JSON, safe commands) | [docs/agent-contract.md](docs/agent-contract.md) |
| Every command and flag | [docs/cli.md](docs/cli.md) |
| `.llm-localize.toml` reference | [docs/configuration.md](docs/configuration.md) |
| Hardcoded-string scanner | [docs/scanners.md](docs/scanners.md) |
| Screenshots per string and layout checks | [docs/cli.md#capture-screens](docs/cli.md#capture-screens) |
| What each validation rule checks | [docs/validation-rules.md](docs/validation-rules.md) |
| Catalogue formats and plural bridging | [docs/catalog-adapters.md](docs/catalog-adapters.md) |
| Providers and engines | [docs/providers.md](docs/providers.md) |
| The web interface | [docs/web.md](docs/web.md) |
| Back up projects or move them to another computer (`pack` / `unpack`) | [docs/moving-projects.md](docs/moving-projects.md) |
| Try it with no project: `llm-localizator demo --web` | [docs/getting-started.md](docs/getting-started.md#try-the-demo-first) |
| CI integration | [docs/ci.md](docs/ci.md) |
| VS Code extension and n8n node (drafts) | [docs/integrations.md](docs/integrations.md) |
| Browser runtime for plain JS apps | [docs/web-runtime.md](docs/web-runtime.md) |
| Queue integration (tqdaemon) | [docs/taskqueue-integration.md](docs/taskqueue-integration.md) |
| Choosing and comparing models | [docs/model-evaluation.md](docs/model-evaluation.md) |
| Design decisions | [docs/decisions/](docs/decisions/README.md) |

## Transparency

- No telemetry, no phone-home. `validate`, `scan`, `status`, `check-keys` and `agent-hardcoded`
  are local computation with no network access.
- Text leaves your machine only when you choose a cloud engine and enable it with
  `[privacy] allow_cloud = true` and a budget. API keys are read from the environment.
- The review server binds to `127.0.0.1` and needs a per-session token for every write.
  See [SECURITY.md](SECURITY.md).

## Contributing

Issues and PRs are welcome: [CONTRIBUTING.md](CONTRIBUTING.md). The default test run is
hermetic (no model, no GPU, no network): `uv run pytest`.

## License

[MIT](LICENSE)

## Verify

```bash
uv run pytest
```
