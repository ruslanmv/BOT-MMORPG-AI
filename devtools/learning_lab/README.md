# AI Learning Lab (developer tool, optional)

Design and rules: [docs/learning-lab/architecture.md](../../docs/learning-lab/architecture.md). Everything here reads
existing data read-only and writes only to `.dev-data/learning-lab/<experiment>/`. The app does not use this folder.

| Step | Tool | Status |
|---|---|---|
| 1 | `inspect_recordings.py`: check lessons before training (black, frozen, too short, one action only, bad labels) | ✅ |
| 2 | judge validation on known results | planned |
| 3 | regression tester | planned |
