# Editor, library and workflow integrations

## Framework presets

`llm-localizator init --framework <name>` sets a project up the way its i18n library expects, in one step:

| Preset | Message files | Code scanned | Translate helpers it knows |
|---|---|---|---|
| `next-intl` | `messages/{locale}/{namespace}.json` | `app`, `src`, `components` | `useTranslations`, `t()` |
| `react-i18next` | `public/locales/{locale}/{namespace}.json` | `src` | `t()`, `i18n.t()` |
| `vue-i18n` | `src/locales/{locale}.json` (nested keys) | `src` | `t()`, `$t()`, `tc()`, `$tc()` |
| `laravel` | `lang/{locale}/{namespace}.php` and `lang/{locale}.json` (namespace `_json`) | `app`, `resources/views` | `__()`, `trans()`, `trans_choice()`, `@lang` |
| `wordpress` | `languages/{text-domain}-{locale}.po` | the theme or plugin folder | `__()`, `_e()`, `_x()`, `_n()`, `esc_html__()` and the other escaping helpers |
| `hugo` | `i18n/{locale}.toml` | `layouts`, `themes` | `{{ T "key" }}`, `{{ i18n "key" }}` |
| `nuxt-i18n` | `i18n/locales/{locale}.json` (nested keys) | `pages`, `components`, `layouts`, `app` | `$t()`, `t()` |
| `svelte-i18n` | `src/locales/{locale}.json` (nested keys) | `src` | `$_()`, `$t()`, `$format()` |
| `angular` | `src/assets/i18n/{locale}.json` (ngx-translate) | `src` | `'key' \| translate`, `translate.instant()` |
| `lingui` | `src/locales/{locale}/messages.po` | `src` | `` t`…` ``, `<Trans>…</Trans>` |
| `paraglide` | `messages/{locale}.json` | `src` | `m.key()` |
| `astro` | `messages/{locale}.json` (Paraglide layout) | `src` | `m.key()` |
| `symfony` | `translations/{domain}.{locale}.yaml` | `templates`, `src` | `'key'\|trans`, `$translator->trans()` |
| `jekyll` | `_data/i18n/{locale}.yml` | the site folder | `{{ site.data.i18n[page.lang].key }}` |
| `ghost` | `locales/{locale}.json` (sentences as keys) | the theme folder | `{{t "Read more"}}` |
| `django` | `locale/{locale}/LC_MESSAGES/{domain}.po` | the project folder | `_()`, `gettext()`, `{% translate %}`, `{% trans %}` |
| `flask` | `translations/{locale}/LC_MESSAGES/{domain}.po` (Flask-Babel) | the project folder | `_()`, `gettext()`, `lazy_gettext()` |

For Angular's built-in i18n (XLIFF), use `init --format xliff --path 'src/locale/messages.{locale}.xlf'` instead.

```
llm-localizator init --framework laravel --targets pl,de
```

Text that already goes through one of those helpers is not reported as hardcoded. WordPress reads compiled files:
after translating, run `llm-localizator compile` (writes `.mo`, `.l10n.php` and the script JSON files). Small sample apps for every preset are in
`examples/frameworks/`. The scanner also records which keys the code uses, so `validate --unused` works for
every preset.

## Add-ons for your local server

Two small add-ons talk to your own `llm-localizator web` server. Both are on npm (`@llm-localizator/vite`,
`@llm-localizator/i18next-backend`). Nothing leaves your computer: the server listens on the
loopback address (`127.0.0.1`).

Start the server and copy the session token it prints:

```
llm-localizator web --port 8770 --no-browser
```

### VS Code extension

Find texts that are written directly in your code, open each one in the editor, and check the rest of the
translation, without leaving VS Code. Source: `integrations/vscode/`. Install from the `.vsix` file:

```
code --install-extension llm-localizator-0.1.0.vsix
```

