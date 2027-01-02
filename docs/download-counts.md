# Download counts

| What | Who counts | Where you see it |
|---|---|---|
| The app's installers | GitHub | README badge, home page, weekly report |
| Each AI | Hugging Face | the AI's own page, weekly report |

- **AIs:** Hugging Face counts an AI when its `config.json` is asked for. Every public AI has this small file. After a
  finished download the app asks for it once. Nothing about the player is sent. Old app versions are not counted.
- **Every day** `devtools/stats/downloads.py save` keeps one line in our private dataset, never in Git. `report` shows
  what is new this week.
- **A new AI** gets the file when it is published (`devtools/model_store/admin.py publish`).
- The numbers are downloads, not people: two downloads by one person count twice, and programs count too.
