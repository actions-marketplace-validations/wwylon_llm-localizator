# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.6.15] - 2026-12-26

### Fixed

- **JavaScript message files: a new text that is a function stays a function.** `(n) => ...` was written as a plain string, so an
  app that calls it failed. Functions that earlier versions stored as strings are repaired at the next write of that file. A new
  nested text is now written nested, not as `"a.b"`.
- **`--only-missing` finishes a run that was stopped.** Such a run leaves the source text in the file for everything it did not
  reach, and the next run took that for a translation. A text equal to the source, with no record of a translation, now counts as
  missing, as it already did in `status`. If a text is
  the same in both languages on purpose, mark it "Keep as-is" in the web app.

## [0.6.14] - 2026-12-24

### Added

- **`preview` shows what a translate run would do before it runs:** how many texts per language, why, which are left alone, and the
  most it can cost. `translate --preview ID` then does exactly those texts, and names the ones that changed since.
- **The same in the web app.** Reports → History compares two runs and undoes one; Operations → preview has a button "Translate exactly
  these"; the editor has "Why this status?"; Usage & costs lists waiting paid batches.
- **`analytics --compare A B` puts two runs side by side:** score, coverage, cost and time. Each run now records these at its end; older
  runs show "not recorded".
- **`estimate-cost --preview ID`** prices only the texts of a preview. **`analytics --runs-only`** skips the slow part.
- **`batches` lists paid cloud batches that are still waiting,** with an estimate of their cost. It only reads.
- **Help for `.llm-localize.toml` in your editor.** `settings-schema --write` puts a JSON Schema next to your settings file. Editors
  that use Taplo (VS Code: "Even Better TOML") then complete setting names, explain them and mark mistakes. Every setting is now
  described in `docs/configuration.md`.
- **`undo` brings back the texts from before one run** (`translate`, `improve`, `review`), also when the run was killed half-way. What
  people changed, approved or locked afterwards stays. It shows the changes first and needs `--confirm`. An undo can be undone.
- **`explain-skip --key app.save` tells you why a text is or is not translated,** per language, and what else is known about it:
  rejected, flagged, low score, draft waiting, edited outside.
- **Unsaved text is kept in the web editor.** Changing the tab, language, page or screen no longer drops what you typed. It stays in that browser tab until you save it.

- **Seven more languages with their own rules:** Serbian (Cyrillic and Latin), Bosnian, Belarusian, Lithuanian, Latvian, Irish and
  Welsh. Every other language now also gets its correct plural forms. After the update, `validate` may list plurals that miss a
  form in these languages; `improve --keys …` fills them.
- **Check V55** warns about a straight apostrophe right before a placeholder (`d'{name}`). ICU libraries then print `{name}` to
  the reader. New translations are repaired by themselves.

### Changed

- **`adopt` skips texts that are still equal to the source** and says how many. Frozen languages are only touched when you name
  them with `--locales`. `--limit` counts the adopted keys, not the skipped ones.
- **Faster.** `validate` with a glossary takes about a quarter of the time (without one, a fifth less), and commands start in less than
  half the time. In the web editor, the list of texts of a big project and the history of one text open many times faster.
- **Approving or locking many texts sends one request for up to 200 of them,** not one for each text.
- **Fewer model calls when scoring.** Texts of one or two words are scored by the judge, so they are no longer also translated
  back for nothing.
- **`review` no longer locks the project while the model works**, so people can go on editing.
- **A cloud batch that takes too long is no longer cancelled.** It is already paid for, so it keeps running and the next run
  fetches its answers. `batches.json` in the budget folder remembers it (ids and hashes, no text, no key).

### Fixed

- **DeepL works again.** DeepL no longer accepts the key in the request body (it answers 403). It is now sent in the
  `Authorization` header.
- **The scanner reads strings correctly.** Escapes (`\n`, `\u2026`), raw strings, comments inside comments, heredocs and quotes
  inside `${…}` no longer cut a text or hide the rest of a file. Python files are read with Python's own parser, so a sentence
  written in several pieces is reported once, whole. The first scan after the update reads everything again, and a few texts
  you accepted may be asked again because their wording was wrong before.
- **Fewer wrong reports in React, Vue, HTML and Razor.** Code in `<script>` and in bound attributes is not reported as text.
  Texts with quotes or apostrophes in them are reported whole.
- **Plural forms come from Unicode CLDR.** Correct Hebrew, Khmer, Lao and Burmese plurals are no longer refused because of a
  form these languages do not have. Older Hebrew `.po` files with four forms, and two-form `.po` files in any language, still work.
- **A protected name with an ending is accepted:** `GitHub에서`, `وGitHub`, `GitHubissa`, `GitHubie`. Another word that only starts
  the same ("Passwort" for "Pass") is still refused.
- **Correct Polish is no longer reported** ("14 dni", "2,5 minuty", "stolik 2 przy oknie").
- **A quoted brace (`'{'`) in an ICU text is not a syntax error.**
- **Each text is scored and reviewed with the glossary of its own area.** `rescore`, `review` and the scoring step after
  `translate` used all areas mixed together, so a word that is wrong in one area lowered the score in another.
- **`improve --limit` counts only texts it may change,** and a score given by a judge model is no longer replaced by a weaker one.
- **A text that was already right after its source changed is no longer listed as outdated for ever.**
- **The translation memory and the history are correct:** a text that was not written to the file is not remembered, and a text
  rescued by the second model carries that model's name. `review` counts corrections it had to refuse as rejected.
