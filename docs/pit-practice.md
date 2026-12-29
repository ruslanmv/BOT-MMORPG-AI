# Pit recovery · synthetic development check

Before changing Navigator, replay two batches (generator seeds 41 and 73, 40 layouts each) with the parent version and the same inputs after the change. These generated layouts are for development only. No official game worlds, new gates or changes to the task. Record arrivals by seed and count falls. A proposed fix should improve arrivals in both batches and keep the existing tests green.

A walker starts facing a distant marker. A ledge leads into a rectangular depression deeper than 3 m with a single stepped exit. The exit may be left, right or ahead. A lake lies beyond the depression. Water is visible on the local map. Height, exact position, the exit and fall counts are referee information only. Use the existing 120 s limit and 4 m arrival radius, motion lag, limited field of view, rounded distance readings and noisy movement. Require a real walk up the ramp, no resetting after a fall.
