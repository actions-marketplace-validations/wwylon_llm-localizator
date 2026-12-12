# Translate blog posts in CI (Hugo, Jekyll, Astro)

Copy `.llm-localize.toml` to your blog and `translate-posts.yml` to `.github/workflows/`. Add the repository secret
`ANTHROPIC_API_KEY`, and allow Actions to open pull requests (Settings, Actions, General).

Posts are read from `<dir>/en/*.md` and written to `<dir>/de/`, `<dir>/pl/` and so on. Set `[documents] dir` and
`--doc-dir` to your layout: Hugo with per-language `contentDir` uses `content`; Astro content collections use for
example `src/content/blog`. Jekyll's `_posts` has no per-language folders, so use a collection such as `_articles/en/`.

Front matter is copied unchanged (titles in it stay in English). Only changed sections are translated again, which is
why `content/.state` is committed with the translations.

This costs money: the cloud engine is billed to your API key, limited by `[budget] monthly_usd`. A GitHub runner starts empty each time, so the limit counts one run, not the whole month; also set a limit in your API account. On a self-hosted
runner with a GPU you can drop `[engine]`, `[privacy]` and `[budget]` and use a local Ollama model.

Status: the config and the command were checked with `--dry-run`; the workflow has not run on GitHub yet.
