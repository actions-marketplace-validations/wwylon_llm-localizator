# Moving projects to another computer

A project lives in two places: your app's folder (config, message files, glossary, context) and the
engine's data folder `~/.llm_localize/data/<name>/` (translation state, history, scores, memory,
screenshots). A `.llmpack` file carries both.

## Move

On the old computer:

```bash
llm-localizator pack my-app                 # one project
llm-localizator pack --all --out all.llmpack
```

Copy the file, then on the new computer:

```bash
llm-localizator unpack all.llmpack --dry-run   # shows files, clashes and warnings; writes nothing
llm-localizator unpack all.llmpack
```

Each project is unpacked to `~/.llm_localize/projects/<name>/` and registered. To put one project
somewhere else (for example into a fresh clone of the app), use `--project NAME --dest FOLDER`.

In the web UI (Admin): **Back up / restore**, next to **+ Add project**.

## What a pack contains

| Included | Left out |
|---|---|
| `.llm-localize.toml`, message files, text collections | App source code |
| Glossary, context notes, examples, documents | User accounts, sessions, tokens, `.env` files |
| State, history, scores, translation memory, review queue, budget ledger, flags | Locks, scan cache, job files, logs |
| Screenshots and layout limits | Shared organisation memory and glossary, custom engines |

Files outside both the app folder and the data folder are skipped and listed in the output. API keys
are never in a pack: set them again on the new computer.

A pack holds your texts and translation history. Share it only with people who may read them.

## The project already exists

Nothing is written. The output lists what is in the way (name, data folder, files that differ). Choose:

- `--as NEW_NAME`: a second, independent copy with its own folder and data.
- `--replace`: the current state is first saved to `~/.llm_localize/backups/`, then overwritten. Files of a `--dest`
  folder that is not a registered project go to a second `…-files.zip` there. Only
  files contained in the pack are written; nothing else in the folder is deleted.

There is no automatic merge.

## The project folder is gone

A registered project whose folder is missing stays registered and its data stays on disk. The web
project list marks it **folder missing**. You can:

```bash
llm-localizator projects relocate my-app D:/new/place   # the folder was moved
llm-localizator unpack my-app.llmpack --replace         # restore from a pack
llm-localizator projects remove my-app                  # forget it (data is kept)
```

`llm-localizator pack my-app --data-only` saves what the data folder still holds.

## Packs from other people

Paths and checksums are verified before anything is written. A config can still start programs
(`[qa] start`, workflow `run` steps) or point outside the project: `unpack` lists those settings as
warnings. Read them before you run anything in that project.