- **Key calls written over several lines are found**, so their keys are not listed as unused.
- **`agent-hardcoded --limit` and `--paths` no longer replace the full report.** A file that made the scanner fail is read again
  next time, a change of the Python requirements starts a new scan, and `--paths` works for queued runs.
- **A cloud batch is never paid twice.** A run that is stopped, loses its connection or waits too long continues with the same
  batch the next time. Before, a slow batch was also sent again text by text at the full price, in the same run.
- **Answers of an expired or cancelled OpenAI batch are used.** They are billed, but were thrown away.
- **Sending a batch is not repeated when the reply gets lost.** The next run looks for the batch first.
- **Every paid call is in the ledger:** answers that hit the token limit, refused texts of `translate --collection`, incomplete
  DeepL answers, and the test translation of `guide`. A reply that is cut off half-way no longer stops the run.
- **An Ollama answer cut off by the length limit is refused.** It used to be saved as if it were complete. A batch that is too
  long is translated text by text.
- **Two writers at the same time.** `find-replace`, `apply-near`, `normalize`, `rename-placeholder`, `bulk-clear`, `adopt`, `reconcile` and
  approving read the text after they get the lock. A text that changed since the preview, or since you opened it, is not
  overwritten and not approved.
- **`review` no longer undoes edits made during its run.** An answer about a text that changed meanwhile is dropped and counted.
- **The editor list follows the files.** After a git pull, a queued job or a hand edit it shows the new texts, and saving works.
  When someone else was faster, the editor shows their text and the next save works.
- **A slow answer from one project is never shown, or saved, in another** (Workflow, Glossary, Settings, documents).
- **Saving keeps the details pane open.**
- **`documents`:** blank parts are copied and never sent to a model. A new section no longer makes later runs translate the
  unchanged ones again. A translation that a person edits during the run is kept, and the run says so.
- **`unpack --replace --dest FOLDER`** also saves the replaced files of a folder that is not a registered project.
- **Removing a language** changes the settings file under the project lock.
- A workflow's *verify* step skips a text that changed after it was scored.
- **A wrong type in `.llm-localize.toml` is always a clear message.** Many wrong values stopped the program with a Python error
  (`places = 5`) or were taken as they were (`domain = 5`). Now the message names the setting, the expected type and the value.
- **Requests to the web server and from agents are read strictly.** `"locales": "de"` means German, not "d" and "e"; the text
  `"false"` means no (it used to count as yes, also for `confirm`); a wrong number is refused with 400. Accepting drafts with
  `locales` now also respects "contribute only in tasks".
- **Pull requests from `open-pr` name OpenAI, DeepSeek and OpenAI-compatible models as co-authors.** They were left out.

### Removed

- Python functions that nothing used, among them the modules `pipeline.candidate_commit` and `web.cache_ttl`, and `op_verify`.
  No command, setting or web address changed.

## [0.6.13] - 2026-12-23

### Added

- **`check-roundtrip`** shows whether saving keeps everything in your message files. It is read-only and also runs in `doctor`.
- **A file is not written when saving would lose something.** The message names what would be lost; other files work as
  usual. `[catalog] allow_lossy_writes = true` allows it.

### Fixed

- **Comments, order and unknown parts stay.** Saving `.properties`, `.strings`, `.stringsdict`, `strings.xml`, PHP, YAML,
  TOML, CSV, `.resx`, XLIFF and Qt `.ts` files changes only the texts that changed. The encoding mark and Windows line ends stay too.
- **`.resx`, XLIFF, Qt:** an entry repeated in a comment no longer destroys the real one. The same XLIFF id in two `<file>`s, and
  Qt messages that differ only in their id, are now separate texts. Untranslated Qt messages stay unfinished instead of becoming English.
- **YAML:** lists, numbers and `true`/`false` are no longer deleted, and the keys `yes` and `no` keep their names.
- **Android:** colours and other resources stay, wrapped texts have no hard line breaks, double spaces and emoji
  escapes work, and `zh-Hant` is written to `values-b+zh+Hant`. Texts in the old `values-zh-rHANT` folder are read
  until the new one exists; then you can delete the old folder.
- **`.stringsdict`:** entries with several or nested rules are kept (and not translated) instead of stopping the whole file. A new
  language gets the number type of the source.
- **Czech and Slovak plurals in `.po` and Qt files:** the third form is now the one for 5 and more, not the one for
  fractions. **Files written by earlier versions may hold the wrong form.** `check-roundtrip` finds them where the edit history still
  has the original text; translate those texts again.
- **Spanish, French, Italian and Portuguese `.po` files with three plural forms** no longer lose one of them.
- **Smaller losses:** a literal `#` in a plural stays a `#`; Chrome's `$1` is not doubled; ARB keeps every `@@` attribute; JSON keeps
  keys with dots; a CSV row without a translation keeps its other languages; a CSV without a `key` column is refused instead of emptied.
- **Plural texts of several lines** are translated whole, and a stray brace from the model no longer leaves English in the text.
- Wrapped Android texts and plurals with a literal `#` are read differently now. Their translations stay valid: they are not
  marked as outdated and not translated again. Qt and XLIFF texts with repeated ids have new keys; their existing translations stay.
- **A translation run skips a file it may not write** before it pays for a model, writes the others, and ends with exit code 1.

### Security

- `transformers` (only used with the optional `embeddings` extra) is locked to 5.27.1, which fixes a high-severity advisory.

## [0.6.12] - 2026-12-22

### Fixed