| Command | What it does |
|---|---|
| **Set Session Token** | Stores the token in VS Code's secret storage. |
| **Hardcoded Strings** | Lists hardcoded texts by file. Click a row to open the line. `Alt+F8` and `Shift+Alt+F8` go to the next and previous text. |
| **Status** / **Validate Catalogues** | Print coverage and validation problems in the output panel. |
| **Select Project** | Chooses the project. The extension first picks the project whose folder matches the open folder (`GET /api/projects` returns each project's `root`). |
| **Open Review UI** | Opens the review screen in your browser. |

When the open folder is not a project yet, the extension offers **Create a project from this folder**. It shows what
it found first (`POST /api/projects/add` without `confirm`) and writes only after you agree. A folder with no
message files is set up scan-only. Step-by-step instructions are in `integrations/vscode/README.md`.

### n8n community node

Runs operations from n8n workflows against the same server. Source: `integrations/n8n/`. n8n must run on the same
machine as the server, or reach it through a tunnel you set up.

| Operation | Endpoint | Notes |
|---|---|---|
| Run Operation | `POST /api/ops/<command>` | For example `status` or `validate`. A check that finds problems returns `ok: false` and does not fail the step. |
| Push Strings | `POST /api/push-strings` | Updates source text and marks translations stale. It never translates (ADR-40). |
| Get Bundle | `GET /api/bundle` | Reads the compiled bundle. |

Credentials are the server's base URL (default `http://127.0.0.1:8770`) and the startup token.

### Vite plugin and i18next backend (on npm)

Live translations in your app while you develop. Source: `integrations/vite/` and `integrations/i18next-backend/`.

- `@llm-localizator/vite` serves `/__llm-localizator/bundle/<locale>/<namespace>` from the Vite dev server by
  reading `GET /api/bundle`. The browser never calls the local server directly. When a translation changes in the
  review UI, the plugin sends the HMR event `llm-localizator:update`. It can also push your source file to
  `POST /api/push-strings` on save. That needs the token in `LLM_LOCALIZATOR_TOKEN`, and the token is never sent
  to the browser.
- `@llm-localizator/i18next-backend` loads from that route in dev, and from `/locales/{{lng}}/{{ns}}.json` in
  production.

Both do nothing in `vite build`. Both accept only loopback addresses (ADR-181). Both ran once in a real Vite 7 + React app: a changed translation showed in the page
without a reload. Neither is published to npm yet.

### Next.js (npm), Laravel (Packagist) and WordPress (in review)

Details and status are in each folder's README (ADR-183).

- **`@llm-localizator/next`** (`integrations/next/`) is a next-intl message loader. In development it reads
  `GET /api/bundle` from the Next.js server, so an edited string shows on the next page load. In production it
  uses your static files. Ran once in a real Next.js 15 app.
- **`llm-localizator/laravel`** (`integrations/laravel/`) adds artisan commands: `llm:status`, `llm:validate`,
  `llm:translate`, and `llm <args>` for everything else. They run the `llm-localizator` command in your app
  folder.
- **WordPress plugin** (`integrations/wordpress/`) adds a Tools page: coverage, checks, and pushing strings from
  a `.pot` file to your local server. After translating, run `llm-localizator compile`.

The two PHP packages only work when PHP runs on the same computer as llm-localizator (LocalWP, MAMP, Herd,
Valet, `php artisan serve`), not inside Docker. Both ran once in real apps (WordPress, Laravel 13). `@llm-localizator/next` is on npm and `llm-localizator/laravel` on Packagist; the WordPress plugin is waiting for review on wordpress.org.

## Drafts: Symfony, JetBrains, Docker, CI examples

Not yet published to their registries; each folder's README says what was tested.

| What | Where |
|---|---|
| Symfony bundle (`llm:status`, `llm:validate`, `llm:translate`) | `integrations/symfony/` |
| JetBrains IDE plugin | `integrations/jetbrains/` |
| WordPress posts and pages (plugin 0.2.0) | `integrations/wordpress/` |
| Translate blog posts in GitHub Actions | `examples/ci/blog/` |
| GitLab CI component | `examples/ci/gitlab/` |
| Docker image | `packaging/docker/` |
| Scoop manifest | `packaging/scoop/` |

## Code Scanning (SARIF)

`validate`, `scan` and `agent-hardcoded` accept `--format sarif`. See [ci.md](ci.md#code-scanning-sarif).
