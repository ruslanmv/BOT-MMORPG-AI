# Models, logs and raw data live on Hugging Face

Owner, 2026-12-29: no models and no logs in this repository. Only essential information stays here.

| What | Where |
|---|---|
| Published models | their own model pages, `ruslanmv/autoteach-...` |
| All trained models (private backup) | dataset `ruslanmv/bot-mmorpg-ai-backups`, folder `models/` |
| Logs, raw rows, old practice results (private) | the same dataset, folder `repo-archive/`, same paths as they had here |
| Final scores that the website or our tools read | here, small files only |

170 files (15 MB) moved on 2026-12-29. Older documents still name them by their old path. To get one back:

```bash
python devtools/logs/store.py list docs/wesnoth-results
python devtools/logs/store.py get docs/wesnoth-results/wes-test.jsonl
```

New raw results: write them to `.dev-data/` (never committed), upload what is worth keeping (`python devtools/logs/store.py put ...`), and put the numbers into the task document.