- **Lost data.** A branch can no longer be called `.` or start with `/`: deleting such a branch removed the work of every
  branch or a folder outside the project. A project name with `../` is refused. Several projects registered at the
  same moment are all kept. `push-strings` keeps keys another person saves at the same time. Find and replace no longer
  shifts its replacement in texts with `İ`. A queued job is removed only when the queue clearly says it failed.
- **Cloud spend and privacy.** Settings with the wrong type are errors: `allow_cloud = "false"` used to switch the cloud on,
  and `monthly_usd = nan` removed the limit. A project whose main provider is a paid cloud no longer calls it without
  a budget or after the budget is used up. When the budget runs out during a translation, the run stops at the next batch; finished
  texts are saved and the rest waits. A language or scorer set to another provider no longer sends its
  texts and key to the main provider's address, and a custom OpenAI address no longer uses OpenAI's own batch service. Improve,
  review and rescore no longer count their own reservation against themselves.
- **People's work.** `set` (used by agents) no longer replaces a text that is locked, or that a person wrote or approved,
  unless you pass `--force`; `adopt` leaves such texts alone too. A text locked while a run is working is not
  overwritten. The second attempt at a complex plural text is checked before it is saved. In the editor, text typed while a
  save is under way is kept, and changing the language clears the selection. The Workflow page no longer drops edits made while it loads.
- **More than you asked for.** Queued `documents --doc` translates only that document, and a queued review of two sections
  covers only these two. A workflow whose languages do not include the one you ask for is refused instead of
  running on all. `sync --dry-run` runs here and queues nothing. The editor's clear, re-check and replace actions follow the section
  filter. Keyboard shortcuts act once, not once per visit to the page.
- **Access.** Changing a source text needs access to the source language. A person with no usable language can no
  longer start an operation on all of them. The last Admin cannot be demoted or denied. The "pause translation" switch
  changes only `[translate] enabled`, not the first `enabled` in the file.
- **Quiet failures.** Approving or locking several texts shows how many failed and why, and keeps those selected. `check --locales`
  with an unknown language exits 64 instead of passing. `--since` with a name git does not know is an error, and changed files are
  found when the project is a subfolder of the repository; `open-pr` works from a subfolder too.
- `documents` runs in this process when the queue tool is not installed, like the other model commands.

### Changed

- A project with a paid cloud as `[provider]` needs `[budget] monthly_usd` above 0. A cloud kind at an address on this computer
  (LM Studio) is not paid and needs none.

## [0.6.11] - 2026-12-22

### Fixed

- A cloud run's own budget reservation no longer counts against its own checks: a run whose ceiling is
  more than half the monthly cap is no longer stopped partway, and one that reserves all that is left is no
  longer switched to the local model. Its spend now uses up its reservation instead of counting twice for
  other runs, and a reservation left by a killed run expires after 24 hours.
- Tidying the translation memory, history, flags, review queue and action log now reads and rewrites the file
  under one lock, so a row another process adds at that moment is no longer lost.
- Texts that contain the rare line-break characters U+2028, U+2029 or U+0085 are read whole from `.po` files, the review
  queue and the source history, instead of being cut or skipped.
- A glossary answer is no longer recorded for a key a person verified after the run picked it.
- A paid call that was sent and then timed out or was cut off, including attempts that were retried, is
  logged as a call of unknown cost (shown in the budget report and dashboard data) instead of not at all.
  Errors that never reach the provider (401, 429, cannot connect) are not logged.
- `go-i18n` and YAML catalogues no longer overwrite a file they cannot parse; saving raises an error naming
  the file, like the other formats.
- Two processes saving the same state or score file at once no longer lose one side's changes.
- Source-text skip rules (`[exclude] source_regex`) now hide the same keys in the editor, translator view,
  live editing, metrics, branches and review as they do in `status` and `translate`.

### Changed

- Faster on large catalogues (measured with `experiments/perf/baseline.py`, 10k keys x 10 languages, same
  machine): `status` 6.8 s to 0.34 s and `validate` 31.9 s to 12.8 s, because state and translation-memory files
  are checked once per pass instead of once per key; 200 translation-memory near lookups 35.3 s to 3.2 s, by
  reusing cached word sets.
- The CLI, web and MCP build a translate request through one shared builder, so an option added to one
  reaches all three. The web (`POST /api/ops/translate`) can now pass `engine` for one run, like `translate --engine`.
- `status --missing` reports a translation that is in the file but has no record as `unrecorded` (run
  `adopt`) instead of `missing` (run `translate`), matching the counts in `status`.

## [0.6.10] - 2026-12-21

### Added

- The website's Tools and For coding agents pages explain that long jobs can run in tqdaemon (optional task queue).

### Fixed

- A cloud model with no API key now says the key is missing, instead of "not reachable, start the model server".
- `translate --engine X` now passes the engine to the queued run; before, the queued run used the configured engine.

## [0.6.9] - 2026-12-15

### Changed

- New positioning in the README, the site and the package descriptions: find untranslated text, draft with the
  model that fits each kind of text (cloud or local), and a human approves. "Translates on your own GPU" is no longer
  the main promise; machine translation is described as a draft.

### Added

- `[text_models]`: a model per kind of text, by namespace (or glob) and by collection. It wins over
  `[locales.models]`; with only cloud models, each kind of text keeps its own model in one run (ADR-186).
- `[text_types]`: tag a namespace or collection as `ui`, `marketing`, `legal` or `docs`; each kind adds one
  translation instruction (marketing: idiomatic, not word for word; legal: precise) (ADR-188).
- `compare`: the same strings through up to five models (cloud or local) side by side, with validator results, a
  score and a cost estimate for the whole scope; `--html` writes one page. Saves nothing (ADR-187). Also in the web
  Ops drawer.
