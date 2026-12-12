# LLM Localizator for WordPress

A small admin page (Tools → LLM Localizator) for a theme or plugin you are developing. It talks to the
llm-localizator server running on the **same computer** (`llm-localizator web`), and nowhere else.

- **Coverage** and **Check translations** run the server's `status` and `validate`.
- **Push strings from .pot** reads the `.pot` file you made with `wp i18n make-pot` and sends its strings to
  `POST /api/push-strings` (namespace = your text domain). It never translates by itself.
- After translating, run `llm-localizator compile` in a terminal. It writes the `.mo`, `.l10n.php` and script
  JSON files WordPress loads (ADR-179).

Translating posts and pages is a different job: use the documents pipeline (`translate-docs`).

## Which setups work

The server only listens on `127.0.0.1`, and the plugin only accepts a loopback address. So it works when PHP
runs directly on your computer: LocalWP, MAMP, XAMPP, Laragon, Valet, Herd, or `php -S`. It does **not** work
when WordPress runs in Docker (wp-env, Docker Compose), because there `127.0.0.1` is the container.

## Install

Copy the `llm-localizator` folder into `wp-content/plugins/` and activate it. Then open Tools → LLM Localizator,
set the project name and the session token the server prints when it starts, and save. The token is stored in
the options table and never shown again.

## Status

Draft 0.1.0: **tested once in a real WordPress** (2026-12-10, WordPress on PHP 8.3 in Docker, with a forwarder
so the plugin saw a loopback server). Coverage, Check translations and Push worked; Push kept msgctxt and
multi-line strings, and a `.pot` path outside `wp-content` was refused. Security checks were done by hand: `manage_options` capability, nonce on every action,
escaped output, the token never echoed, loopback-only server address, `.pot` path kept inside `wp-content`.
The official Plugin Check (with low-severity and experimental checks) reports no errors (2026-12-10). Ready to
submit to wordpress.org: `readme.txt` is in the plugin folder; build the zip from `llm-localizator/`.

## Posts and pages (0.2.0)

Choose a post, **Send texts** (title, excerpt and each text block go to the namespace `wp-posts` as source strings),
translate them with `llm-localizator translate`, then **Create translated draft**. The original is not changed, nothing is
published, code blocks stay as written, and translated HTML is passed through `wp_kses_post`. Needs a project whose
catalogue allows a new namespace (the WordPress preset does). Tested in a real WordPress on 2026-12-11 with
hand-written translations.
