# llm-localizator/symfony-bundle (draft)

Symfony console commands that run [llm-localizator](https://github.com/wwylon/llm-localizator) in your app. They
call the `llm-localizator` command on the same machine; nothing goes to a cloud service unless you configured a
cloud engine yourself.

```
pipx install llm_localizator
php bin/console llm -- init --framework symfony --targets pl,de
```

| Command | What it does |
|---|---|
| `php bin/console llm:status [--json]` | Coverage of `translations/` per language |
| `php bin/console llm:validate [--locale=pl] [--unused]` | Broken placeholders, plural forms, markup |
| `php bin/console llm:translate [--locale=pl] [--dry-run]` | Translates missing and changed strings |
| `php bin/console llm -- <args>` | Any other llm-localizator command |

Register the bundle in `config/bundles.php` if Symfony Flex did not:

```php
LlmLocalizator\Symfony\LlmLocalizatorBundle::class => ['all' => true],
```

Optional config (`config/packages/llm_localizator.yaml`): `llm_localizator: { binary: ..., timeout: 3600 }`.

The commands run where `php bin/console` runs, so llm-localizator (and a local model) must be reachable there.

## Status

Draft 0.1.0, **not on Packagist yet**. Tested 2026-12-11 in a fresh Symfony 8.2 app in Docker: Composer installs it
and every command passes its arguments to the CLI (a stand-in script took the place of the CLI). Supports Symfony
6.4 to 8.