- `improve --instruction "less literal, shorter"`: a reviewer's comment steers the next pass; a valid result that
  clears the quality cut is kept even when the automatic score does not rise (ADR-189). Also a web field.
- `[budget] run_usd`: the most one run may spend. A run whose worst-case quote is higher is refused before anything is
  sent; `estimate-cost` shows the reason (ADR-190).
- V54 warning "may be word for word": in `marketing` or `docs` text, a longer translation that keeps the source's
  exact sentences and punctuation order. Language-neutral, a hint for a native reviewer (ADR-191).
- `metrics --models`: which model people had to edit least, per language and kind of text, with a pick once a model
  has 20 human-reviewed keys ("no data yet" before that). Agent self-verification does not count (ADR-192).
- Volunteer review: the offline review page (`export --format review-html`) now has an Approve box per translation,
  the reviewer's name and a "native speaker" box. A signed ticket (30 days, exact keys) makes each approval a human
  approval on `import`; forged, expired or changed files are refused. Still no server or link (ADR-193).
- `i18n/public-text-approvals.json` and a test: a translated README or site language is published only with a
  recorded native-speaker approval.

### Fixed

- The release translation gate no longer requires website (marketing) texts in languages the website does not
  publish; it lists them as skipped instead of machine-drafting unreviewed public text.
- The cloud cost quote now prices the dearest `[text_models]` model of the provider, so a namespace sent to a pricier
  model is no longer under-quoted against the budget.

## [0.6.8] - 2026-12-15

### Removed

- The translated READMEs (German, French, Polish, Arabic) and the translated website pages. Their text was never
  checked by a native speaker, and the Polish text read as a word-for-word translation. The site is English-only;
  the old `/de/`, `/fr/`, `/pl/` and `/ar/` addresses redirect to the English page. A language comes back only after
  a native speaker approves it (`plan/positioning-rethink.md`).

## [0.6.7] - 2026-12-12

### Added

- `init --framework django` and `--framework flask`: setup and used-key tracking for Django and Flask-Babel.
- A Symfony bundle (`integrations/symfony`, on Packagist as `llm-localizator/symfony-bundle`). Drafts, not yet
  published to their registries: a JetBrains plugin (`integrations/jetbrains`), a Scoop manifest and a Docker image
  (`packaging/`).
- WordPress plugin 0.2.0 (on wordpress.org): translate posts and pages into draft copies (ADR-185).
- CI examples: translate blog posts with a GitHub Action, and a GitLab CI component (`examples/ci/`).
- A Glama badge in the README and `smithery.yaml` for MCP directories.

### Fixed

- A source-language `.po` with empty `msgstr` now reads the `msgid` as its text, as gettext does.

## [0.6.6] - 2026-12-11

### Fixed

- `push-strings` (CLI, web and the n8n node) now works on catalogues with one file per language: an empty namespace is accepted there, as the web editor already did.

### Changed

- The MCP tool `list_approaches` describes how it picks its recommendation and how the choice is recorded.
- Website: language links in the page header; the roadmap is up to date and lists 8 new planned items.
- The n8n node was run in a real n8n 3.5 (status, validate, push strings, get bundle). Its README explains how to reach the local server from n8n in Docker.

## [0.6.5] - 2026-12-11

### Added

- The VS Code extension is on the Visual Studio Marketplace (publisher `wwylon`).
- `@llm-localizator/vite`, `@llm-localizator/i18next-backend` and `@llm-localizator/next` 0.1.0 are on npm, and `llm-localizator/laravel` 0.1.0 is on Packagist. The WordPress plugin is submitted to wordpress.org (in review).

## [0.6.4] - 2026-12-10

### Added

- Drafts of two npm packages for live translations while you develop (not yet on npm):
  `@llm-localizator/vite` and `@llm-localizator/i18next-backend` (`integrations/`). The page loads strings
  from your local server through the Vite dev server and updates when a translation changes. Production reads
  the static files. See docs/integrations.md.
- Drafts of three more add-ons (not yet published; each ran once in a real app): a next-intl message loader
  (`@llm-localizator/next`), artisan commands for Laravel (`llm-localizator/laravel`) and a WordPress admin
  page (`integrations/wordpress`).
- `init --framework` knows nine more libraries: `nuxt-i18n`, `svelte-i18n`, `angular` (ngx-translate),
  `lingui`, `paraglide`, `astro`, `symfony`, `jekyll` and `ghost`, each with a sample app in
  `examples/frameworks/`. Presets that scan the whole folder (Jekyll, Ghost) skip build output.
- The scanner records which keys code uses for these libraries too (ngx-translate pipe, Lingui, Paraglide,
  Symfony `|trans`, Jekyll data files, Ghost `{{t}}`, WordPress `_n`), so `validate --unused` works for them.

### Fixed

- `compile` is also a web operation (`POST /api/ops/compile`, Admin and Developer). The WordPress plugin uses it
  for a **Write language files** button (task I6).
- Laravel: the `laravel` format (and `init --framework laravel`) reads `lang/{locale}.json`, the sentence-key
  file, as the namespace `_json`, next to the PHP files. Before, it needed a second project (ADR-184).
- Paraglide/inlang message files: the `$schema` line is no longer offered for translation; it is kept, and
  copied into new language files.
- Adding a project (`init`, web "add project", VS Code "Create a project from this folder") finds a lone
  `locales/en.json` (or `i18n/`, `lang/`, `messages/`, `translations/`) before any other language exists.
