# Labeler: pictures labelled by a person or an AI

The owner, 2026-12-28: one labeller for every future check, for a person in the browser and for an AI through the connector,
with the instructions and one example picture on the first page. Dev only. With a person, pictures and answers stay on the PC.

## Make a task
```
python devtools/labeler/labeler.py new --task .dev-data/labels/walls --images <folder of pictures> \
  --question "She walks 2 seconds straight towards the yellow arrow. Is the way open?" \
  --label "o|Open|she just walks" --label "c|Closed|she would stop, climb, fall or swim" --label "?|?|cannot say" \
  --instructions "Look only at the way in front of her." \
  --example <one picture> --example-label c --example-why "A rock wall stands right in front of her." --most 120
```
The example picture is shown on the first page and is not asked again. `--most` takes that many pictures at random.

## A person labels
`python devtools/labeler/labeler.py serve --task .dev-data/labels/walls` and open http://127.0.0.1:8767/ :
first the instructions with the example, then one picture at a time, one button per label, "back" for a wrong click, the first
letter of a label as a key. Every answer is saved at once; stopping and coming back later is fine.

## An AI labels (connector `bot-mmorpg-dev`)
**An online AI gets the pictures, so they leave the PC.** That is why it is off: make the task with `--ai-may-look` only when the owner of the pictures said yes. Pictures of commercial games are labelled by a person.
- `label_tasks`: the tasks, with how many each has labelled and how often a person and the AI agree.
- `label_next {"task": "walls"}`: the next picture as an image, the question, the labels, the instructions and the example.
- `label_answer {"task": "walls", "item": <item>, "label": "c", "model": "<model name>"}`.

Any multimodal model that can use the connector can label this way (Claude, or another through OllaBridge).

## Results
`labeler.py show --task ...` gives counts per label for the person and the AI and how often they agree;
`labeler.py export --task ... --by human` gives `item,label` lines. Answers are never deleted: a changed answer is a new line in
answers.jsonl, the last one counts. Check an AI against a person on the same pictures before trusting it alone.

Older one-off pages (devtools/outdoor_obstacles/mark_page.py for looked_at.py, the meeting review page) keep working; new checks
should use this labeller.
Tests: tests/test_labeler.py.
