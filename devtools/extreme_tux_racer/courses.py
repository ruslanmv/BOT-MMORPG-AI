"""Which mountains are for practice and which wait for the final test. Fixed before training (2027-01-01)."""
import random

CUP = ["bunny_hill", "twisty_slope", "bumpy_ride", "frozen_river", "path_of_daggers"]  # the game's own cup races, with medals
DEFAULT = CUP + "challenge_one chinese_wall chragis_gagiwaetter downhill_fear explore_mountains frozen_lakes hippo_run holygrail in_search_of_vodka keep_country_tidy milos_castle penguins_cant_fly quiet_river secret_valleys this_means_something tux_at_home wild_mountains".split()
EXTRAS = "bronze_set comepeces desperation el_reto follow_white_rabbit herrings_half_pipe i_like_spike_2 inception laberinto penguins_day pygoscelis_adeliae rock_n_roll slide_or_fly snow_run_1 snow_run_2 the_long_ride touch_the_moon touristic_ride tuxway twists wild_ride wild_west_chute_out".split()
MEDALS = {"bunny_hill": ((20, 37), (22, 34), (23, 30)), "twisty_slope": ((21, 43), (23, 39), (24, 34)), "bumpy_ride": ((13, 35), (16, 31), (17, 28)),
          "frozen_river": ((40, 160), (48, 150), (52, 146)), "path_of_daggers": ((34, 149), (38, 132), (42, 128))}  # bronze, silver, gold: fish, seconds

_rest = sorted([("default", c) for c in DEFAULT if c not in CUP] + [("extras", c) for c in EXTRAS])
random.Random(2027).shuffle(_rest)
FINAL = [("default", c) for c in CUP] + _rest[:7]   # 12: never used for practice or tuning
CHECK = _rest[7:13]                                  # 6: only to choose the best brain
PRACTICE = _rest[13:]                                # 26

if __import__("os").environ.get("ETR_TASK") == "tux-racer":   # the split of docs/tux-racer-task.md: nothing of its six final courses is loaded
    PRACTICE = [("default", c) for c in "bunny_hill twisty_slope bumpy_ride this_means_something holygrail chinese_wall downhill_fear explore_mountains hippo_run".split()]
    PRACTICE += [("extras", c) for c in EXTRAS if c not in ("touch_the_moon", "laberinto")]  # more mountains to learn from (not in the final or choosing list)
    CHECK = [("default", c) for c in "secret_valleys frozen_lakes wild_mountains".split()]
    FINAL = [("default", c) for c in "frozen_river path_of_daggers milos_castle challenge_one quiet_river in_search_of_vodka".split()]

if __name__ == "__main__":
    for name in ("FINAL", "CHECK", "PRACTICE"):
        print(name, len(globals()[name]), " ".join(c for _, c in globals()[name]))
