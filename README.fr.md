# llm-localizator

[English](README.md) · [Deutsch](README.de.md) · **Français** · [Polski](README.pl.md) · [العربية](README.ar.md)

<!-- mcp-name: io.github.wwylon/llm-localizator -->

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/wwylon/llm-localizator/blob/main/LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
[![PyPI: llm_localizator](https://img.shields.io/pypi/v/llm_localizator.svg)](https://pypi.org/project/llm_localizator/)

**Votre application, dans toutes les langues. Relue avant sa mise en ligne.**

llm-localizator repère les textes de l'interface que votre code a oublié de traduire, les traduit sur votre
propre GPU (ou avec Claude, GPT ou DeepSeek, avec votre propre clé) et bloque en CI les espaces réservés et
les pluriels cassés. Votre agent de code fait l'essentiel via MCP ; vous validez dans une interface de relecture locale.

```bash
pip install llm_localizator
llm-localizator init && llm-localizator translate --locales de && llm-localizator web
```

Le premier gain, sous trois formes (mêmes opérations derrière chacune) :

```text
CLI  llm-localizator agent-hardcoded   # list UI text that never went through t()
MCP  llm-localizator mcp               # the same operations as tools for Cursor or Claude Code
Web  llm-localizator web               # review UI on http://127.0.0.1:8770, no account, no upload
```

Site : [llm-localizator.dev](https://llm-localizator.dev/fr/). Sur PyPI, le paquet s'appelle `llm_localizator`
(sans rapport avec `llm-localize` sur PyPI). Commande : `llm-localizator`. Si l'outil vous fait gagner du temps, une ⭐ aide les autres à le trouver.

![llm-localizator demo](https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/demo.gif)

Vos catalogues, votre glossaire et vos notes de contexte restent dans votre dépôt ; llm-localizator les lit et
écrit les traductions à travers les chemins que vous configurez. Aucun abonnement par siège ni par mot.

<p align="center">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-review.png" width="400" alt="Review UI">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-hardcoded.png" width="400" alt="Hardcoded findings">
</p>
<p align="center">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-screens.png" width="400" alt="Screenshot of a page with every string boxed and listed">
  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/shot-engine.png" width="400" alt="Engine picker">
</p>

## Pourquoi

- **Un détecteur de chaînes codées en dur qui se mesure lui-même.** `agent-hardcoded` liste le texte de l'interface
  qui n'est jamais passé par un appel de traduction, avec une confiance haute, moyenne ou basse pour chaque résultat. Il est
  évalué sur des projets open source tenus à l'écart, jamais utilisés pour le régler, et étiquetés à l'aveugle.
  Sur les sept derniers tours de test (136 projets, 2026-11), la **précision macro était de 0,74** — réglée pour une liste
  de travail propre plutôt que pour limiter les faux positifs — et le rappel macro de 0,59 (environ trois chaînes
  étiquetées sur cinq trouvées ; attendez-vous à des manques et utilisez les niveaux de confiance). JavaScript, TSX, HTML,
  Vue, Svelte, Astro, ERB, les fichiers XML d'interface et les scènes Godot sont au niveau **pris en charge** ; 40
  langages et formats sont analysés dans tous les cas. Niveaux, chiffres et limites connues :
  [docs/scanners.md](docs/scanners.md). `explain-scan FILE:LINE` indique pourquoi une ligne a été signalée ou non.

  <img src="https://raw.githubusercontent.com/wwylon/llm-localizator/main/docs/assets/scanner-accuracy.svg" width="640" alt="Scanner precision and recall on the seven latest held-out rounds: precision 0.65, 0.70, 0.75, 0.80, 0.84, 0.79 and 0.77, recall 0.59, 0.67, 0.59, 0.68, 0.47, 0.51 and 0.61">
- **Un studio de localisation local, pas un simple comparateur de différences.** Locales côte à côte, rôles, affectations
  par locale, tâches avec échéances, publication soumise à approbation, mémoire de traduction, édition du glossaire,
  historique et scores de rétrotraduction — sur localhost, sans compte ni envoi. Les modifications sont réécrites dans
  vos 18 formats de catalogue natifs.
- **Une capture de chaque chaîne, dans chaque langue.** `capture-screens` attribue à chaque chaîne un identifiant invisible
  dans la langue de test en-XX, ouvre vos pages dans un navigateur et encadre chaque chaîne là où elle apparaît, pour
  chaque langue. Il signale les traductions qui ne tiennent pas (coupées, débordantes, plus longues que l'anglais).
  Les exécutions peuvent être limitées à certaines pages, arrêtées, reprises, ou rafraîchies seulement pour les
  nouvelles chaînes. Les relecteurs voient les encadrés dans l'éditeur et dans une galerie ; les traducteurs externes les
  reçoivent dans l'archive d'export, avec une visionneuse hors ligne :
  [docs/cli.md](docs/cli.md#capture-screens).
- **Choisissez le moteur qui correspond à votre budget et à votre matériel.** Claude Haiku 5.5 exécute tous les rôles
  sans GPU pour environ 0,12 $ par balayage de 2 300 clés par locale ; DeepSeek et OpenAI sont aussi intégrés ; les profils
  Ollama locaux sont dimensionnés pour des GPU de 4, 8 et 16 Go et ne coûtent rien. `llm-localizator engine
  recommend` en choisit un selon vos clés API et votre GPU.
- **Conçu pour l'automatisation.** Chaque commande s'exécute depuis la CLI ou l'interface web. Les longues passes de
  traduction peuvent passer par [tqdaemon](#recommandé--lancer-les-tâches-longues-avec-tqdaemon) ; `check-keys` et
  `validate` contrôlent la CI sans modèle, et `agent-backlog` ainsi qu'un serveur MCP fournissent aux agents de code un
  travail prêt à être collé.

## Démarrage rapide

```bash
pip install llm_localizator
cd your-project
llm-localizator engine recommend     # which engine fits this machine
llm-localizator init                 # write .llm-localize.toml
llm-localizator translate            # translate missing and stale keys
llm-localizator validate             # placeholders, plurals, glossary (no model)
llm-localizator web                  # review UI on http://127.0.0.1:8770
```

Vous ne savez pas quoi faire ensuite ? `llm-localizator guide` affiche une liste de contrôle et la commande suivante.
Détails : [docs/getting-started.md](docs/getting-started.md). Essayez la démo fournie sans brancher votre propre dépôt :
`llm-localizator demo` (ou `demo --web`). Exemple : [`examples/demo-app/`](examples/demo-app/).
Rien à installer en local : [ouvrez le démarrage rapide dans Colab](https://colab.research.google.com/github/wwylon/llm-localizator/blob/main/examples/colab/quickstart.ipynb)
(il s'exécute dans votre propre session Google).

CI : action GitHub réutilisable et hooks pre-commit — [docs/ci.md](docs/ci.md). Sur un arbre de travail modifié,
`agent-hardcoded --changed-only` et `validate --changed-only` limitent le travail aux fichiers modifiés selon git.

### Demandez à votre agent de code

Vous pouvez vous passer de la plupart des commandes CLI. Après l'installation, collez ceci à l'agent dans votre éditeur :

> Installe llm-localizator pour ce projet (`pip install llm_localizator`).
> Lance `llm-localizator skill install` (avec mon accord), puis suis
> `llm-localizator help agent`. Tu peux éventuellement essayer d'abord `llm-localizator demo`.
> Lance `llm-localizator guide` et dis-moi l'étape suivante. Demande-moi mon accord avant de modifier
> des fichiers, d'installer des environnements d'exécution, de démarrer des serveurs ou d'utiliser un moteur cloud.
> Pour MCP : `llm-localizator mcp` (voir docs/agents.md).

Guides : [pour les personnes](docs/operator-guide.md) · [pour les agents](docs/agents.md) ·
[pour les agents de code (site)](https://llm-localizator.dev/for-coding-agents/).

Les moteurs locaux nécessitent [Ollama](https://ollama.com) : installez-le, lancez `ollama serve`, puis
`ollama pull` le modèle que le moteur indique.

### Recommandé : lancer les tâches longues avec tqdaemon

Une passe de traduction complète sur un modèle local peut prendre des heures. Nous recommandons d'installer
**[tqdaemon](https://tqdaemon.dev/)**, notre file de tâches gratuite sous licence MIT pour postes de travail, pour
l'exécuter. Il ne démarre chaque tâche que lorsqu'il y a assez de RAM et de mémoire GPU, si bien qu'une passe n'entre
jamais en conflit avec vos autres travaux GPU. Les exécutions continuent après la fermeture du terminal, et vous pouvez
les suivre dans son tableau de bord web, avec la CLI `tq`, ou sur la page **Queue** de cette application.

```bash
pip install tqdaemon
tq start                             # start the daemon
llm-localizator init --taskqueue     # write the queue blueprints for this project
llm-localizator translate            # now queued; `tq status` to watch
```

**Moteurs cloud et tqdaemon :** définissez la clé API (par exemple `ANTHROPIC_API_KEY`) globalement, comme variable
utilisateur permanente, et pas seulement dans votre terminal courant. Les tâches en file reçoivent l'environnement du
processus tqdaemon : après avoir défini ou modifié la clé, redémarrez-le depuis un nouveau terminal (`tq restart` ; la
commande refuse tant que des tâches tournent).
[Comment définir une clé](docs/configuration.md#setting-an-api-key).

tqdaemon est facultatif : sans lui, chaque commande s'exécute au premier plan. Il met aussi en file d'attente les autres
tâches lourdes de votre machine, comme l'entraînement, les scripts par lots ou les agents IA.
Détails d'installation : [docs/taskqueue-integration.md](docs/taskqueue-integration.md) ·
[GitHub](https://github.com/wwylon/tqdaemon) · [PyPI](https://pypi.org/project/tqdaemon/).

## Action GitHub

Vérifiez les traductions à chaque pull request, sans appel de modèle. Dans `.github/workflows/translations.yml` :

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

Le dépôt a besoin d'un `.llm-localize.toml` (`llm-localizator init`). Le job échoue sur les erreurs et avertissements de
catalogue ; les chaînes codées en dur sont seulement signalées, sauf si vous définissez `fail-on-hardcoded`. Entrées :
[docs/ci.md](docs/ci.md).

## Moteurs

| Moteur | Fonctionne sur | Statut | Notes |
|--------|---------|--------|-------|
| `local-8gb` | Ollama, ~6 Go de VRAM | Évalué | aya-expanse:8b ; meilleurs scores pour la plupart des locales ; **licence non commerciale** |
| `local-4gb` | Ollama, GPU 4 Go | Évalué | translategemma:4b ; solide pour FR, AR, TH, VI |
| `local-16gb` | Ollama, ~10 Go de VRAM | Aperçu | aya traduit (**licence non commerciale**) ; qwen2.5:14b obtient des scores et progresse |
| `hybrid-local-haiku` | Ollama + cloud | Aperçu | aya traduit (**licence non commerciale**) ; notation par Haiku |
| `claude-haiku` | Cloud, sans GPU | Cloud (BYOK, votre clé) | environ 0,12 $ par balayage de 2 300 clés par locale |
| `deepseek` | Cloud, sans GPU | Aperçu | Bons scores BT lors d'un test rapide en polonais |
| `openai` | Cloud, sans GPU | Aperçu | Pas encore évalué sur ce pipeline |

`aya-expanse:8b` est sous licence CC-BY-NC 4.0 : ne l'utilisez pas pour des produits commerciaux sans l'autorisation de
Cohere. Vérifiez la licence de tout modèle que vous choisissez.

`llm-localizator engine list` affiche le niveau de preuve de chaque moteur et indique si cette machine peut l'exécuter.
Les moteurs cloud n'activent jamais le cloud d'eux-mêmes : ils ont besoin de `[privacy] allow_cloud = true` et d'un
budget mensuel. Voir [docs/providers.md](docs/providers.md).

## Formats

JSON (imbriqué et plat : i18next, next-intl, react-intl, vue-i18n), YAML (Rails), gettext `.po`, Flutter `.arb`,
Android XML, iOS `.strings` / `.stringsdict` / `.xcstrings`, XLIFF, `.resx`, Java `.properties`, Qt `.ts`, tableaux
Laravel et PHP, go-i18n, messages d'extension Chrome et CSV. ICU sert de modèle d'échange : la validation et les
prompts voient donc une seule forme, quel que soit le format sur le disque :
[docs/catalog-adapters.md](docs/catalog-adapters.md).

## Prochainement

Suivi sur la [feuille de route publique](https://llm-localizator.dev/roadmap/). Points saillants :

| Priorité | Élément |
|----------|---------|
| Livré (distribution) | Action GitHub (`.github/actions/check`), hooks pre-commit, `llms-full.txt`, `--changed-only` / `--paths`, CLI `demo` |
| Distribution | Référencements dans les annuaires MCP |
| Produit | Diagnostics LSP (la sortie SARIF est déjà livrée), `gc` des clés inutilisées, extraction assistée (patch proposé seulement — aucune réécriture silencieuse du code source), finitions de l'overlay, collecteur de contexte (captures et contexte à l'écran livrés ; usage dans les prompts soumis à un bakeoff), adaptateur docs/MDX, clarté du style guide, UX de triage QE, binaires autonomes |
| Livraison | Compilateur local de bundles OTA pour *vos* S3/R2/Pages (pas de CDN hébergé) ; la synchronisation Figma reste en attente |
| Plus tard | Liaison de clés multiplateforme, isolation des branches, lint du format des locales, garde-fous RTL/BiDi, variantes de formalité |

## Documentation

| Public | Doc |
|----------|-----|
| **Pour les personnes** (décisions, relecture, CI) | [docs/operator-guide.md](docs/operator-guide.md) · `llm-localizator help human` |
| **Pour les agents** (règles, recettes, MCP) | [docs/agents.md](docs/agents.md) · `llm-localizator help agent` |
| Premier projet, pas à pas | [docs/getting-started.md](docs/getting-started.md) |

| Sujet | Doc |
|-------|-----|
| Les termes utilisés dans la documentation | [docs/concepts.md](docs/concepts.md) |
| Projet qui a déjà des traductions | [docs/existing-project.md](docs/existing-project.md) |
| Un problème est survenu | [docs/troubleshooting.md](docs/troubleshooting.md) |
| Coût cloud et budget | [docs/cost-and-budget.md](docs/cost-and-budget.md) |
| Codes de sortie (scripts et CI) | [docs/exit-codes.md](docs/exit-codes.md) |
| Contrat pour agents (JSON, commandes sûres) | [docs/agent-contract.md](docs/agent-contract.md) |
| Chaque commande et chaque option | [docs/cli.md](docs/cli.md) |
| Référence `.llm-localize.toml` | [docs/configuration.md](docs/configuration.md) |
| Scanner de chaînes codées en dur | [docs/scanners.md](docs/scanners.md) |
| Captures par chaîne et contrôles de mise en page | [docs/cli.md#capture-screens](docs/cli.md#capture-screens) |
| Ce que vérifie chaque règle de validation | [docs/validation-rules.md](docs/validation-rules.md) |
| Formats de catalogue et pont des pluriels | [docs/catalog-adapters.md](docs/catalog-adapters.md) |
| Fournisseurs et moteurs | [docs/providers.md](docs/providers.md) |
| L'interface web | [docs/web.md](docs/web.md) |
| Sauvegarder des projets ou les déplacer sur un autre ordinateur (`pack` / `unpack`) | [docs/moving-projects.md](docs/moving-projects.md) |
| Essayer sans projet : `llm-localizator demo --web` | [docs/getting-started.md](docs/getting-started.md#try-the-demo-first) |
| Intégration CI | [docs/ci.md](docs/ci.md) |
| Extension VS Code et nœud n8n (brouillons) | [docs/integrations.md](docs/integrations.md) |
| Runtime navigateur pour applications JS simples | [docs/web-runtime.md](docs/web-runtime.md) |
| Intégration de file d'attente (tqdaemon) | [docs/taskqueue-integration.md](docs/taskqueue-integration.md) |
| Choisir et comparer les modèles | [docs/model-evaluation.md](docs/model-evaluation.md) |
| Décisions de conception | [docs/decisions/](docs/decisions/README.md) |

## Transparence

- Aucune télémétrie, aucun appel vers l'extérieur. `validate`, `scan`, `status`, `check-keys` et `agent-hardcoded`
  sont des calculs locaux, sans accès réseau.
- Le texte ne quitte votre machine que lorsque vous choisissez un moteur cloud et l'activez avec
  `[privacy] allow_cloud = true` et un budget. Les clés API sont lues depuis l'environnement.
- Le serveur de relecture écoute sur `127.0.0.1` et exige un jeton propre à chaque session pour toute écriture.
  Voir [SECURITY.md](SECURITY.md).

## Contribuer

Les tickets et les pull requests sont les bienvenus : [CONTRIBUTING.md](CONTRIBUTING.md). Le jeu de tests par défaut
est hermétique (ni modèle, ni GPU, ni réseau) : `uv run pytest`.

## Licence

[MIT](LICENSE)

## Vérifier

```bash
uv run pytest
```
