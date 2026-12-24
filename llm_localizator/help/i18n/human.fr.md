# llm-localizator — guide pour les personnes

Ce guide s’adresse à la personne responsable de la localisation d’une application : ce qu’il
faut décider, ce qu’il faut lancer et comment lire les résultats. Les agents suivent leurs
propres règles dans `llm-localizator help agent`. Affichez ce fichier à tout moment avec
`llm-localizator help human`.

## Demandez à votre agent de code

Vous n’avez pas à lancer chaque commande vous-même. Installez l’outil une fois, puis demandez
à l’agent de votre éditeur (Cursor, Claude Code, Copilot, …) de s’occuper du branchement et
des vérifications. Collez par exemple :

> llm-localizator is already installed for this project. Run
> `llm-localizator help agent` and follow that guide, then run
> `llm-localizator guide` and tell me the next step. Ask me before changing
> files, installing runtimes, starting servers, or using a cloud engine.

Essayez l’outil avant de brancher votre application : `llm-localizator demo` (vérifications
rapides) ou `llm-localizator demo --web` (interface de relecture sur la démo intégrée, avec captures d’écran).

Le guide de l’agent lui demande de vous consulter avant de toucher à votre application. C’est
toujours vous qui choisissez les langues, le glossaire, qui écrit les textes (`approach`) et
ce qui est publié.

Facultatif : `llm-localizator skill install` (avec votre accord) dépose de courtes compétences
dans le dépôt pour que l’agent choisisse la bonne recette la prochaine fois.

## 1. Choisissez comment localiser

Lancez `llm-localizator guide <project>` (ou ouvrez `llm-localizator web`). Les premières
questions portent sur les langues souhaitées et sur qui écrit les traductions.
`llm-localizator approach <project>` présente les options avec une recommandation pour votre
machine ; `--set <id>` enregistre votre choix.

| Approche | Choisissez-la quand | Coût |
|---|---|---|
| `local` : modèle local, en file d’attente | Texte privé, pas de budget, un GPU disponible. | gratuit ; lent (de quelques minutes à des heures) |
| `cloud` : modèle cloud avec plafond de dépenses | Pas de GPU, beaucoup de textes ou une échéance ; le texte peut quitter la machine. | payant ; rapide |
| `agent` : votre agent de code les écrit | Peu de textes, un agent travaille déjà dans le dépôt, pas de modèle local. | les jetons de l’agent ; aucune configuration de modèle |
| `human` : traducteurs humains | Textes juridiques, marketing ou de marque, ou une langue que vous ne pouvez pas vérifier. | leur temps |
| `hybrid` : brouillon automatique, relecture humaine | Les langues livrées aux utilisateurs : les brouillons sont rapides, la relecture attrape les erreurs d’un seul mot. | mixte |

`hybrid` est le choix sûr pour tout ce que lisent les utilisateurs. Les scores automatiques
n’attrapent pas toutes les erreurs d’un seul mot (section 6).

## 2. Les décisions qui vous reviennent

- **Les langues que vous publiez** (`[locales] targets`) et celles qui sont **gelées** :
  conservées uniquement pour vérifier la mise en page, comme le chinois pour les glyphes
  longs ou l’arabe pour l’écriture de droite à gauche. Les exécutions par défaut ignorent les
  langues gelées.
- **Les termes du glossaire** : le mot approuvé pour chaque terme du produit, plus les
  variantes interdites. `llm-localizator glossary-propose` suggère des candidats, et
  `llm-localizator glossary-learn <project> --locale pl` propose des règles à partir des
  corrections faites plus d’une fois par des personnes ou des agents (zaoferuj → zapowiedź).
  Vous validez chacune ; rien n’est ajouté au glossaire tout seul.
- **Brouillons retenus.** Une traduction notée sous `[quality] write_floor`, ou une nouvelle
  exécution qui ne fait pas mieux que l’existant, est gardée comme brouillon au lieu d’être
  écrite. Relisez les brouillons dans l’éditeur web (`llm-localizator draft list`) et
  acceptez-les ou rejetez-les.
- **La relecture** des libellés courts et des boutons dans chaque langue publiée.
- **Si un agent peut modifier le dépôt de l’application**, installer l’environnement
  d’exécution ou démarrer le serveur de votre application pour un parcours. Les agents
  doivent vous demander d’abord.
- **Les changements de modèle** n’ont lieu qu’après une comparaison de modèles
  (`llm-localizator bakeoff`, ADR-12).

## 3. Le déroulement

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

`llm-localizator guide` indique toujours l’étape suivante et l’adapte à votre approche.

