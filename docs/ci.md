# CI

These examples run catalogue checks only. They do not start a translation
and they are not installed as a workflow in this repository.

## Reusable GitHub Action

Composite action at [`.github/actions/check`](../.github/actions/check/action.yml):
installs `llm_localizator`, runs `validate`, and optionally `agent-hardcoded`.
No LLM calls.

```yaml
name: catalogues
on: [pull_request]
jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: wwylon/llm-localizator/.github/actions/check@v0.6.15
        with:
          # path: "."                       # directory with .llm-localize.toml
          # package: "llm_localizator==0.6.15"
          # validate-args: "--format github --strict"
          # hardcoded: "true"
          # hardcoded-args: "--format json"
          # fail-on-hardcoded: "true"       # fail on high/medium hits
```

| Input | Default | Meaning |
|-------|---------|---------|
| `path` | `.` | Working directory that contains (or is under) `.llm-localize.toml` |
| `python-version` | `3.12` | Passed to `actions/setup-python` |
| `package` | `llm_localizator` | Pip install target (pin a version in release CI) |
| `validate-args` | `--format github --strict` | Extra args for `validate` |
| `hardcoded` | `true` | Also run `agent-hardcoded` |
| `hardcoded-args` | `--format json` | Extra args for `agent-hardcoded` (add `--changed-only` on PRs) |
| `fail-on-hardcoded` | `false` | Exit non-zero when any high/medium hit is reported |

On pull requests, fetch enough history for `--changed-only` / `--since` if you use them:

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0
- uses: wwylon/llm-localizator/.github/actions/check@v0.6.15
  with:
    hardcoded-args: "--changed-only --since origin/${{ github.base_ref }} --format json"
```

## Manual workflow steps

```yaml
name: catalogues
on: [push]
jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: pip install llm_localizator
      - run: llm-localizator validate --format github --strict
      - run: llm-localizator agent-hardcoded --changed-only --format json
      # optional: fail on unused keys (needs [scan]; see scanners.md)
      # - run: llm-localizator validate --unused --strict
```

## Pull request comment

`llm-localizator validate --format github-pr` prints one Markdown summary: the status, errors and warnings per
locale, a count per check with the generic fix, and the first 20 findings. Post it with your CI's comment step, for
example `gh pr comment --body-file`. It does not estimate cloud cost; use `estimate_localization_cost` for that.

## Code Scanning (SARIF)

`validate`, `scan` and `agent-hardcoded` accept `--format sarif` and print a SARIF 2.1.0 document. Upload it so
problems show on the pull request diff:

```yaml
      - run: llm-localizator agent-hardcoded --format sarif > hardcoded.sarif
      - uses: github/codeql-action/upload-sarif@v3
        with: { sarif_file: hardcoded.sarif }
```

Each hardcoded string is a `hardcoded-string` result at its file and line; each `validate` finding uses its check
id (`V13`...) as the rule id. Findings that have no file are listed without a location.

## Localization check

`ci-templates/` has a pull-request check for GitHub Actions and GitLab. It runs
`llm-localizator run-sync --diff --exit-nonzero --no-translate`, comments with the added and
changed keys, and fails the check while strings still need translating. It never translates
(ADR-1); translation stays a queue job.

- [ci-templates/github-localization.yml](ci-templates/github-localization.yml)
- [ci-templates/gitlab-localization.yml](ci-templates/gitlab-localization.yml)

## Release report

`llm-localizator report` writes one page with a go / no-go verdict, and exits 1 only on
no-go. Attach it to the pull request or the release so reviewers who don't use the CLI can
read it:

```bash
llm-localizator report --format html --out l10n-report.html
llm-localizator report --format md --out l10n-report.md
```

In GitHub Actions, upload `l10n-report.html` as an artifact. The Markdown file also works
as a job summary (`cat l10n-report.md >> "$GITHUB_STEP_SUMMARY"`). State lives in the
data home by default, so a fresh runner reports every value as "not recorded". Use
`data_home = "project"` if CI should see provenance ([exit-codes.md](exit-codes.md#in-ci)).

## pre-commit

Hooks are published from this repo (root [`.pre-commit-hooks.yaml`](../.pre-commit-hooks.yaml)):

| Hook id | What it runs |
|---------|----------------|
| `llm-localizator-validate` | `validate --format github` |
| `llm-localizator-doctor` | `doctor` |
| `llm-localizator-hardcoded` | `agent-hardcoded --changed-only --format json` (needs git) |

```yaml
repos:
  - repo: https://github.com/wwylon/llm-localizator
    rev: v0.5.0   # pin a release tag
    hooks:
      - id: llm-localizator-validate
      # - id: llm-localizator-hardcoded
      # - id: llm-localizator-doctor
```

Or a local hook without pinning this repo:

```yaml
repos:
  - repo: local
    hooks:
      - id: llm-localizator
        name: validate catalogues
        entry: llm-localizator validate --format github
        language: system
        pass_filenames: false
```

## Two-lane workflow (ADR-107)

- **Lane A, extraction:** feature branch holding the code change and the new *source-locale*
  keys. CI: `llm-localizator scan --strict --lint-directives` and `llm-localizator check`.
- **Lane B, translation:** target-locale files only, on the bot branch (`[source_policy]
  target_branch`), opened with `llm-localizator open-pr`. Merge once `validate` and `check` pass.

Why two lanes: translation churn never blocks code review, and Lane B cannot conflict with
code. If lane A changes source text while lane B is open, the affected strings go `stale`
and are retranslated on the bot branch (ADR-61).
