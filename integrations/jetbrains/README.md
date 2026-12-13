# LLM Localizator for JetBrains IDEs (draft)

A tool window for PhpStorm, PyCharm, WebStorm, IntelliJ IDEA and the other JetBrains IDEs (2024.3 or later): the
list of hardcoded strings (double-click to open the line, Previous / Next), Status, Validate and a button for the
review UI. It talks only to your own `llm-localizator web` server on `127.0.0.1`.

1. `pip install llm_localizator`, then in your project run `llm-localizator web` and copy the session token.
2. Install the zip: Settings, Plugins, gear icon, **Install Plugin from Disk**.
3. Open the **LLM Localizator** tool window, press **Server…** and paste the token.

## Build

```
docker run --rm -v "$PWD:/src" -w /src gradle:8.14-jdk21 gradle --no-daemon buildPlugin
```

The zip is written to `build/distributions/`.

## Status

0.1.0 builds, and its server client was run against a real review server (2026-12-11). It loads without errors in IntelliJ IDEA 2024.3 (started headless, 2026-12-12). **Its tool window has not been
clicked through yet**, and it is not on the JetBrains Marketplace.