- VS Code extension: a failed or cancelled "Create a project" no longer falls back to the server's default
  project, and an old server's non-JSON answer shows as an error.
- Scanner v76: Lingui's tagged templates (``t`Open settings` ``) and the plural form of WordPress `_n()` /
  `ngettext()` are no longer reported as hardcoded text.

### Changed

- CI uses `astral-sh/setup-uv@v7` (was v5).
- Dependency updates: mcp 2.3.0, pytest 9.2.0, pyyaml 6.0.4, playwright 1.65.3, pyphen 0.19.0, pyjwt 2.15.1,
  certifi, setuptools.

## [0.6.3] - 2026-12-10

### Changed

- Project packs (`.llmpack`) are written with bzip2 instead of deflate: about 20% smaller. Older versions
  still import them. The bundled demo pack is now 1.77 MB (was 2.26 MB).

### Security

- Sample apps in `examples/frameworks/` use current i18next, react-i18next, Next.js, next-intl, Vue and
  vue-i18n versions (Dependabot alerts). Locked `filelock` 4.4.1 and `opentelemetry-api` 1.46.1.

## [0.6.2] - 2026-12-09

### Fixed

- `llm-localizator mcp` works with the `mcp` 2.x SDK (`MCPServer`); before, it printed "MCP extra is not
  installed" even when it was. The 1.x SDK still works.

### Changed

- MCP tools: each description says what the tool does, when to use it instead of a sibling tool, what it
  writes and what it returns; every parameter has a description; every tool sets the read-only,
  destructive, idempotent and open-world hints. `glama.json` added for the Glama directory.

## [0.6.1] - 2026-12-09

### Added

- `init --framework next-intl|react-i18next|vue-i18n|laravel|wordpress`: message-file layout, scanner, code
  folders and translate helpers for that library in one step (ADR-178). Sample apps in `examples/frameworks/`.
  Plain `init` prints a tip when it recognises the library. Roadmap item "Framework presets".
- `compile`: `.po` to `.mo`, plus WordPress `.l10n.php` and per-script JSON, in pure Python (ADR-179).
- Key references (used keys) for i18next, vue-i18n, svelte-i18n, Laravel, WordPress and Hugo in the `source`
  scanner, so `validate --unused` (V41) and backreferences work for those projects (ADR-180, scanner v75).
- `toml` catalogue format (alias `hugo`) for Hugo `i18n/{locale}.toml`, and a `hugo` preset (ADR-179).

### Fixed

- `init` wrote `[scan] adapter = "i18next"` for i18next layouts, which the scanner refused; the name now works
  and scans `.jsx`, `.tsx` and `.vue`.

### Changed

- Docs: new `docs/integrations.md` (VS Code extension and n8n node, both drafts); `--format sarif` listed for
  `validate`, `scan` and `agent-hardcoded` in `docs/cli.md`; `/api/projects` `root` and scan-only add in
  `docs/web.md`; landing text on the hardcoded-strings page mentions SARIF (5 languages).
- Packaging pins (Homebrew, AUR) point to the 0.6.0 sdist.

## [0.6.0] - 2026-12-09

### Added

- `badge` command: writes a README coverage badge as an SVG.
- `export --format review-html`: a single HTML file for a reviewer to work in offline. It is export only; there is no matching import yet.
- The web editor refreshes when another user saves a change.
- The website is available in English, German, French, Polish and Arabic, with a page for each catalogue format.
- Roadmap lists the VS Code extension and the n8n node (both drafts, not published yet).
- `/api/projects` rows include each project's folder (`root`).
- `--format sarif` for `validate`, `scan` and `agent-hardcoded`, for GitHub Code Scanning and the VS Code SARIF viewer.

### Changed

- Import and export code moved into `catalog/exchange/`. The old module names still work.

### Fixed

- `GET /api/bundle` returned no texts for projects with one catalogue file per locale. They are now under the `""` namespace.
- Translation: the per-model register is used for each engine; shortened strings get the locale's typography and grammar rules; cached fragments no longer ignore glossary and register changes.
- Import: multi-file imports no longer report the total once per file; the zip size limit counts the bytes actually read.
- Catalogues: layout budgets are written atomically; PO headers are not shared between runs; Qt `.ts` and `.resx` output is checked for well-formed XML before it is written; nested namespaces are reported by `locales_present`; iOS `.stringsdict` keeps `zero` and `one` rules; CSV rows keep their order.
- Windows: a file lock held by another process now times out instead of waiting forever.
- Web: live events respect the locales a user may see; a request with a missing field returns 400 instead of 500; regular-expression search has a length cap; marketing pages send security headers.

## [0.5.4] - 2026-12-07

### Fixed

- GitHub Action description fits the Marketplace limit of 125 characters.

## [0.5.3] - 2026-12-07

### Fixed

- MCP registry listing: the README carries the `mcp-name` marker and the `server.json` description fits the 100-character limit.

## [0.5.2] - 2026-12-07

### Added

