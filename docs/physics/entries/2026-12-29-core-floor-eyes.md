# Floor eyes: learn the ground from her own feet

- **Short:** New floor eyes see walls well (0.95), but the wall eyes we already have see them better (0.97)
- **Who:** core
- **Game:** Genshin Impact, recorded walks only
- **Question:** Does watching the floor and the lines of the small map tell better where she can walk?
- **Result:** no
- **Evidence:** real game, offline
- **Numbers:** stuck soon: floor eyes AUC 0.949, way eyes 0.967 on the same 3704 moments; lines of the small map 0.63; path in the picture 0.670 against 0.621 for a colour rule
- **Rule first:** yes
- **Proof:** `devtools/floor_eyes/README.md`
- **Learned:** She does not walk into walls because nobody sees them, but because the explorer may not use what its eyes see.
- **Next:** decide whether the way eyes may steer, judged by what really happened in the walks
