-- aimaze: builds one maze from a layout file, and opens or shuts a corridor while playing (development only).
-- The layout comes from devtools/explore/maze.py. The player (the AI) sees only the walls this puts up.
-- <world>/maze-cmd.json {"id": n, "op": ...} -> <world>/maze-ans-<id>.json, like aiwood and aiquest.
local wp = minetest.get_worldpath()
local last_id = 0
local FLOOR, TOP = 8, 11 -- floor height and the highest wall block

local function answer(id, data)
  data.id = id
  minetest.safe_file_write(wp .. "/maze-ans-" .. id .. ".json", minetest.write_json(data))
end

minetest.register_on_joinplayer(function(p)
  p:hud_set_flags({hotbar = false, crosshair = false, wielditem = false, minimap = false, healthbar = false, breathbar = false})
end)

local ops = {}

function ops.build(id, o) -- o.w, o.h blocks; o.walls {{x, z, node}}; o.marks {{x, z, node}} at eye height
  local a, b = {x = -8, y = FLOOR - 2, z = -8}, {x = o.w + 8, y = TOP + 6, z = o.h + 8}
  minetest.emerge_area(a, b, function(_, _, left)
    if left > 0 then return end
    local air, floor, by = {}, {}, {}
    for x = -7, o.w + 7 do for z = -7, o.h + 7 do
      floor[#floor + 1] = {x = x, y = FLOOR, z = z}
      for y = FLOOR + 1, TOP + 5 do air[#air + 1] = {x = x, y = y, z = z} end
    end end
    minetest.bulk_set_node(air, {name = "air"})
    minetest.bulk_set_node(floor, {name = "default:silver_sandstone_block"})
    for _, q in ipairs(o.walls) do
      by[q[3]] = by[q[3]] or {}
      for y = FLOOR + 1, TOP do table.insert(by[q[3]], {x = q[1], y = y, z = q[2]}) end
    end
    for name, at in pairs(by) do minetest.bulk_set_node(at, {name = name}) end
    for _, q in ipairs(o.marks or {}) do minetest.set_node({x = q[1], y = FLOOR + 2, z = q[2]}, {name = q[3]}) end
    minetest.fix_light(a, b)
    answer(id, {ok = true, walls = #o.walls})
  end)
end

function ops.shut(id, o) -- o.at {{x, z}}: a wall across a corridor; o.open = true takes it away again
  for _, q in ipairs(o.at) do for y = FLOOR + 1, TOP do
    minetest.set_node({x = q[1], y = y, z = q[2]}, {name = o.open and "air" or "default:brick"})
  end end
  answer(id, {ok = true})
end

function ops.put(id, o) -- start of a run, or a labelled picture
  local p = minetest.get_connected_players()[1]
  p:set_velocity({x = 0, y = 0, z = 0})
  p:set_pos({x = o.x, y = FLOOR + 0.51, z = o.z})
  p:set_look_horizontal(o.yaw)
  p:set_look_vertical(o.pitch or 0.05)
  answer(id, {ok = true})
end

function ops.where(id, o) -- the referee only
  local p = minetest.get_connected_players()[1]
  local q = p:get_pos()
  answer(id, {x = q.x, y = q.y, z = q.z, yaw = p:get_look_horizontal(), pitch = p:get_look_vertical()})
end

local poll = 0
minetest.register_globalstep(function(dt)
  if not minetest.get_connected_players()[1] then return end
  poll = poll + dt
  if poll < 0.04 then return end
  poll = 0
  local f = io.open(wp .. "/maze-cmd.json", "r")
  if not f then return end
  local o = minetest.parse_json(f:read("*a") or "")
  f:close()
  if not o or not o.id or o.id == last_id then return end
  last_id = o.id
  local ok, err = pcall(ops[o.op] or function() error("unknown op") end, o.id, o)
  if not ok then answer(o.id, {error = tostring(err)}) end
end)