- `git-merge`: a git merge driver that merges JSON catalogues key by key.
- A root GitHub Action (`action.yml`), an MCP registry manifest (`server.json`) and a dev container.
- Site: guides for Next.js with Ollama and for pseudo-localization, an FAQ page, an image sitemap; the hosted-platform comparison moved to `/vs/hosted-tms/`.
- A Colab quickstart notebook.
- Drafts, not published to their stores: an n8n node, a VS Code extension, a Homebrew formula and an AUR PKGBUILD.
- Validation findings carry a `repair` hint (`action`: retranslate, edit, source or prune, plus a short `hint`), in the CLI JSON and over MCP.
- MCP `validate_catalogue` pages its findings (`limit`, `cursor`, `nextCursor`) and filters by `severity` and `checks`.
- `doctor` warns when a fastlane store listing file is over the store's character limit.
- `validate --format github-pr` prints a Markdown summary for a pull request comment.
- MCP `await_human_approval` waits (up to 120 s per call) for a person to approve agent strings (ADR-175).
- `POST /api/save` accepts `expectedValue` and answers 409 when the stored value changed; the editor sends it.
- Right-to-left locales: V34 flags a bidi embedding or isolate that is opened and never closed.
- `init` names the i18n framework it finds (react-i18next, next-intl, vue-i18n, FormatJS, Flutter intl, Android, Xcode).
- Editor shortcut E opens the row under the cursor.
- `pseudo --style brackets` and `--style rtl` for cut-off and bidi stress.

## [0.5.1] - 2026-12-06

### Fixed

- The catalogue file cache compares size as well as modification time, so two quick rewrites
  within one Windows clock tick are no longer served stale (flaky `cycle --follow` repair check).

## [0.5.0] - 2026-12-05

### Security

- `/api/collection-file` accepts only configured locales (a crafted `locale` could read or write other files).
- Accounts waiting for approval can no longer read project data; per-item locales on verify and lock are checked;
  a Translator can no longer change branches, import TM, or create and delete tasks.
- `unpack` refuses forbidden names in any letter case, Windows alias names, and another project's data folder.

### Fixed

- File formats no longer damage content when a catalogue is saved:
  - XLIFF: multi-segment 2.0 units are left as written (not translated); units with attributes in a
    namespace declared on the root are rewritten, not duplicated.
  - iOS `.strings`: `\'` and `\Uxxxx` are decoded; commented-out entries stay out.
  - Android: quoted values keep their spaces; resource references and strings with inline markup
    (other than `<xliff:g>`) are kept as written and not translated.
  - PHP: keys containing dots keep their shape; "return" in a header comment no longer breaks loading.
  - JS modules: single-quoted strings are now translated; new nested keys go inside their object.
  - gettext: obsolete and `#|` lines are kept; `fuzzy` is cleared only when the translation changes.
  - xcstrings: untranslated keys are no longer written as English marked "translated".
  - Flat JSON keeps numbers, arrays and objects; CSV keeps leading and trailing spaces.

- Unsaved state and scores survive an outside change of the file.
- `review` leaves locked and verified strings alone. `import` holds locked keys and no longer keeps "verified" on
  new text. Web import takes the project lock.
- `translate --manifest` and `--multi-sample` are no longer ignored.
- A failed restore puts the previous files back.

### Added

- Move projects between computers (ADR-174): `pack` / `unpack` (`.llmpack`), a web Back up / restore dialog,
  `projects relocate`, and a "folder missing" mark. See `docs/moving-projects.md`.
- A packed demo, llm-localizator localizing itself with screenshots: `demo --web`, and `web` when no project
  exists yet; `demo --reset` restores it.
- Localization mode (ADR-172): fix texts in the running app or on a second screen, and in this web UI itself.
- Wrong-language check V53 (ADR-173): text in another language than the locale is rejected, including
  same-script and closely related languages.
- `js-module` catalogue format for `web/locales/*.js` files.
- Add project: an app with no message files can be set up to find its hardcoded texts first.
- Find strings: a readable explanation per finding, one prompt for an AI agent covering the shown findings, and
  `[scan] routing_note`.
- The spend ledger and usage CSV record prompt-cache read and write tokens.
- Screenshots per string (ADR-170):
  - `pseudo --key-ids` gives each en-XX string an invisible id.
  - `capture-screens` runs a browser over the `[qa]` pages, stores a box per string in each language, and checks
    that translations fit (overflow, cut off, clipped, overlap, wrap and box growth, direction, fallback).
  - A run can be limited to some pages or languages, stopped, resumed, or refreshed only for new or outdated
    strings.
  - Web: a Screenshots page with a gallery, where each screenshot lists its texts, and a "Where this text is
    used" panel in the editor.
  - The zip export carries `screens.json` and an offline `context.html`.
  - Opt-in `[prompt] ui_context` adds the captured place of each string to prompts.
- Web: Sync records translations written outside the engine (ADR-168); one action history per project (ADR-169).

### Changed

- `status` counts strings still in English; `doctor` warns about locale files the config does not reach.
- `scan-decide --file` skips low-confidence findings unless `--confidence` is given.
- README: cloud API keys must be set globally when jobs run through tqdaemon.

### Fixed

- Anthropic and OpenAI batch runs are recorded at the batch rate, and Anthropic 1-hour cache writes at their own rate.
- Find strings: tier counts match the list, and decided findings are hidden before paging.
- A translation ending in a stray `[key_name]` is rejected.
- Untranslated strings in the web UI's pl, de, ar and fr catalogues.
- `runtime check` reads the version of copies installed under the old `llm-localize` name.

## [0.4.0] - 2026-12-01

### Added

- Reusable GitHub Action at `.github/actions/check` (validate + optional `agent-hardcoded`;
  no LLM). Documented in [docs/ci.md](docs/ci.md).
- Root `.pre-commit-hooks.yaml` with `llm-localizator-validate`, `llm-localizator-doctor`,
  and `llm-localizator-hardcoded` (`--changed-only`).
- `--changed-only`, `--since`, and `--paths` on `agent-hardcoded`, `scan`, and
  `validate` (git working-tree / staged scope; validate also sugar over `--diff-scope`).