**Avant et après une grosse exécution.** `preview <project>` montre quels textes seraient traduits, pourquoi, et le coût
maximal ; `translate <project> --preview ID` traduit ensuite exactement ceux-là. `undo <project> --run last` montre ce que la
dernière exécution a changé, et `--confirm` rétablit les anciens textes. Ce que des personnes ont modifié depuis reste. Les deux
existent aussi dans l’application web.

## 4. Lire les résultats

**`check-keys`.**
- `missing` : le code utilise une clé absente de `en.json` ; la page affiche la clé brute.
- `unused` : une clé de `en.json` que rien n’utilise.
- `stale en-XX` : lancez `llm-localizator pseudo <project> --locale en-XX`.

**`check-roundtrip`.** L’enregistrement d’une traduction doit garder les commentaires, l’ordre et tout autre contenu de vos fichiers de messages.
- `loses` : ce fichier n’est pas écrit tant que vous n’avez pas décidé. Les autres fichiers fonctionnent normalement. Modifiez
  le fichier, ou acceptez la perte avec `[catalog] allow_lossy_writes = true`.
- `info … kept but not translated` : le format contient des règles que l’outil ne sait pas traduire ; elles restent telles quelles.
- `plural` (tchèque, slovaque) : une ancienne version a enregistré la mauvaise forme du pluriel. Traduisez de nouveau ces textes.

**`validate`.** Les erreurs bloquent la publication ; les avertissements méritent un coup d’œil.

| Code | Gravité | Signification |
|---|---|---|
| V01 | erreur | clé absente dans une langue (normal pour les langues gelées) |
| V03 | erreur | formes plurielles manquantes pour la langue (le polonais demande one, few, many, other) |
| V04 | erreur | une variante interdite du glossaire est utilisée, ou un libellé entier n’a pas son mot approuvé |
| V13 | avertissement | un terme approuvé du glossaire manque dans une phrase |
| V43 | erreur | la traduction est entourée de guillemets |
| V46 | erreur | un libellé court a reçu une longue phrase (le modèle a répété ses consignes) |
| V47 | erreur | la structure ICU a changé (un `select` est devenu `plural`, ou une branche a disparu) |
| V48 | avertissement | un même terme du glossaire est traduit de plusieurs façons dans l’application |
| V49 | erreur | la description de l’application s’est glissée dans la traduction |
| V50 | erreur | du balisage absent de la source (`**`, accents graves), ou du texte sorti d’un message ICU |
| V51 | erreur | un symbole initial (`~`, `≈`, `<`) a été supprimé ou écrit en toutes lettres |

**Captures d’écran** (Exécutions → Captures d’écran, ou `capture-screens <project>`) : chaque texte encadré sur la page où il est utilisé, dans chaque langue. Ouvrez une capture pour voir tous ses textes ; les cadres rouges sont des traductions qui ne tiennent pas (tronquées, qui débordent, sur plus de lignes que l’anglais). Les problèmes déjà présents en anglais relèvent du design, pas de la traduction. L’état indique la commande `improve --keys` pour les textes à raccourcir. Dans l’éditeur, *Où ce texte est utilisé* montre les mêmes cadres. Cliquez sur un cadre ou un texte d’une capture pour corriger la traduction sur place ; *Régénérer* capture à nouveau la page (tout de suite, ou après la capture en cours), et *Ajouter un titre et une description* nomme l’écran pour tous.

**Mode localisation** (applications en JavaScript simple avec le runtime fourni, sur localhost) : appuyez sur *Ctrl+Maj+L* ou cliquez sur le bouton rond *Aa* dans votre application en cours, cliquez une fois sur *Connecter*, puis sur n’importe quel texte pour le corriger sur place (Entrée enregistre). Choisissez *Sur l’autre écran* pour l’ouvrir dans l’éditeur sur un second moniteur avec *Suivre l’application* coché. Un soulignement orange signifie que la correction est enregistrée mais que l’application sert encore une copie plus ancienne (un paquet installé ou un build) ; il devient vert dès que l’application l’affiche. Configuration : `docs/web-runtime.md`.

**Rapport du parcours QA** (`~/.llm_localize/data/<name>/qa/<ts>/index.md`) :
- **Restes** : texte encore en anglais sous en-XX. Les lignes marquées *dynamic* ne viennent
  pas du code source ; elles proviennent du serveur ou d’une API, ou ce sont des données
  utilisateur.
- **Mise en page**, pour chaque page en arabe et en chinois :
  - le sens du texte ;
  - le texte coupé ou hors écran ;
  - une capture de la page entière. Regardez-la : le texte à sens mixte n’est pas mesuré
    automatiquement.

