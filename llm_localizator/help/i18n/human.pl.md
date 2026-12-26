# llm-localizator — przewodnik dla ludzi

Ten przewodnik jest dla osoby odpowiedzialnej za lokalizację aplikacji: co postanowić,
co uruchomić i jak czytać wyniki. Agenci mają własne zasady w
`llm-localizator help agent`. Ten plik wyświetlisz w każdej chwili poleceniem `llm-localizator help human`.

## Poproś swojego agenta programistycznego

Nie musisz samodzielnie wydawać każdego polecenia. Zainstaluj narzędzie raz, a potem
poproś agenta w edytorze (Cursor, Claude Code, Copilot, …), żeby zajął się podłączeniem
i sprawdzeniami. Wklej coś w rodzaju:

> llm-localizator is already installed for this project. Run
> `llm-localizator help agent` and follow that guide, then run
> `llm-localizator guide` and tell me the next step. Ask me before changing
> files, installing runtimes, starting servers, or using a cloud engine.

Wypróbuj narzędzie, zanim podłączysz aplikację: `llm-localizator demo` (szybkie testy) albo
`llm-localizator demo --web` (interfejs przeglądu na wbudowanym demo ze zrzutami ekranu).

Przewodnik dla agenta każe mu pytać, zanim dotknie Twojej aplikacji. To Ty wybierasz
języki, glosariusz, kto pisze teksty (`approach`) i co trafia do wydania.

Opcjonalnie: `llm-localizator skill install` (za Twoją zgodą) dodaje do repozytorium krótkie
umiejętności, dzięki którym agent następnym razem wybierze właściwy przepis.

## 1. Wybierz sposób lokalizacji

Uruchom `llm-localizator guide <project>` (albo otwórz `llm-localizator web`). Pierwsze pytania
dotyczą tego, jakich języków chcesz i kto pisze tłumaczenia.
`llm-localizator approach <project>` pokazuje możliwości z rekomendacją dla Twojego
komputera; `--set <id>` zapisuje wybór.

| Sposób | Wybierz, gdy | Koszt |
|---|---|---|
| `local`: lokalny model, w kolejce | Tekst prywatny, brak budżetu, dostępny GPU. | bezpłatnie; wolno (od minut do godzin) |
| `cloud`: model w chmurze z limitem wydatków | Brak GPU, dużo tekstów albo termin; tekst może opuścić komputer. | płatnie; szybko |
| `agent`: teksty pisze Twój agent programistyczny | Mało tekstów, agent już pracuje w repozytorium, brak lokalnego modelu. | tokeny agenta; bez konfiguracji modelu |
| `human`: tłumacze | Teksty prawne, marketingowe lub marki albo język, którego nie sprawdzisz. | ich czas |
| `hybrid`: szkic maszynowy, przegląd przez człowieka | Języki, które trafiają do użytkowników: szkice są szybkie, przegląd łapie błędy w jednym słowie. | mieszany |

`hybrid` to bezpieczny wybór dla wszystkiego, co czytają użytkownicy. Oceny maszynowe nie
wyłapią każdego błędu w jednym słowie (sekcja 6).

## 2. Decyzje, które podejmujesz tylko Ty

- **Które języki wydajesz** (`[locales] targets`) i które są **zamrożone**: trzymane
  tylko do sprawdzania układu, np. chiński dla długich znaków albo arabski dla zapisu od
  prawej do lewej. Domyślne uruchomienia pomijają języki zamrożone.
- **Terminy glosariusza**: zatwierdzone słowo dla każdego terminu produktu oraz
  zakazane warianty. `llm-localizator glossary-propose` podsuwa kandydatów, a
  `llm-localizator glossary-learn <project> --locale pl` proponuje reguły z poprawek, które
  ludzie i agenci zrobili więcej niż raz (zaoferuj → zapowiedź). Każdą potwierdzasz sam;
  nic nie trafia do glosariusza automatycznie.
- **Wstrzymane szkice.** Tłumaczenie z oceną poniżej `[quality] write_floor` albo
  ponowne tłumaczenie, które nie jest lepsze od obecnego, zostaje szkicem i nie jest
  zapisywane. Szkice przejrzysz w edytorze webowym (`llm-localizator draft list`) i tam je
  przyjmiesz lub odrzucisz.
- **Przegląd** krótkich etykiet i przycisków w każdym wydawanym języku.
- **Czy agent może edytować repozytorium aplikacji**, instalować środowisko uruchomieniowe
  albo uruchamiać serwer Twojej aplikacji do przeglądu stron. Agenci mają najpierw zapytać.
- **Zmiany modelu** odbywają się tylko po porównaniu modeli (`llm-localizator bakeoff`, ADR-12).

## 3. Przebieg pracy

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

`llm-localizator guide` zawsze podaje następny krok i dopasowuje go do wybranego
sposobu lokalizacji.

