import nmmo
from nmmo.core import action as A
from nmmo.lib import material as M

print(
    "impassible", sorted(M.Impassible.indices), "habitable", sorted(M.Habitable.indices)
)
env = nmmo.Env()
obs, info = env.reset(seed=2)
e = env.realm.players[1]
print("start", e.row.val, e.col.val)
obs, *_ = env.step({1: {A.Move: {A.Direction: A.Direction.edges.index(A.North)}}})
print("after North", e.row.val, e.col.val)
obs, *_ = env.step({1: {A.Move: {A.Direction: 2}}})
print("after East", e.row.val, e.col.val)
obs, *_ = env.step({1: {"Move": {"Direction": 1}}})
print("after South (str keys)", e.row.val, e.col.val)