Pour configurer le parcours, décrivez votre application une fois dans `[qa]`
(`docs/configuration.md#qa`) : URL de base, pages, comment une page change de langue et la
commande qui la démarre.

### Relire dans un tableur

```bash
llm-localizator review-risk <project> --locale pl --format csv   # save the output as review.csv
# fill the decision column: keep, suggestion (take the judge's), or your own text
llm-localizator import-review <project> review.csv --locale pl --dry-run
llm-localizator import-review <project> review.csv --locale pl
```

Chaque ligne passe par les mêmes vérifications que `set` et est marquée comme modification
humaine.

### Avant de publier une langue

- [ ] Glossaire confirmé : termes du produit approuvés, propositions de `glossary-learn` tranchées.
- [ ] `llm-localizator review-risk <project> --locale pl` : chaque ligne à risque élevé lue.
- [ ] `llm-localizator cycle <project>` ne signale aucune erreur de validation pour la langue.
- [ ] Libellés courts et boutons lus par quelqu’un qui parle la langue (section 6).
- [ ] Le parcours en-XX ne montre pas d’anglais en dehors des noms, données et unités.
- [ ] Mise en page vérifiée sur la page Captures d’écran (*Seulement avec des problèmes de mise en page*) pour chaque langue livrée.
- [ ] Les commandes CI de la section 5 passent.

## 5. Garder le tout en CI

**Action GitHub réutilisable** (sans LLM) — épinglez une étiquette de version :

```yaml
- uses: actions/checkout@v4
- uses: wwylon/llm-localizator/.github/actions/check@v0.6.14
  with:
    # fail-on-hardcoded: "true"
    # hardcoded-args: "--changed-only --format json"
```

**pre-commit** (`.pre-commit-hooks.yaml` à la racine du dépôt llm-localizator) :

```yaml
repos:
  - repo: https://github.com/wwylon/llm-localizator
    rev: v0.6.14
    hooks:
      - id: llm-localizator-validate
      # - id: llm-localizator-hardcoded   # --changed-only; needs git
      # - id: llm-localizator-doctor
```

Ou ajoutez ces commandes aux tests de l’application. Chacune renvoie un code non nul en cas
de problème :

```bash
llm-localizator validate <project>        # 1 = errors, 2 = warnings only (--strict: warnings fail too)
llm-localizator validate <project> --changed-only   # only namespaces touching git changes
llm-localizator agent-hardcoded <project> --changed-only --format json
llm-localizator runtime check <project>   # the shipped i18n.js is current and unedited
llm-localizator check-keys <project>      # no missing keys, en-XX not stale
llm-localizator check-roundtrip <project> # 1 = saving would lose something in a message file
```

Toutes les entrées et les flux à deux voies : `docs/ci.md`. Une étape CI qui doit tolérer les
avertissements considère le code de sortie 2 comme un succès.

Dans l’interface web, les mêmes options se trouvent dans Ops → validate / scan /
agent-hardcoded (**Changed only**, **Since**, **Paths**) et sur Hardcoded strings
(**Changed files only**).

## 6. Pièges connus

- **Les erreurs d’un seul mot passent le score.** « Zmniejsz » (« rétrécir ») pour « agrandir »
  et « Zrzutka » (une cagnotte) pour « Ignorer » ont tous deux obtenu une note élevée. Lisez
  vous-même les libellés courts.
- **Un en-XX périmé** fait paraître des clés codées en dur. Régénérez-le quand `en.json`
  grandit.
- **Les langues gelées** affichent de nombreuses erreurs V01 « missing ». C’est normal ; elles
  servent à vérifier la mise en page.
- **Le texte du serveur n’est pas dans vos catalogues.** Les messages d’API apparaissent comme
  *dynamic* dans le rapport et demandent une modification côté serveur.
- **« … is not written: saving would lose … »** L’exécution saute ce fichier et se termine avec le code 1 ; les autres
  fichiers sont écrits. Voir `check-roundtrip` à la section 4.
- **Le budget cloud s’épuise pendant une exécution.** Les textes terminés sont enregistrés ; le reste attend la prochaine exécution.

## 7. Où se trouvent les choses

- Réglages : `.llm-localize.toml` dans le dépôt de l’application. La référence est
  `docs/configuration.md`.
- L’état, les scores, l’historique et les rapports sont sous `~/.llm_localize/data/<name>/`.
  Rien n’est écrit dans le dépôt de l’application à part les catalogues et, si vous
  l’installez, `i18n.js`.
- Pour déplacer des projets vers un autre ordinateur : `llm-localizator pack`,
  puis `unpack` sur celui-ci. Voir `docs/moving-projects.md`.
