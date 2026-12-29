# Where is the ball in one second?

- **Short:** Predicting the ball: 50 examples with physics beat 3,000 without
- **Who:** studio
- **Game:** Google Research Football
- **Question:** Does a built-in law of motion need fewer examples?
- **Result:** helped
- **Evidence:** practice
- **Numbers:** law + learned rest with 50 examples: 4.1 m off; learning everything with 3,000: 4.8 m
- **Rule first:** yes
- **Proof:** branch `autonomy-math`: `docs/autonomy-math-results/ball.json`
- **Learned:** Mirrored examples are worth about twice the data. One impossible speed (551 m/s) spoiled the constant (3.8 to 5.1 m): fit robustly. Places and speeds were given, not read from pictures.
- **Next:** none
