# Dust Racing 2D • first timed lap

## Protocol locked before training

Use Dust Racing 2D 2.1.1 with the stock car and default starting grid in solo
time trial. The native engine decides checkpoint order, contacts and lap
completion. The controller gets track geometry and telemetry, not pixels.
One command every two game ticks. No resets, boosts, teleports, scripted
fallback or track-specific overrides. End after one completed lap or 5,400
ticks (90 seconds at the nominal 60 Hz simulation rate).

Stock track file stems, split before driving

- Teaching and app practice — ring, infinity, Figure 8, triangle, monza, suzuka, Desert Storm, Twineburg
- Development — twister, Western Valley, Crossroads
- Sealed comparison — Diamond, curvastone, Far Lands, Radiator, straight

Freeze the weights before the comparison. One start per driver on each sealed
track. Report every result, including crashes and timeouts. Compare the
student against the scripted teacher, a full-throttle checkpoint follower
(5° steering deadband) and the same network with its original untrained
weights. Count a lap only on the game's lap signal within the limit. **Pass**
requires at least four of five student laps and at least three more laps than
the untrained control. Report elapsed ticks and time off track. Five circuits
are five cases, regardless of the number of frames. No test-set tuning.

Separately, check the exported student in the app on practice tracks, including
an actual lap and stopping a second run. Keep artifacts private for review.
This tests lap completion, not racing against experienced drivers.
