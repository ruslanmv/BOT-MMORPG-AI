# AI Learning Lab

**Choose a test → pin the files → run once → check the evidence.**

Use this folder for offline experiments. The [lab design](architecture.md)
explains how the tools fit together. [Factory and Lab](../factory-and-lab.md)
covers the separate checks for shipping a change to players.

## Try a source check

Run these commands from the repository root with Git and Python 3.9 or later.
They use two existing files and start no games or training jobs.

```sh
python3 devtools/learning_lab/source_snapshot.py \
  devtools/learning_lab/compare_runs.py tests/learning_lab/test_compare_runs.py
```

The JSON lists the current commit and the Git blob ID of each selected file.
Use exact paths from the repository root. The command reads the committed
version even if you have local edits. It rejects missing files, duplicate
paths, directories and symbolic links.

To check the record later, save it in a fresh local folder. Pick a new name
if the example folder already exists.

```sh
run=.dev-data/learning-lab/example-001
mkdir -p .dev-data/learning-lab
mkdir "$run" && python3 devtools/learning_lab/source_snapshot.py \
  devtools/learning_lab/compare_runs.py tests/learning_lab/test_compare_runs.py \
  > "$run/sources.json"
python3 devtools/learning_lab/source_snapshot.py --check < "$run/sources.json"
```

A successful check means every listed file matches the recorded commit.
The check works after the branch moves if that commit is still available
locally. A mismatch or unavailable commit returns a nonzero exit code.
A source check alone says nothing about uncommitted changes, which files
were actually run, or whether the outcome was correct.

## Run an experiment

1. **Write the rule first.** Choose an allowed offline task, a baseline,
   a score, the pass rule and limits. Separate practice cases from fresh
   final cases. Follow the [testing rules](../lessons-learned.md).
2. **Freeze the inputs.** Check the working tree is clean. Record the
   runner, scorer, configuration and test definition with the tool above.
   Keep the exact command, runtime versions, data and model identifiers
   with the local run record. Keep raw inputs read-only.
3. **Run once on the final cases.** Keep failures and interruptions.
   Reuse saved scores for review. A new comparison needs fresh cases.
4. **Review the outcome.** For paired yes/no outcomes, use
   [compare_runs.py](../../devtools/learning_lab/compare_runs.py) on one
   row per seed per arm. Check that the seed sets match and that no seed
   appears twice. A missing case needs investigation. The original task
   rule still decides the verdict.

Keep run folders local. Follow the [storage policy](../archive.md) and
[publication rules](../publishing-guardrails.md) before sharing anything.
The snapshot tool writes to standard output only. It never uploads files,
changes app settings or activates a model.

## Check the tool

```sh
python3 -m unittest discover -s tests/learning_lab -p 'test_source_snapshot.py'
```
