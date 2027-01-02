# Area errors from recorded walks

- **Short:** Nine recorded areas gave 156/173 stall warnings and 250/3,750 false alarms.
- **Who:** chatgpt
- **Game:** Genshin Impact
- **Question:** How noisy were the directions judged closed on later walks?
- **Result:** found
- **Evidence:** real game, offline
- **Numbers:** 23 walks. Forward 134/147 stalls and 212/3,380 false alarms. Sides 22/26 and 38/370. One area had no stalls.
- **Rule first:** Yes. Match the independent walked.py totals before using the nine area profiles.
- **Proof:** [Inputs and limitations](../../../devtools/outdoor_map/checks/ROCK_RISK.md#inputs-and-limitations)
- **Learned:** The area without stalls needs a pooled detection rate. The labels describe subsequent movement, not cliffs.
- **Next:** Collect separate evidence for edges and errors shared by nearby views.
