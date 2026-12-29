# Where the raw logs are

Raw logs are **not in git** (owner, 2026-12-29). They are in the private Hugging Face dataset `ruslanmv/bot-mmorpg-ai-logs`, under the same path
they would have here.

```
python devtools/logs/store.py put docs/my-game-results/practice.jsonl    # upload and check
python devtools/logs/store.py get docs/my-game-results/practice.jsonl    # bring back
python devtools/logs/store.py list docs/my-game-results
```

**In git stay only:** the summary with its numbers (in the task page or [physics/](physics/README.md)), and the small file of a final test when our
game list uses it as proof. A test stops new logs over 20 KB.

Pages may still name a log that has moved: the name is its path in the dataset.
