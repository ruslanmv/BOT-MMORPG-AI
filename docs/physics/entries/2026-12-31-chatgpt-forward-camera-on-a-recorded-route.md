# Forward camera on a recorded route

- **Short:** Measure the camera cone against the map and steer toward the road interior.
- **Who:** chatgpt
- **Game:** Genshin Impact
- **Question:** Can the camera follow travel through a bend on the first marked leg?
- **Result:** helped
- **Evidence:** real game, live
- **Numbers:** A to B in 36.84 s, 94/94 fixes within five pixels, 84/86 views within 30 degrees. Two earlier attempts failed.
- **Rule first:** Yes. Both checkpoints within four pixels, 90% on the line and 80% facing travel, safe finish.
- **Proof:** [Camera report](../../../devtools/outdoor_map/CAMERA_FOLLOW.md)
- **Learned:** A bright road can hide the view cone. Subtract the clean map and keep the original drawing for scoring.
- **Next:** Repeat on another bend and check camera recovery after a real encounter.
