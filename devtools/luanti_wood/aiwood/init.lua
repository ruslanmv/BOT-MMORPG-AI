-- aiwood: development-only helper mod for devtools/luanti_wood (labels, start spots, scoring).
-- The player (the AI) never sees anything this mod writes: it gets the game picture only.
--
-- Protocol: Python writes <world>/cmd.json ({"id": n, "op": ...}); the mod answers in <world>/ans-<id>.json.
-- Every server step it also appends the player's true state to <world>/state.jsonl (scoring and label checks).
local wp = minetest.get_worldpath()
local last_id = 0
local log_state = false
local state_f = nil
local t0 = minetest.get_us_time()

local function now() return (minetest.get_us_time() - t0) / 1e6 end
local function me() return minetest.get_connected_players()[1] end

local function answer(id, data)
  data.id = id
  data.t = now()
  minetest.safe_file_write(wp .. "/ans-" .. id .. ".json", minetest.write_json(data))
end

-- What a block is, for the label grid. Plants and other see-through, walk-through things are skipped by the ray.
local kinds = {}
local function kind_of(name)
  local k = kinds[name]
  if k then return k end
  local d = minetest.registered_nodes[name]
  if not d then k = "other"
  elseif minetest.get_item_group(name, "tree") > 0 then k = "trunk"
  elseif minetest.get_item_group(name, "leaves") > 0 or d.drawtype == "allfaces_optional" then k = "leaves"
  elseif d.liquidtype and d.liquidtype ~= "none" then k = "water"
  elseif d.walkable == false then k = "skip"
  else k = "solid" end
  kinds[name] = k
  return k
end

local function basis(yaw, pitch)
  local sy, cy, sp, cp = math.sin(yaw), math.cos(yaw), math.sin(pitch), math.cos(pitch)
  return {x = -sy * cp, y = -sp, z = cy * cp}, {x = cy, y = 0, z = sy}, {x = -sy * sp, y = cp, z = cy * sp}
end

local function first_hit(eye, dir, range)
  local stop = {x = eye.x + dir.x * range, y = eye.y + dir.y * range, z = eye.z + dir.z * range}
  for hit in minetest.raycast(eye, stop, false, true) do
    if hit.type == "node" then
      local name = minetest.get_node(hit.under).name
      local k = kind_of(name)
      if k ~= "skip" then
        return k, vector.distance(eye, hit.intersection_point or hit.under), hit.under, name
      end
    end
  end
  return "sky", range
end

local function eye_of(p)
  local pos = p:get_pos()
  return {x = pos.x, y = pos.y + (p:get_properties().eye_height or 1.47), z = pos.z}
end

local code = {sky = "0", solid = "1", leaves = "2", trunk = "3", water = "4"}

