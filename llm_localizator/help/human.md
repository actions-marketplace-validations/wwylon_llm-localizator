# llm-localizator — guide for people

This guide is for the person who owns the localization of an app: what to decide,
what to run, and how to read what comes back. Agents follow their own rules in
`llm-localizator help agent`. Print this file any time with `llm-localizator help human`.

## Ask your coding agent

You do not have to drive every command yourself. Install the tool once, then ask
the agent in your editor (Cursor, Claude Code, Copilot, …) to do the wiring and
checks. Paste something like:

> llm-localizator is already installed for this project. Run
> `llm-localizator help agent` and follow that guide, then run
> `llm-localizator guide` and tell me the next step. Ask me before changing
> files, installing runtimes, starting servers, or using a cloud engine.

Try the tool before wiring your app: `llm-localizator demo` (smoke checks) or
`llm-localizator demo --web` (review UI on a built-in demo with screenshots).

The agent guide tells it to ask before touching your app. You still choose the
languages, the glossary, who writes the words (`approach`), and what ships.

Optional: `llm-localizator skill install` (with your OK) drops short task skills
into the repo so the agent picks the right recipe next time.

## 1. Choose how to localize

Run `llm-localizator guide <project>` (or open `llm-localizator web`). Its first questions
are which languages you want and who writes the translations.
`llm-localizator approach <project>` shows the options with a recommendation for your
machine; `--set <id>` records your choice.

<!-- generated:approaches -->
| Approach | Pick it when | Cost |
|---|---|---|
| `local`: Local model, queued | Private text, no budget, a GPU available. | free; slow (minutes to hours) |
| `cloud`: Cloud model with a spending cap | No GPU, many strings, or a deadline; the text may leave the machine. | paid; fast |
| `agent`: Your coding agent writes them | Few strings, an agent already working in the repo, no local model. | the agent's tokens; no model setup here |
| `human`: Human translators | Legal, marketing or brand text, or a language you cannot check. | their time |
| `hybrid`: Machine draft, human review | Languages you ship to users: drafts are fast, review catches one-word errors. | mixed |
<!-- /generated:approaches -->

`hybrid` is the safe default for anything users will read. Machine scores do not
catch every one-word error (section 6).

## 2. Decisions only you make

- **Which languages you ship** (`[locales] targets`), and which are **frozen**: kept
  only to check layout, such as Chinese for long glyphs or Arabic for right-to-left.
  Frozen languages are skipped by default runs.
- **Glossary terms**: the approved word for each product term, plus forbidden
  variants. `llm-localizator glossary-propose` suggests candidates, and
  `llm-localizator glossary-learn <project> --locale pl` proposes rules from fixes people
  and agents made more than once (zaoferuj → zapowiedź). You confirm each one; nothing
  is added to the glossary on its own.
- **Drafts held back.** A translation scoring under `[quality] write_floor`, or a
  rerun that is not better than what is there, is kept as a draft instead of being
  written. Review drafts in the web editor (`llm-localizator draft list`) and accept or
  reject them.
- **Review** of short labels and buttons in every language you ship.
- **Whether an agent may edit an app repo**, install the runtime, or start your
  app's server for a crawl. Agents are told to ask you first.
- **Model changes** happen only after a bakeoff (`llm-localizator bakeoff`, ADR-12).

## 3. The workflow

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

`llm-localizator guide` always tells you the next step, and adapts it to your
approach.

**Before and after a big run.** `preview <project>` shows which texts a run would translate, why, and the most it can
cost; `translate <project> --preview ID` then does exactly those. `undo <project> --run last` shows what the last run changed,
and `--confirm` brings the old texts back. What people changed later stays. Both are in the web app too.

## 4. Reading the results

**`check-keys`.**
- `missing`: code uses a key that `en.json` lacks; the page shows the raw key.
- `unused`: an `en.json` key nothing uses.
- `stale en-XX`: run `llm-localizator pseudo <project> --locale en-XX`.

**`check-roundtrip`.** Saving a translation must keep the comments, order and other content of your message files.
- `loses`: this file is not written until you decide. Other files work as usual. Change the file, or accept the
  loss with `[catalog] allow_lossy_writes = true`.
- `info … kept but not translated`: the format holds rules the tool cannot translate; they stay as they are.
- `plural` (Czech, Slovak): an older version saved the wrong plural. Translate these texts again.

**`validate`.** Errors block shipping; warnings are worth a look.

<!-- generated:checks -->
| Code | Severity | What it means |
|---|---|---|
| V01 | error | key missing in a language (for frozen languages this is expected) |
| V03 | error | plural forms missing for the language (Polish needs one, few, many, other) |
| V04 | error | a forbidden glossary variant was used, or a whole label lacks its approved word |
| V13 | warning | an approved glossary term is missing from a sentence (warning) |
| V43 | error | the translation is wrapped in quotes |
| V46 | error | a short label got a long sentence back (the model echoed its instructions) |
| V47 | error | the ICU structure changed (a `select` became a `plural`, or a branch is gone) |
| V48 | warning | one glossary term is translated several ways across the app |
| V49 | error | the app's description leaked into the translation |
| V50 | error | markup the source lacks (`**`, backticks), or text moved outside an ICU message |
| V51 | error | a leading symbol (`~`, `≈`, `<`) was dropped or spelled out |
| V55 | warning | a straight apostrophe right before a placeholder (`d'{name}`): ICU libraries print the braces |
<!-- /generated:checks -->