- `llm-localizator demo` — smoke the bundled demo-app (or `demo --web` for its review UI);
  packaged fixture under `llm_localizator/demo_app/`.
- `llms-full.txt` for coding agents; public marketing roadmap lists distribution and
  product backlog items.
- Marketing topic pages: `/vs-lokalise/`, `/hardcoded-strings/`, `/for-coding-agents/`
  (sitemap `lastmod`); stronger agent paste blocks in README / `llms.txt`.
- Web app redesign around agent supervision: sidebar sections + page tabs, Ctrl+K palette,
  Home agent inbox (approve / reject / note), guide checklist, Operations grouped by task,
  Help dialog from the people guide (pl/de/fr/ar). Add a project from the web with preview.
- Supervision: agent stamps await approval (`awaiting_approval`); opt-in
  `[review] require_approval_for`; for-agent notes on `agent-backlog`;
  `POST /api/agent-batches/reject`. Accounts opt-in via `[web] accounts`.

### Changed

- Public homepage and `engine fetch` default URL are **`https://llm-localizator.dev/`**
  (GitHub Pages custom domain). Public GitHub repo is **`wwylon/llm-localizator`**;
  PyPI package / import stay `llm_localizator`.
- Landing / README repositioned as a self-hosted localization studio (Web UI gallery,
  visitor-facing engine badges, positive-first scanner bench framing); outcome hero and
  engines/benchmark moved under `/engines`.
- Hardcoded-scan cache key walks only `[scan] src_dirs` (plus root), so `guide` on this
  dogfood tree is much faster.

## [0.3.0] - 2026-11-27

### Added

- `report`: one read-only localization page (Markdown, self-contained HTML or JSON) that gathers status, validate, check-keys, the hardcoded scan, review risk, drafts, budget and recent runs, with a verdict: NO-GO (exit 1), GO with notes, or GO. Also `POST /api/ops/report`, which never writes a file.
- `normalize`: applies the output normalizer (wrapper quotes, `...` versus `…`) to values written earlier or by hand. It reports by default; `--write` applies, records history and keeps each key's status. Also `POST /api/ops/normalize`.
- `skill install` writes five short task skills for consumer repos (core rules, wiring strings, adding a language, review, release) instead of one long guide.
- Every operation result carries `schema_version`; [docs/agent-contract.md](docs/agent-contract.md) lists the stable fields, safe versus ask-first commands and web role refusals (exit 77).
- `review-risk`, `glossary-learn` and `cycle` are available as web operations.
- Translation issues in a rubric style (LQS), the Hy-MT3 engine, and a layout-overlap check; measured pixel budgets (V29) and an agent checklist.
- Docs: concepts, troubleshooting, adding to an existing project, cost and budget, exit codes.

### Changed

- `translate` and related commands run locally when taskqueue is not installed, instead of failing.
- `agent-backlog` covers active target locales by default; name a frozen locale in `--locales` to include it.
- `run_translation`, improve and blueprint generation split into small named steps; faster translate and improve runs through targeted cache invalidation.
- Web export takes the same options as the CLI (`xliff_version`, `bom`, `approved_only`).
- Hardcoded-string scanner v71; ruff covers tests and scripts; test coverage gate at 80%.

### Fixed

- Scoring fails a chat answer about the translation ("The translation of X is Y") and leaked prompt text, which back-translation used to score 1.0.
- A partly failed cloud batch keeps and bills the finished results and retries only the failed keys.
- Web: link schemes in the editor are allow-listed (XSS); path-like locales are rejected; `/api/bundle` serves only known locales and namespaces; a stale session token is refreshed once; streamed output is flushed at the end.
- Web UI keys that were missing from the catalogue, and leaked prompt text and stray quotes in the ar/de UI translations.
- `report` treats a stale pseudo-locale as a note instead of NO-GO.
- Improve uses the improve model's style notes, not the translate model's.

## [0.2.1] - 2026-11-22

### Fixed