-- One label grid: cols x rows cells over the picture, sub x sub rays per cell. A cell is "trunk" when any of its
-- rays hits a trunk; otherwise its most common kind. dist = nearest trunk hit in the cell (or mean of the rest).
local function label(p, o)
  local fovy = math.rad(o.fov or 72)
  local ty = math.tan(fovy / 2)
  local tx = ty * (o.aspect or 16 / 9)
  local f, r, u = basis(p:get_look_horizontal(), p:get_look_vertical())
  local eye, range, sub = eye_of(p), o.range or 60, o.sub or 1
  local kinds_s, dists = {}, {}
  for j = 0, o.rows - 1 do
    for i = 0, o.cols - 1 do
      local n, best_trunk, sum = {}, nil, 0
      for b = 0, sub - 1 do
        for a = 0, sub - 1 do
          local x = ((i + (a + 0.5) / sub) / o.cols * 2 - 1) * tx
          local y = (1 - (j + (b + 0.5) / sub) / o.rows * 2) * ty
          local d = vector.normalize({x = f.x + r.x * x + u.x * y, y = f.y + r.y * x + u.y * y, z = f.z + r.z * x + u.z * y})
          local k, dist = first_hit(eye, d, range)
          n[k] = (n[k] or 0) + 1
          sum = sum + dist
          if k == "trunk" and (not best_trunk or dist < best_trunk) then best_trunk = dist end
        end
      end
      if best_trunk then
        kinds_s[#kinds_s + 1] = code.trunk
        dists[#dists + 1] = math.floor(best_trunk * 10 + 0.5) / 10
      else
        local bk, bn = "sky", 0
        for k, c in pairs(n) do if c > bn then bk, bn = k, c end end
        kinds_s[#kinds_s + 1] = code[bk] or "1"
        dists[#dists + 1] = math.floor(sum / (sub * sub) * 10 + 0.5) / 10
      end
    end
  end
  return table.concat(kinds_s), dists
end

local function logs_of(p)
  local n = 0
  for _, st in ipairs(p:get_inventory():get_list("main") or {}) do
    if minetest.get_item_group(st:get_name(), "tree") > 0 then n = n + st:get_count() end
  end
  return n
end

local function state(p)
  local pos, eye = p:get_pos(), eye_of(p)
  local k, dist, under, name = first_hit(eye, p:get_look_dir(), 60)
  local c = p:get_player_control()
  return {t = now(), x = pos.x, y = pos.y, z = pos.z, yaw = p:get_look_horizontal(), pitch = p:get_look_vertical(),
    kind = k, dist = dist, node = name, logs = logs_of(p), hp = p:get_hp(), dig = c.dig or c.LMB, up = c.up, jump = c.jump}
end

-- The ground under (x, z): the top solid block with two free blocks above it.
local function ground(x, z, y1, y0)
  for y = y1, y0, -1 do
    local n = minetest.get_node({x = x, y = y, z = z}).name
    local k = kind_of(n)
    if n ~= "ignore" and n ~= "air" and k ~= "skip" then
      if k ~= "solid" then return nil, k end
      return y, n
    end
  end
  return nil, "none"
end

local ops = {}

function ops.ping(id, o) answer(id, {ok = true, player = me() ~= nil}) end

function ops.look(id, o)
  local p = me()
  if o.x then p:set_pos({x = o.x, y = o.y, z = o.z}) end
  if o.yaw then p:set_look_horizontal(o.yaw) end
  if o.pitch then p:set_look_vertical(o.pitch) end
  answer(id, {ok = true})
end

function ops.state(id, o) answer(id, state(me())) end

function ops.label(id, o)
  local a = minetest.get_us_time()
  local p = me()
  local k, d = label(p, o)
  local s = state(p)
  s.kinds, s.dists, s.ms = k, d, (minetest.get_us_time() - a) / 1000
  answer(id, s)
end

function ops.hold(id, o) -- put something (or nothing) in the hand, for recording only
  local inv = me():get_inventory()
  inv:set_list("main", {})
  if o.item and o.item ~= "" then inv:set_stack("main", 1, ItemStack(o.item)) end
  answer(id, {ok = true})
end

function ops.time(id, o) minetest.set_timeofday(o.tod); answer(id, {ok = true}) end

function ops.physics(id, o) -- slow-motion filming: the whole player runs at o.s of normal speed
  local s = o.s or 1
  me():set_physics_override({speed = s, jump = s, gravity = s * s})
  answer(id, {ok = true})
end

function ops.logstate(id, o)
  log_state = o.on
  if o.on and not state_f then state_f = io.open(wp .. "/state.jsonl", "a") end
  if not o.on and state_f then state_f:close(); state_f = nil end
  answer(id, {ok = true})
end

-- Make the land around (x, z) exist, then list its trunks and ground spots.
function ops.survey(id, o)
  local r, y0, y1 = o.r or 48, o.y0 or -8, o.y1 or 88
  local p1, p2 = {x = o.x - r, y = y0, z = o.z - r}, {x = o.x + r, y = y1, z = o.z + r}
  minetest.emerge_area(p1, p2, function(_, _, left)
    if left > 0 then return end
    minetest.after(0.2, function()
      local trunks = minetest.find_nodes_in_area(p1, p2, {"group:tree"})
      local out, spots = {}, {}
      for i, q in ipairs(trunks) do if i <= 6000 then out[#out + 1] = {q.x, q.y, q.z} end end
      local rnd = PcgRandom(o.seed or 1)
      for _ = 1, o.tries or 400 do
        local x, z = rnd:next(o.x - r + 4, o.x + r - 4), rnd:next(o.z - r + 4, o.z + r - 4)
        local y, name = ground(x, z, y1, y0)
        if y then spots[#spots + 1] = {x, y, z, name} end
        if #spots >= (o.spots or 60) then break end
      end
      answer(id, {trunks = out, n_trunks = #trunks, spots = spots})
    end)
  end)
end

local poll = 0
minetest.register_globalstep(function(dtime)
  local p = me()
  if not p then return end
  if log_state and state_f then state_f:write(minetest.write_json(state(p)) .. "\n"); state_f:flush() end
  poll = poll + dtime
  if poll < 0.04 then return end
  poll = 0
  local f = io.open(wp .. "/cmd.json", "r")
  if not f then return end
  local txt = f:read("*a")
  f:close()
  local o = minetest.parse_json(txt or "")
  if not o or not o.id or o.id == last_id then return end
  last_id = o.id
  local fn = ops[o.op]
  if not fn then answer(o.id, {error = "unknown op " .. tostring(o.op)}); return end
  local ok, err = pcall(fn, o.id, o)
  if not ok then answer(o.id, {error = tostring(err)}) end
end)

minetest.register_on_dignode(function(pos, old, digger)
  if state_f and digger then
    state_f:write(minetest.write_json({t = now(), event = "dig", node = old.name, x = pos.x, y = pos.y, z = pos.z}) .. "\n")
    state_f:flush()
  end
end)
