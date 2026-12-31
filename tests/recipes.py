"""Recipes only for the tests."""
HOP = {"name": "Hop", "duration": 1.3, "air": [[.4, .7]], "events": [{"name": "land", "time": .7}], "keys": [
    {"t": 0, "hips": {"move": [0, -.012, 0], "bend": 0}, "arms": {"upper": [.2, -1, 0]}, "feet": {"at": [.12, 0], "up": 0, "heel": 0}},
    {"t": .25, "hips": {"move": [0, -.2, -.07], "bend": 25}, "arms": {"upper": [.3, -.8, -.6]}, "feet": {"heel": 0}},
    {"t": .4, "hips": {"move": [0, .02, 0], "bend": 3}, "arms": {"upper": [.4, -.2, .8]}, "feet": {"heel": 50, "up": 0}},
    {"t": .55, "feet": {"up": .05}},
    {"t": .7, "hips": {"move": [0, -.05, 0], "bend": 10}, "feet": {"heel": 12, "up": 0}},
    {"t": .78, "feet": {"heel": 0}},
    {"t": .9, "hips": {"move": [0, -.18, -.06], "bend": 24}},
    {"t": 1.3, "hips": {"move": [0, -.012, 0], "bend": 0}, "arms": {"upper": [.2, -1, 0]}, "feet": {"at": [.12, 0]}}]}

WALK = {"name": "Walk", "duration": 1, "loop": True, "speed": 1.3, "mirror": True, "keys": [
    {"t": 0, "hips": {"move": [0, -.04, 0], "turn": -5}, "chest": {"turn": 9}, "left_foot": {"at": [.1, .33], "up": 0, "heel": -18}, "right_foot": {"at": [.1, -.32], "up": 0, "heel": 26},
     "left_arm": {"upper": [.2, -1, -.4], "fore": [.12, -1, -.05]}, "right_arm": {"upper": [.2, -1, .3], "fore": [.05, -.9, .6]}},
    {"t": .1, "hips": {"move": [.015, -.065, 0]}, "left_foot": {"heel": 0}, "right_foot": {"at": [.1, -.32], "up": 0, "heel": 56}},
    {"t": .28, "hips": {"move": [.025, -.015, 0]}, "right_foot": {"at": [.1, .3], "up": .06, "heel": 34}},
    {"t": .32, "left_foot": {"at": [.1, .33], "up": 0, "heel": 0}},
    {"t": .45, "right_foot": {"at": [.1, .95], "up": .025, "heel": -14}}]}
