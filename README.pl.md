# llm-localizator

[English](README.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · **Polski** · [العربية](README.ar.md)

<p align="center"><img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/logo-512.png" width="96" alt="llm_localizator logo"></p>

<!-- mcp-name: io.github.wwylon/llm-localizator -->

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/wwylon/llm-localizator/blob/main/LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
[![PyPI: llm_localizator](https://img.shields.io/pypi/v/llm_localizator.svg)](https://pypi.org/project/llm_localizator/)

**Twoja aplikacja w każdym języku. Sprawdzona przed wydaniem.**

llm-localizator znajduje teksty interfejsu, których twój kod zapomniał przetłumaczyć, tłumaczy je na twoim własnym GPU
(albo przez Claude, GPT lub DeepSeek na twoim kluczu) i blokuje w CI zepsute placeholdery oraz formy liczby mnogiej.
Twój agent kodujący wykonuje większość pracy przez MCP, a ty zatwierdzasz wyniki w lokalnym panelu przeglądu.

Teksty wpisane na stałe w kodzie przechodzą przez review niezauważone, zwykłe tłumaczenie LLM psuje `{placeholders}`
i formy liczby mnogiej ICU, a dłuższa niemiecka etykieta pokazuje się ucięta dopiero na produkcji. llm-localizator
wypisuje pierwsze, blokuje w CI bez udziału modelu drugie i oznacza trzecie na podstawie zrzutów ekranu (jako ostrzeżenie).

```bash
pip install llm_localizator
llm-localizator init && llm-localizator translate --locales de && llm-localizator web
```

Pierwszy efekt na trzy sposoby (te same operacje pod spodem):

```text
CLI  llm-localizator agent-hardcoded   # list UI text that never went through t()
MCP  llm-localizator mcp               # the same operations as tools for Cursor or Claude Code
Web  llm-localizator web               # review UI on http://127.0.0.1:8770, no account, no upload
```

Strona: [llm-localizator.dev](https://llm-localizator.dev/pl/). Na PyPI pakiet nazywa się `llm_localizator`
(bez związku z `llm-localize` na PyPI). Polecenie: `llm-localizator`. Jeśli oszczędza ci czas, ⭐ pomaga innym go znaleźć.

![llm-localizator demo](https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/demo.gif)

Twoje katalogi, glosariusz i notatki kontekstowe zostają w twoim repozytorium. llm-localizator czyta je i zapisuje
tłumaczenia z powrotem pod ścieżkami, które skonfigurujesz. Bez opłat SaaS za stanowisko ani za słowo.

<p align="center">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-review.png" width="400" alt="Review UI">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-hardcoded.png" width="400" alt="Hardcoded findings">
</p>
<p align="center">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-screens.png" width="400" alt="Screenshot of a page with every string boxed and listed">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-engine.png" width="400" alt="Engine picker">
</p>

## Dlaczego

- **Wyszukiwarka tekstów wpisanych na stałe, która sama mierzy swoją skuteczność.** `agent-hardcoded` wypisuje teksty
  interfejsu, które nigdy nie przeszły przez wywołanie tłumaczenia, z pewnością wysoką, średnią lub niską dla każdego
  trafienia. Jest testowana na odłożonych projektach open source, których nigdy nie użyto do jej strojenia, a oznaczenia
  wykonano w ciemno (labelled blind). W siedmiu ostatnich rundach na danych odłożonych (136 projektów, 2026-11)
  **precyzja makro wyniosła 0,74** (narzędzie dostrojono pod czystą listę roboczą, a nie pod szum fałszywych alarmów),
  a czułość makro 0,59 (około trzech na pięć oznaczonych tekstów zostaje znalezionych; spodziewaj się braków i korzystaj
  z poziomów pewności). JavaScript, TSX, HTML, Vue, Svelte, Astro, ERB, pliki UI w XML i sceny Godot mają poziom
  **wspierany**; 40 języków i formatów jest skanowanych we wszystkich. Poziomy, liczby i znane luki:
  [docs/scanners.md](docs/scanners.md). `explain-scan FILE:LINE` wyjaśnia, dlaczego dana linia została zgłoszona
  lub nie.

  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/scanner-accuracy.svg" width="640" alt="Scanner precision and recall on the seven latest held-out rounds: precision 0.65, 0.70, 0.75, 0.80, 0.84, 0.79 and 0.77, recall 0.59, 0.67, 0.59, 0.68, 0.47, 0.51 and 0.61">
- **Lokalne studio lokalizacji, a nie przeglądarka różnic.** Tłumaczenia obok siebie, role, przypisania do języków,
  zadania z terminami, publikacja wymagająca wyłącznie zatwierdzenia, pamięć tłumaczeń, edycja glosariusza, historia
  i wyniki tłumaczenia zwrotnego (back-translation) — na loopbacku, bez konta, bez wysyłania danych. Zmiany zapisują się
  z powrotem w twoich 18 natywnych formatach katalogów.
- **Zrzut ekranu każdego tekstu, w każdym języku.** `capture-screens` nadaje każdemu tekstowi niewidoczny identyfikator
  w testowym języku en-XX, otwiera twoje strony w przeglądarce i obrysowuje każdy tekst tam, gdzie się pojawia, osobno
  dla każdego języka. Oznacza tłumaczenia, które się nie mieszczą (ucięte, wystające, zawijające się bardziej niż
  angielski). Uruchomienia można ograniczyć do wybranych stron, zatrzymać, wznowić lub odświeżyć tylko dla nowych
  tekstów. Recenzenci widzą obrysowania w edytorze i w galerii; zewnętrzni tłumacze dostają je w archiwum zip eksportu
  z podglądem offline: [docs/cli.md](docs/cli.md#capture-screens).
- **Wybierz silnik dopasowany do budżetu i sprzętu.** Claude Haiku 5.5 obsługuje każdą rolę bez GPU, za około 0,12 USD
  na przebieg locale'a obejmujący 2300 kluczy; DeepSeek i OpenAI są również wbudowane; lokalne profile Ollama są dobrane
  do kart GPU 4, 8 i 16 GB i nic nie kosztują. `llm-localizator engine recommend` wybiera silnik na podstawie twoich
  kluczy API i GPU.
- **Stworzony z myślą o automatyzacji.** Każde polecenie działa z CLI i z interfejsu webowego. Długie przebiegi
  tłumaczenia mogą iść przez [tqdaemon](#zalecane-uruchamiaj-długie-zadania-przez-tqdaemon), `check-keys` i `validate`
  bramkują CI bez modelu, a `agent-backlog` wraz z serwerem MCP dają agentom kodującym gotowe do wklejenia zadania.

## Szybki start

```bash
pip install llm_localizator
cd your-project
llm-localizator engine recommend     # which engine fits this machine
llm-localizator init                 # write .llm-localize.toml
llm-localizator translate            # translate missing and stale keys
llm-localizator validate             # placeholders, plurals, glossary (no model)
llm-localizator web                  # review UI on http://127.0.0.1:8770
```

Nie wiesz, co dalej? `llm-localizator guide` wypisuje listę kontrolną i następne polecenie.
Szczegóły: [docs/getting-started.md](docs/getting-started.md). Wypróbuj dołączone demo bez podpinania własnego
repozytorium: `llm-localizator demo` (lub `demo --web`). Fikstura:
[`examples/demo-app/`](examples/demo-app/).
Nic nie trzeba instalować lokalnie: [otwórz szybki start w Colab](https://colab.research.google.com/github/wwylon/llm-localizator/blob/main/examples/colab/quickstart.ipynb)
(działa we własnej sesji Google).

CI: gotowa do ponownego użycia Action oraz haki pre-commit — [docs/ci.md](docs/ci.md). Przy brudnym drzewie
`agent-hardcoded --changed-only` / `validate --changed-only` ograniczają pracę do plików zmienionych w git.

### Zapytaj swojego agenta kodującego

Większość CLI możesz pominąć. Po instalacji wklej poniższe do agenta w swoim edytorze:

> Zainstaluj llm-localizator dla tego projektu (`pip install llm_localizator`).
> Uruchom `llm-localizator skill install` (za moją zgodą), a potem wykonaj
> `llm-localizator help agent`. Opcjonalnie najpierw wypróbuj `llm-localizator demo`.
> Uruchom `llm-localizator guide` i powiedz mi, jaki jest następny krok. Pytaj mnie, zanim
> zmienisz pliki, zainstalujesz runtime'y, uruchomisz serwery lub użyjesz silnika chmurowego.
> Dla MCP: `llm-localizator mcp` (zob. docs/agents.md).

Przewodniki: [dla ludzi](docs/operator-guide.md) · [dla agentów](docs/agents.md) ·
[dla agentów kodujących (strona)](https://llm-localizator.dev/for-coding-agents/).

Lokalne silniki wymagają [Ollama](https://ollama.com): zainstaluj ją, uruchom `ollama serve`, a następnie
wykonaj `ollama pull` dla modelu, który wskazuje silnik.

### Zalecane: uruchamiaj długie zadania przez tqdaemon

Pełny przebieg tłumaczenia na lokalnym modelu może trwać godzinami. Zalecamy instalację
**[tqdaemon](https://tqdaemon.dev/)** — naszej darmowej kolejki zadań dla stacji roboczych na licencji MIT — do jego
uruchamiania. Uruchamia każde zadanie dopiero wtedy, gdy jest wystarczająco dużo pamięci RAM i GPU, więc przebieg nigdy
nie koliduje z twoją inną pracą na GPU. Uruchomienia działają dalej po zamknięciu terminala, a śledzić je można
w panelu webowym tqdaemon, w CLI `tq` lub na stronie **Queue** tej aplikacji.

```bash
pip install tqdaemon
tq start                             # start the daemon
llm-localizator init --taskqueue     # write the queue blueprints for this project
llm-localizator translate            # now queued; `tq status` to watch
```

**Silniki chmurowe a tqdaemon:** ustaw klucz API (np. `ANTHROPIC_API_KEY`) globalnie, jako trwałą zmienną
użytkownika, a nie tylko w bieżącym terminalu. Zadania w kolejce dostają środowisko procesu tqdaemon, więc po
ustawieniu lub zmianie klucza uruchom go ponownie z nowego terminala (`tq restart`; polecenie odmówi, gdy zadania są
w toku). [Jak ustawić klucz](docs/configuration.md#setting-an-api-key).

tqdaemon jest opcjonalny: bez niego każde polecenie działa na pierwszym planie. Kolejkuje też inne ciężkie zadania
na twojej maszynie, takie jak trening, skrypty wsadowe czy agenci AI. Szczegóły konfiguracji:
[docs/taskqueue-integration.md](docs/taskqueue-integration.md) ·
[GitHub](https://github.com/wwylon/tqdaemon) · [PyPI](https://pypi.org/project/tqdaemon/).

## GitHub Action

Sprawdzaj tłumaczenia przy każdym pull requeście, bez wywołań modelu. W `.github/workflows/translations.yml`:

```yaml
name: translations
on: [pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: wwylon/llm-localizator@v0.6.7
```

Repozytorium potrzebuje pliku `.llm-localize.toml` (`llm-localizator init`). Zadanie kończy się błędem przy błędach
i ostrzeżeniach w katalogach; teksty wpisane na stałe są tylko raportowane, chyba że ustawisz `fail-on-hardcoded`.
Parametry wejściowe: [docs/ci.md](docs/ci.md).

## Silniki

| Silnik | Działa na | Status | Uwagi |
|--------|-----------|--------|-------|
| `local-8gb` | Ollama, ~6 GB VRAM | Sprawdzony (benchmark) | aya-expanse:8b; najwyższe wyniki dla większości języków; **licencja niekomercyjna** |
| `local-4gb` | Ollama, GPU 4 GB | Sprawdzony (benchmark) | translategemma:4b; mocny dla FR, AR, TH, VI |
| `local-16gb` | Ollama, ~10 GB VRAM | Podgląd | aya tłumaczy (**licencja niekomercyjna**); qwen2.5:14b daje wyniki i się poprawia |
| `hybrid-local-haiku` | Ollama + chmura | Podgląd | aya tłumaczy (**licencja niekomercyjna**); ocena przez Haiku |
| `claude-haiku` | Chmura, bez GPU | Chmura (BYOK) | ~0,12 USD za przebieg locale'a z 2300 kluczami |
| `deepseek` | Chmura, bez GPU | Podgląd | Dobre wyniki BT w teście dymnym dla języka polskiego |
| `openai` | Chmura, bez GPU | Podgląd | Jeszcze nie porównany w tym pipeline'ie |

`aya-expanse:8b` ma licencję CC-BY-NC 4.0: nie używaj go w produktach komercyjnych bez zgody Cohere.
Sprawdź licencję każdego wybranego modelu.

`llm-localizator engine list` pokazuje status dowodów każdego silnika i to, czy ta maszyna może go uruchomić.
Silniki chmurowe nigdy nie włączają chmury same z siebie: potrzebują `[privacy] allow_cloud = true` oraz
miesięcznego budżetu. Zob. [docs/providers.md](docs/providers.md).

## Formaty

JSON (zagnieżdżony i płaski: i18next, next-intl, react-intl, vue-i18n), YAML (Rails), gettext `.po`,
Flutter `.arb`, Android XML, iOS `.strings` / `.stringsdict` / `.xcstrings`, XLIFF, `.resx`,
Java `.properties`, Qt `.ts`, tablice Laravel i PHP, go-i18n, komunikaty rozszerzeń Chrome oraz CSV.
ICU jest modelem wymiany, więc walidacja i prompty widzą jeden kształt, niezależnie od tego, co leży na dysku:
[docs/catalog-adapters.md](docs/catalog-adapters.md).

## Co dalej

Śledzone na [publicznej mapie drogowej](https://llm-localizator.dev/roadmap/). Najważniejsze:

| Priorytet | Pozycja |
|-----------|---------|
| Wydane (dystrybucja) | GitHub Action (`.github/actions/check`), haki pre-commit, `llms-full.txt`, `--changed-only` / `--paths`, CLI `demo` |
| Dystrybucja | Wpisy w katalogach MCP |
| Produkt | Diagnostyka LSP (wyjście SARIF już jest wydane), `gc` nieużywanych kluczy, wspomagana ekstrakcja (tylko proponowana poprawka, bez cichego przepisywania źródła), dopracowanie nakładek, zbieranie kontekstu (zrzuty ekranu i kontekst na ekranie wydane; użycie w promptach za testem porównawczym), adapter docs/MDX, czytelność stylebooka, UX triażu QE, samodzielne pliki binarne |
| Dostarczanie | Lokalny kompilator paczek OTA dla *twojego* S3/R2/Pages (bez hostowanego CDN); synchronizacja z Figmą pozostaje wstrzymana |
| Później | Łączenie kluczy między platformami, izolacja gałęzi, lint formatu locale, zabezpieczenia RTL/BiDi, warianty formalności |

## Dokumentacja

| Odbiorcy | Dokument |
|----------|----------|
| **Dla ludzi** (decyzje, przegląd, CI) | [docs/operator-guide.md](docs/operator-guide.md) · `llm-localizator help human` |
| **Dla agentów** (zasady, przepisy, MCP) | [docs/agents.md](docs/agents.md) · `llm-localizator help agent` |
| Pierwszy projekt, krok po kroku | [docs/getting-started.md](docs/getting-started.md) |

| Temat | Dokument |
|-------|----------|
| Słowa używane w dokumentacji | [docs/concepts.md](docs/concepts.md) |
| Projekt, który ma już tłumaczenia | [docs/existing-project.md](docs/existing-project.md) |
| Coś poszło nie tak | [docs/troubleshooting.md](docs/troubleshooting.md) |
| Koszt chmury i budżet | [docs/cost-and-budget.md](docs/cost-and-budget.md) |
| Kody wyjścia (skrypty i CI) | [docs/exit-codes.md](docs/exit-codes.md) |
| Kontrakt agenta (JSON, bezpieczne polecenia) | [docs/agent-contract.md](docs/agent-contract.md) |
| Każde polecenie i flaga | [docs/cli.md](docs/cli.md) |
| Dokumentacja `.llm-localize.toml` | [docs/configuration.md](docs/configuration.md) |
| Skaner tekstów wpisanych na stałe | [docs/scanners.md](docs/scanners.md) |
| Zrzuty ekranu dla każdego tekstu i kontrole układu | [docs/cli.md#capture-screens](docs/cli.md#capture-screens) |
| Co sprawdza każda reguła walidacji | [docs/validation-rules.md](docs/validation-rules.md) |
| Formaty katalogów i mostkowanie liczby mnogiej | [docs/catalog-adapters.md](docs/catalog-adapters.md) |
| Dostawcy i silniki | [docs/providers.md](docs/providers.md) |
| Interfejs webowy | [docs/web.md](docs/web.md) |
| Tworzenie kopii zapasowych projektów lub przenoszenie ich na inny komputer (`pack` / `unpack`) | [docs/moving-projects.md](docs/moving-projects.md) |
| Wypróbuj bez projektu: `llm-localizator demo --web` | [docs/getting-started.md](docs/getting-started.md#try-the-demo-first) |
| Integracja z CI | [docs/ci.md](docs/ci.md) |
| Rozszerzenie VS Code i węzeł n8n (wersje robocze) | [docs/integrations.md](docs/integrations.md) |
| Runtime przeglądarkowy dla zwykłych aplikacji JS | [docs/web-runtime.md](docs/web-runtime.md) |
| Integracja z kolejką (tqdaemon) | [docs/taskqueue-integration.md](docs/taskqueue-integration.md) |
| Wybór i porównywanie modeli | [docs/model-evaluation.md](docs/model-evaluation.md) |
| Decyzje projektowe | [docs/decisions/](docs/decisions/README.md) |

## Przejrzystość

- Brak telemetrii i brak połączeń do domu. `validate`, `scan`, `status`, `check-keys` i `agent-hardcoded` to obliczenia
  lokalne, bez dostępu do sieci.
- Tekst opuszcza twój komputer tylko wtedy, gdy wybierzesz silnik chmurowy i włączysz go przez
  `[privacy] allow_cloud = true` oraz budżet. Klucze API są odczytywane ze zmiennych środowiskowych.
- Serwer przeglądu wiąże się z `127.0.0.1` i wymaga tokenu sesji przy każdym zapisie. Zob. [SECURITY.md](SECURITY.md).

## Współtworzenie

Zgłoszenia i pull requesty są mile widziane: [CONTRIBUTING.md](CONTRIBUTING.md). Domyślny przebieg testów jest
hermetyczny (bez modelu, bez GPU, bez sieci): `uv run pytest`.

## Licencja

[MIT](LICENSE)

## Weryfikacja

```bash
uv run pytest
```
