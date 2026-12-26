-- aiquest: our own small open-world practice mod (development only), next to aiwood (commands, labels, positions).
-- The player (the AI) sees only what this draws on the screen: a goal marker with its distance and a round map.
-- <world>/quest-cmd.json {"id": n, "op": ...} -> <world>/quest-ans-<id>.json, like aiwood.
local wp = minetest.get_worldpath()
local last_id, goal = 0, nil
local ids = {}

local function me() return minetest.get_connected_players()[1] end
local function answer(id, data)
  data.id = id
  minetest.safe_file_write(wp .. "/quest-ans-" .. id .. ".json", minetest.write_json(data))
end

local function screen(p)
  p:hud_set_flags({minimap = true, minimap_radar = false, hotbar = false, crosshair = false, wielditem = false})
end
minetest.register_on_joinplayer(function(p)
  screen(p)
  minetest.after(0.5, function() if p:is_player() then screen(p) end end) -- after the map mod switched it off
end)

-- The game's map mod shows the round map only while a map is carried, and checks every few seconds. Here: always.
if minetest.global_exists("map") then map.update_hud_flags = function(p) p:hud_set_flags({minimap = true, minimap_radar = false}) end end

local function clear(p)
  for _, h in pairs(ids) do p:hud_remove(h) end
  ids = {}
end

local function flat(p) -- distance over the ground to the goal
  local q = p:get_pos()
  return math.sqrt((q.x - goal.x) ^ 2 + (q.z - goal.z) ^ 2)
end

local ops = {}

-- Put the goal somewhere: a yellow diamond on the screen (also through hills, like in big open-world games) + metres.
function ops.goal(id, o)
  local p = me()
  clear(p)
  goal = {x = o.x, y = o.y, z = o.z, r = o.r or 4, since = minetest.get_us_time()}
  goal.start = flat(p)
  local at = {x = o.x, y = o.y + 2.5, z = o.z}
  ids.mark = p:hud_add({hud_elem_type = "image_waypoint", world_pos = at, text = "aiquest_marker.png",
    scale = {x = o.scale or 1, y = o.scale or 1}, alignment = {x = 0, y = 0}, z_index = 5})
  ids.far = p:hud_add({hud_elem_type = "waypoint", world_pos = at, name = "", text = "m", precision = 1,
    number = 0xFFE27A, offset = {x = 0, y = 26}, alignment = {x = 0, y = 1}, z_index = 5})
  answer(id, {ok = true, dist = goal.start})
end

function ops.where(id, o)
  local p = me()
  local q = p:get_pos()
  local r = {x = q.x, y = q.y, z = q.z, yaw = p:get_look_horizontal(), pitch = p:get_look_vertical()}
  if goal then
    r.dist, r.start, r.done = flat(p), goal.start, goal.done or false
    r.seconds = ((goal.done or minetest.get_us_time()) - goal.since) / 1e6
    r.done = goal.done ~= nil
  end
  answer(id, r)
end

local poll = 0
minetest.register_globalstep(function(dt)
  local p = me()
  if not p then return end
  if goal and not goal.done and flat(p) <= goal.r and math.abs(p:get_pos().y - goal.y) < 6 then
    goal.done = minetest.get_us_time() -- reached: the marker goes away, the same way the player sees it
    clear(p)
  end
  poll = poll + dt
  if poll < 0.04 then return end
  poll = 0
  local f = io.open(wp .. "/quest-cmd.json", "r")
  if not f then return end
  local o = minetest.parse_json(f:read("*a") or "")
  f:close()
  if not o or not o.id or o.id == last_id then return end
  last_id = o.id
  local ok, err = pcall(ops[o.op] or function() error("unknown op") end, o.id, o)
  if not ok then answer(o.id, {error = tostring(err)}) end
end)