**Przed dużym przebiegiem i po nim.** `preview <project>` pokazuje, które teksty zostaną przetłumaczone, dlaczego i ile
najwyżej to będzie kosztować; `translate <project> --preview ID` tłumaczy potem dokładnie te teksty. `undo <project> --run last`
pokazuje, co zmienił ostatni przebieg, a `--confirm` przywraca dawne teksty. To, co ludzie zmienili później, zostaje. Oba
polecenia są też w aplikacji webowej.

## 4. Jak czytać wyniki

**`check-keys`.**
- `missing`: kod używa klucza, którego brakuje w `en.json`; strona pokazuje surowy klucz.
- `unused`: klucz w `en.json`, którego nic nie używa.
- `stale en-XX`: uruchom `llm-localizator pseudo <project> --locale en-XX`.

**`check-roundtrip`.** Zapis tłumaczenia musi zachować komentarze, kolejność i całą inną zawartość plików z tekstami.
- `loses`: ten plik nie jest zapisywany, dopóki nie zdecydujesz. Inne pliki działają jak zwykle. Zmień plik albo
  zaakceptuj stratę przez `[catalog] allow_lossy_writes = true`.
- `info … kept but not translated`: format zawiera reguły, których narzędzie nie umie przetłumaczyć; zostają bez zmian.
- `plural` (czeski, słowacki): starsza wersja zapisała złą formę liczby mnogiej. Przetłumacz te teksty ponownie.

**`validate`.** Błędy blokują wydanie; ostrzeżenia warto przejrzeć.

| Kod | Waga | Co oznacza |
|---|---|---|
| V01 | błąd | brak klucza w języku (dla języków zamrożonych to normalne) |
| V03 | błąd | brak form liczby mnogiej dla języka (polski potrzebuje one, few, many, other) |
| V04 | błąd | użyto zakazanego wariantu z glosariusza albo całej etykiecie brakuje zatwierdzonego słowa |
| V13 | ostrzeżenie | w zdaniu brakuje zatwierdzonego terminu z glosariusza |
| V43 | błąd | tłumaczenie jest ujęte w cudzysłów |
| V46 | błąd | krótka etykieta dostała w odpowiedzi długie zdanie (model powtórzył instrukcje) |
| V47 | błąd | zmieniła się struktura ICU (`select` stał się `plural` albo zniknęła gałąź) |
| V48 | ostrzeżenie | jeden termin glosariusza jest tłumaczony w aplikacji na kilka sposobów |
| V49 | błąd | opis aplikacji przedostał się do tłumaczenia |
| V50 | błąd | znaczniki, których nie ma w źródle (`**`, odwrotne apostrofy), albo tekst przeniesiony poza komunikat ICU |
| V51 | błąd | pominięto lub rozpisano słownie symbol na początku (`~`, `≈`, `<`) |

**Zrzuty ekranu** (Uruchomienia → Zrzuty ekranu albo `capture-screens <project>`): każdy tekst zaznaczony ramką na stronie, na której jest używany, w każdym języku. Otwórz zrzut, aby zobaczyć wszystkie jego teksty; czerwone ramki to tłumaczenia, które się nie mieszczą (ucięte, wystające, w większej liczbie wierszy niż po angielsku). Problemy obecne już po angielsku to sprawa projektu, nie tłumaczenia. Stan podaje polecenie `improve --keys` dla tekstów do skrócenia. W edytorze te same ramki pokazuje *Gdzie jest używany ten tekst*. Kliknij ramkę lub tekst na zrzucie, aby poprawić tłumaczenie od razu w tym miejscu; *Wygeneruj ponownie* robi zrzut strony jeszcze raz (od razu albo po trwającym przechwytywaniu), a *Dodaj tytuł i opis* nazywa ekran dla wszystkich.

**Tryb lokalizacji** (aplikacje w czystym JavaScript z dostarczanym runtime, na localhost): naciśnij *Ctrl+Shift+L* lub kliknij okrągły przycisk *Aa* w działającej aplikacji, raz kliknij *Połącz*, a potem kliknij dowolny tekst, aby poprawić go na miejscu (Enter zapisuje). Wybierz *Na drugim ekranie*, aby otworzyć go w edytorze na drugim monitorze z zaznaczonym *Podążaj za aplikacją*. Pomarańczowe podkreślenie oznacza, że poprawka jest zapisana, ale aplikacja serwuje jeszcze starszą kopię (zainstalowany pakiet lub build); zmienia się na zielone, gdy aplikacja ją pokaże. Konfiguracja: `docs/web-runtime.md`.

**Raport z przeglądu stron (crawl)** (`~/.llm_localize/data/<name>/qa/<ts>/index.md`):
- **Pozostałości**: tekst wciąż po angielsku w trybie en-XX. Wiersze oznaczone *dynamic* nie
  pochodzą z kodu źródłowego; przychodzą z serwera lub API albo są danymi użytkownika.
- **Układ**, dla każdej strony po arabsku i po chińsku:
  - kierunek tekstu;
  - obcięty lub wychodzący poza ekran tekst;
  - zrzut całej strony. Obejrzyj go: tekst o mieszanym kierunku nie jest mierzony
    automatycznie.