**Screenshots** (Runs → Screenshots, or `capture-screens <project>`): each string boxed on the page where it is used, in every language. Open a screenshot to see all its texts; red boxes are translations that do not fit (cut off, sticking out, wrapping more than English). Problems already in English are design issues, not translation ones. The status lists the `improve --keys` command for the strings to shorten. In the editor, *Where this text is used* shows the same boxes. Click a box or a text on a screenshot to fix the translation right there; *Regenerate* recaptures the page (now, or after the capture that is running), and *Add a title and description* names the screen for everyone.

**Localization mode** (plain JavaScript apps with the shipped runtime, on localhost): press *Ctrl+Shift+L* or click the round *Aa* button in your running app, *Connect* once, then click any text to fix it in place (Enter saves). Choose *On the other screen* to open it in the editor on a second monitor with *Follow the app* ticked. An amber underline means the fix is saved but the app still serves an older copy (an installed package or a build); it turns green once the app shows it. Setup: `docs/web-runtime.md`.

**QA crawl report** (`~/.llm_localize/data/<name>/qa/<ts>/index.md`):
- **Leftovers**: text still English under en-XX. Rows marked *dynamic* are not in
  the source code; they come from the server or an API, or they are user data.
- **Layout**, per Arabic and Chinese page:
  - text direction;
  - clipped or off-screen text;
  - a full-page screenshot. Look at it: mixed-direction text is not measured
    automatically.

To set up the crawl, describe your app once in `[qa]` (`docs/configuration.md#qa`):
base URL, pages, how a page switches language, and the command that starts it.

### Reviewing in a spreadsheet

```bash
llm-localizator review-risk <project> --locale pl --format csv   # save the output as review.csv
# fill the decision column: keep, suggestion (take the judge's), or your own text
llm-localizator import-review <project> review.csv --locale pl --dry-run
llm-localizator import-review <project> review.csv --locale pl
```

Every row goes through the same checks as `set`, stamped as a human edit.

### Before you ship a language

- [ ] Glossary confirmed: product terms approved, `glossary-learn` proposals decided.
- [ ] `llm-localizator review-risk <project> --locale pl`: every high-risk row read.
- [ ] `llm-localizator cycle <project>` reports no validation errors for the language.
- [ ] Short labels and buttons read by someone who speaks it (section 6).
- [ ] The en-XX crawl shows no English except names, data and units.
- [ ] Layout checked on the Screenshots page (*Only with layout problems*) for every language you ship.
- [ ] The CI commands in section 5 pass.

## 5. Keeping it in CI

**Reusable GitHub Action** (no LLM) — pin a release tag:

```yaml
- uses: actions/checkout@v4
- uses: wwylon/llm-localizator/.github/actions/check@v0.6.14
  with:
    # fail-on-hardcoded: "true"
    # hardcoded-args: "--changed-only --format json"
```

**pre-commit** (root `.pre-commit-hooks.yaml` in the llm-localizator repo):

```yaml
repos:
  - repo: https://github.com/wwylon/llm-localizator
    rev: v0.6.14
    hooks:
      - id: llm-localizator-validate
      # - id: llm-localizator-hardcoded   # --changed-only; needs git
      # - id: llm-localizator-doctor
```

Or add these to the app's test suite. Each exits non-zero on a problem:

```bash
llm-localizator validate <project>        # 1 = errors, 2 = warnings only (--strict: warnings fail too)
llm-localizator validate <project> --changed-only   # only namespaces touching git changes
llm-localizator agent-hardcoded <project> --changed-only --format json
llm-localizator runtime check <project>   # the shipped i18n.js is current and unedited
llm-localizator check-keys <project>      # no missing keys, en-XX not stale
llm-localizator check-roundtrip <project> # 1 = saving would lose something in a message file
```

Full inputs and two-lane workflows: `docs/ci.md`. A CI step that should tolerate
warnings treats exit code 2 as a pass.

In the web UI the same options are on Ops → validate / scan / agent-hardcoded
(**Changed only**, **Since**, **Paths**) and on Hardcoded strings (**Changed
files only**).

## 6. Known traps

- **One-word errors pass the score.** "Zmniejsz" ("shrink") for "make big" and
  "Zrzutka" (a whip-round) for "Discard" both scored high. Read short labels
  yourself.
- **Stale en-XX** makes keys look hardcoded. Regenerate it after `en.json` grows.
- **Frozen languages** show many V01 "missing" errors. That is expected; they are
  layout checks.
- **Server text is not in your catalogues.** API messages show up as *dynamic* in
  the crawl report and need a change on the server.
- **"… is not written: saving would lose …"** A run skips that file and ends with exit code 1; the other files are
  written. See `check-roundtrip` in section 4.
- **The cloud budget runs out during a run.** Finished texts are saved; the rest waits for the next run.

## 7. Where things live

- Settings: `.llm-localize.toml` in the app repo. The reference is
  `docs/configuration.md`.
- State, scores, history and reports live under `~/.llm_localize/data/<name>/`.
  Nothing is written into the app repo except the catalogues and, if you install
  it, `i18n.js`.
- To move projects to another computer: `llm-localizator pack`, then `unpack`
  there. See `docs/moving-projects.md`.
