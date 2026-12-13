=== LLM Localizator ===
Contributors: wwylon
Tags: translation, localization, i18n, pot, developer
Requires at least: 6.5
Tested up to: 7.2
Requires PHP: 7.4
Stable tag: 0.2.0
License: MIT
License URI: https://opensource.org/licenses/MIT

Check translation coverage and send theme or plugin strings to llm-localizator running on your own computer.

== Description ==

LLM Localizator is a developer tool for translating themes and plugins with local language models.

It adds a page under **Tools → LLM Localizator** that works with [llm-localizator](https://github.com/wwylon/llm-localizator), a free, open-source program you run on your own computer. From that page you can:

* see translation coverage for each language,
* check translations for broken placeholders, plural forms and markup,
* send the strings from your theme's or plugin's `.pot` file to llm-localizator, so they can be translated and reviewed.

After translating, the **Write language files** button writes the files WordPress loads: `.mo`, `.l10n.php` and the JSON files for scripts (the same as the `llm-localizator compile` command).

= Requirements =

This plugin needs the llm-localizator program running on the same computer as WordPress (`pipx install llm_localizator`, then `llm-localizator web`). It is meant for local development sites, such as LocalWP, MAMP or Laragon. The **Write language files** button needs llm-localizator 0.6.5 or later; with an older version, run `llm-localizator compile` instead.

= Privacy and external connections =

The plugin connects only to a loopback address (`127.0.0.1`, `localhost` or `::1`): the llm-localizator server on your own computer. It refuses any other address, so no data leaves your computer. It sends:

* the project name and the session token you enter, to identify you to your own server,
* the strings from the `.pot` file you choose, when you press "Push strings".

It does not track you, set cookies or load anything from the internet.

== Installation ==

1. Install and start llm-localizator on your computer: `pipx install llm_localizator`, then run `llm-localizator web` in your theme or plugin folder. It prints a session token.
2. Install and activate this plugin.
3. Go to **Tools → LLM Localizator**. Enter the server address (default `http://127.0.0.1:8770`), the project name, the token, the path of your `.pot` file inside `wp-content` and the text domain. Save.
4. Use **Coverage**, **Check translations** and **Push strings from .pot**. After translating, press **Write language files**.

== Frequently Asked Questions ==

= Does it work on a live (hosted) site? =

No. It talks only to a server on the same computer, so it is for local development sites.

= Does it work when WordPress runs in Docker? =

Not directly. Inside a container, `127.0.0.1` is the container, not your computer.

= Who can use the page? =

Only users who can manage options (administrators).

== Changelog ==

= 0.2.0 =
* Posts and pages: send a post's texts to your server and create a translated draft copy.

= 0.1.0 =
* First release: coverage, translation checks, pushing `.pot` strings to a local llm-localizator server, and writing the language files.
