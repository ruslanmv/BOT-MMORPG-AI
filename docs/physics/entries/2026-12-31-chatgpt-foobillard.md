# Can an offline teacher teach pocket selection?

- **Short:** The neural pool player made 219 of 240 shots. Smallest cut alone made 215.
- **Who:** chatgpt
- **Game:** FooBillard++
- **Question:** Can one neural decision reproduce a six-shot teacher on last-nine layouts?
- **Result:** found
- **Evidence:** final test
- **Numbers:** 219/240 clean, 10 scratches. Teacher 227, smallest cut 215, nearest 135, random 64.
- **Rule first:** yes
- **Proof:** docs/foobillard-task.md, devtools/foobillard/freeze.json, devtools/foobillard/score.json
- **Learned:** The student and smallest-cut rule chose the same pocket on 232 layouts. Geometry explains most of this result.
- **Next:** Test blockers and power on fresh layouts under a separate rule before attempting full racks.