- Public docs no longer point at private `experiments/quality_bakeoff/` paths or
  internal tooling; model evaluation uses `llm-localizator bakeoff` only (#8, #9).
- Homepage and `engine fetch` default URL use GitHub Pages
  (`https://wwylon.github.io/llm_localizator/`) until `llm-localizator.dev` DNS
  exists (#7).
- GitHub Actions: `checkout`/`setup-python` v7; Pages deploy actions v5/v6 (#1–#5).
- Cloud providers treat an explicit empty API key as missing instead of falling
  back to the environment (hermetic tests no longer pick up a host key).

### Added

- `translate` and `run-translate` take `--only-missing` (only keys whose target value is absent or empty) and `--keys-file PATH` (keys from a file or stdin, merged with `--keys`).
- API keys are read from `LLM_LOCALIZATOR_ANTHROPIC_API_KEY`, `LLM_LOCALIZATOR_OPENAI_API_KEY`, `LLM_LOCALIZATOR_DEEPSEEK_API_KEY` and `LLM_LOCALIZATOR_DEEPL_AUTH_KEY` first, then the vendor variables as before, so this tool can have its own key. A provider table can name its variable with `api_key_env`.
- Provider kind `openai_compat` for any service with an OpenAI-compatible Chat Completions endpoint (needs `url`, a model and a `[budget.rates]` price).
- `[scan.surfaces.<name>]` (`paths`, `mode = fix | report | ignore`) and `scan --surface a,b`: name the parts of a project and fail `--strict` only on the ones to fix. The text report shows counts by confidence and surface, and says when it cut the list at 100.
- `localize-project`: one read-only report for the localization checklist (scan, missing keys, cost, next commands); `--submit` enqueues `translate --only-missing`.
- `engine use ID` as an alias for `engine apply ID`.
- `doctor` names the variable that supplies a cloud key (never its value) and reports missing packages instead of a stack trace.
- Cloud scoring (back-translation) is faster with the same scores: a cloud scorer sends `[translate] cloud_batch_size` keys per request (override: `[quality] bt_cloud_batch_size`) and up to `[quality] bt_workers` (default 4) requests at once, with progress lines. With several locales, back-translation of a finished locale starts while the next one is still translating; scoring and score writes stay in the final phase. A local scorer is unchanged. The score stays an independent pass; the translator does not score its own output.
- Deferred scoring (cloud runs) now judges one- and two-word keys with the scoring model, as the inline path already did (`[quality] judge_risky`, default on). Before, a bare back-translation gave "Wynik pobierania" for "Download result" a 1.0. The judge calls run `bt_workers` at a time.
- `translate --sync` (also `run-translate`): cloud locales use one synchronous request per batch instead of Message Batches. Full price, no wait; for small or urgent runs.
- Cloud batch runs print progress on stderr: a note that Message Batches are asynchronous, then batch id, state, requests done and elapsed time every 30 s (`batch_progress_s` option).
- `status` counts keys that have text but no state record apart from missing ones.

### Changed

- A broad `translate` or `sync` no longer treats an existing translation that has no state record as work, so a project that already had catalogues is not overwritten. `--force` or naming the key still retranslates it; a "left as is" line reports the count.

- Hardcoded-string scanner v58 to v69: Python desktop GUI text (Tk, Qt, Flet, Slicer-style Qt modules, messages and formatted f-strings), Java widgets, enum labels, status and output-pane helpers and display-name returns, Dart text constants, Jinja macro captions, mkdocs and JSON screen files, AppStream store text. Regex patterns and `{"en": {...}, "fa": {...}}` language catalogues are no longer reported. On a fresh held-out round the last measured figures were recall 0.61 and precision 0.77 (pool L, v67).
- Published scanner numbers now come from the seven latest held-out rounds (pools F to L, 136 projects, scanner v57 to v67): macro precision 0.74, macro recall 0.59. They replace the earlier 12-project round (0.91 / 0.34).
- Shipped files no longer reference private internal tooling.
- ERB (Rails views) joins the supported scanner tier (held-out rounds A to I: 5 projects at the bar, 2 below). Scanner v59.
- Python desktop GUIs (Tk, Qt, wx, Kivy, Toga): widget captions, menu entries, window titles and tooltips are found. Dart text constants are found. One file that breaks the scanner is listed as skipped instead of stopping the scan (v58).
- `doctor` reports an unreachable Ollama as a warning (exit 0); `doctor --strict` makes it fail.
- `check --format github` prints one workflow error annotation per problem, like `validate --format github`.
- Web UI: a skip link, a live region that announces status messages, column scopes on table headers and reduced-motion support. Cross-origin reads need `overlay_edit`, the login routes or the translator overlay lookups. The session token file is limited to its owner on Windows too.
- Development: `scripts/test_lane.py quick|full`, a mypy error-count ratchet, `pip-audit`, a Makefile and CI on push and pull requests.
- The web server sends security headers (`X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, a limited `Content-Security-Policy`) and caps ordinary POST bodies at 4 MB; imports and uploads keep 32 MB. Unexpected errors are logged.
- The project is renamed `llm_localizator` (ADR-157): distribution, import package, command and brand. The old
  command `llm-localize`, the config filename `.llm-localize.toml`, `~/.llm_localize` and `LLM_LOCALIZE_*` keep working.

## [0.2.0] - 2026-11-14

First public release. On PyPI the distribution is `llmlocalize`. The import
package is `llm_localize` and the command is `llm-localize`. This project is not
related to the `llm-localize` package on PyPI.

### Added

- **Engines.** `llm-localize engine list|recommend|show|apply|fetch` switches the
  provider and model of every pipeline role (translate, back-translation score,
  judge, improve) in one step. Built-in engines: Claude Haiku 5.5 (no GPU, about
  $0.12 per 2,300-key locale sweep), DeepSeek, OpenAI, local Ollama profiles for
  4, 8 and 16 GB GPUs, and a hybrid of local translation with Haiku scoring.
  `recommend` picks one from your API keys and GPU size, and `fetch` downloads
  hash-checked engine files.
- **Claude Haiku 5.5 default for cloud projects**, with a calibrated Haiku
  scorer. Cloud providers stay off until you set `[privacy] allow_cloud` and a
  monthly budget.
- **Hardcoded-string scanner.** `agent-hardcoded` finds UI text that never went
  through a translation call. It reads 40 languages and file formats, eight of
  them at the "supported" tier, and reports each hit at high, medium or low
  confidence. It was measured on held-out
  open-source projects that were never used to tune it. Tiers, per-language
  support and known gaps are in [docs/scanners.md](docs/scanners.md).
  `explain-scan FILE:LINE` says why a line was or was not reported.
- `en-XX` pseudo-locale leftover hunt and a config-driven `[qa]` crawl.
- Review web UI with roles, per-locale assignments, tasks, approve-only
  publishing, translation memory and glossary editing.
- `check-keys` for CI, `agent-backlog` for coding agents, and an MCP server
  (`llmlocalize[mcp]` extra).
- A shipped browser runtime for plain JS apps (`llm-localize runtime install`).

### Changed

- The PyPI distribution name is `llmlocalize` (it was `llm-localize` in source
  checkouts). `pip install` hints in errors and docs use the new name.