Aby skonfigurować przegląd stron, opisz aplikację raz w `[qa]` (`docs/configuration.md#qa`):
bazowy adres URL, strony, sposób zmiany języka na stronie i polecenie, które ją uruchamia.

### Przegląd w arkuszu kalkulacyjnym

```bash
llm-localizator review-risk <project> --locale pl --format csv   # save the output as review.csv
# fill the decision column: keep, suggestion (take the judge's), or your own text
llm-localizator import-review <project> review.csv --locale pl --dry-run
llm-localizator import-review <project> review.csv --locale pl
```

Każdy wiersz przechodzi te same sprawdzenia co `set` i jest oznaczany jako edycja człowieka.

### Zanim wydasz język

- [ ] Glosariusz potwierdzony: terminy produktu zatwierdzone, propozycje `glossary-learn` rozstrzygnięte.
- [ ] `llm-localizator review-risk <project> --locale pl`: przeczytany każdy wiersz wysokiego ryzyka.
- [ ] `llm-localizator cycle <project>` nie zgłasza błędów walidacji dla tego języka.
- [ ] Krótkie etykiety i przyciski przeczytała osoba znająca język (sekcja 6).
- [ ] Przegląd en-XX nie pokazuje angielskiego poza nazwami, danymi i jednostkami.
- [ ] Układ sprawdzony na stronie Zrzuty ekranu (*Tylko z problemami układu*) w każdym wydawanym języku.
- [ ] Polecenia CI z sekcji 5 przechodzą.

## 5. Utrzymanie w CI

**Akcja GitHub wielokrotnego użytku** (bez LLM) — przypnij tag wydania:

```yaml
- uses: actions/checkout@v4
- uses: wwylon/llm-localizator/.github/actions/check@v0.6.15
  with:
    # fail-on-hardcoded: "true"
    # hardcoded-args: "--changed-only --format json"
```

**pre-commit** (plik `.pre-commit-hooks.yaml` w katalogu głównym repozytorium llm-localizator):

```yaml
repos:
  - repo: https://github.com/wwylon/llm-localizator
    rev: v0.6.15
    hooks:
      - id: llm-localizator-validate
      # - id: llm-localizator-hardcoded   # --changed-only; needs git
      # - id: llm-localizator-doctor
```

Albo dodaj te polecenia do testów aplikacji. Każde kończy się kodem niezerowym przy problemie:

```bash
llm-localizator validate <project>        # 1 = errors, 2 = warnings only (--strict: warnings fail too)
llm-localizator validate <project> --changed-only   # only namespaces touching git changes
llm-localizator agent-hardcoded <project> --changed-only --format json
llm-localizator runtime check <project>   # the shipped i18n.js is current and unedited
llm-localizator check-keys <project>      # no missing keys, en-XX not stale
llm-localizator check-roundtrip <project> # 1 = saving would lose something in a message file
```

Wszystkie parametry i przepływy dwutorowe: `docs/ci.md`. Krok CI, który ma tolerować
ostrzeżenia, traktuje kod wyjścia 2 jako sukces.

W interfejsie webowym te same opcje są w Ops → validate / scan / agent-hardcoded
(**Changed only**, **Since**, **Paths**) oraz na stronie Hardcoded strings (**Changed
files only**).

## 6. Znane pułapki

- **Błędy w jednym słowie przechodzą ocenę.** „Zmniejsz” zamiast „powiększ” i
  „Zrzutka” zamiast „Odrzuć” dostały wysokie oceny. Krótkie etykiety czytaj sam.
- **Nieaktualny en-XX** sprawia, że klucze wyglądają na wpisane na sztywno. Wygeneruj go
  ponownie, gdy `en.json` się powiększy.
- **Języki zamrożone** pokazują wiele błędów V01 „missing”. To normalne; służą do sprawdzania
  układu.
- **Tekstów z serwera nie ma w Twoich katalogach.** Komunikaty API pojawiają się w raporcie
  jako *dynamic* i wymagają zmiany na serwerze.
- **„… is not written: saving would lose …”** Zadanie pomija ten plik i kończy się kodem 1; pozostałe pliki są zapisywane.
  Zobacz `check-roundtrip` w sekcji 4.
- **Budżet chmury kończy się w trakcie zadania.** Gotowe teksty są zapisane; reszta czeka na następne uruchomienie.

## 7. Gdzie co jest

- Ustawienia: `.llm-localize.toml` w repozytorium aplikacji. Opis wszystkich pól jest w
  `docs/configuration.md`.
- Stan, oceny, historia i raporty są w `~/.llm_localize/data/<name>/`.
  Do repozytorium aplikacji trafiają tylko katalogi tłumaczeń oraz, jeśli go zainstalujesz,
  `i18n.js`.
- Przenoszenie projektów na inny komputer: `llm-localizator pack`, a tam
  `unpack`. Zobacz `docs/moving-projects.md`.
