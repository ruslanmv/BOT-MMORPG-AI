-- arena: start a match without menus (mode, map, team and seed come from the settings)
local S = function(k, d) return minetest.settings:get(k) or d end
local MAP, TEAM, SEED = S("arena_map", "littletown"), S("arena_team", "blue"), tonumber(S("arena_seed", "1"))
minetest.get_server_status = function() return "" end
minetest.send_join_message = function() end
default_timer = 6 -- seconds before a round starts

Modes.DoVotes = function() Modes.CommenceMatchWithSelectedMode("Classic") end
maps.DoVotes = function()
	math.randomseed(SEED)
	maps.Votes.WinnerMap = MAP
	maps.Votes.CurrentlyVoting = false
	minetest.after(0.2, function() maps.ProceedWithNewMap(maps.Votes.CACHE_FUNC) end)
end
bs.show_menu_and_expire = function(player) bs.allocate_to_team(player, TEAM, true) end

-- older game, newer engine: a missing second size value stops the server
minetest.register_on_joinplayer(function(p)
	local mt = getmetatable(p)
	if mt.arena then return end
	mt.arena = true
	local add = mt.hud_add
	mt.hud_add = function(self, def)
		for _, k in ipairs({"size", "scale"}) do
			if type(def[k]) == "table" and def[k].x and not def[k].y then def[k].y = def[k].x end
		end
		return add(self, def)
	end
end)

-- ---------------------------------------------------------------------------------------------------------------
-- Filming only: the whole world in slow motion (arena_speed < 1), so that a computer without a graphics card can draw every
-- picture. The film is played back at normal speed. The server still makes about 48 steps per real second, so the soldiers' code is only
-- called every STEP seconds of the game: they get as many steps, and so as many decisions, per second of the game as at normal speed.
local SPEED, STEP = tonumber(S("arena_speed", "1")) or 1, 0.0205
if SPEED < 1 then
	minetest.register_on_mods_loaded(function()
		for i, f in ipairs(minetest.registered_globalsteps) do -- minetest.after runs in one of these too
			local sum = 0
			local g = function(dt)
				sum = sum + dt * SPEED
				if sum < STEP then return end
				local d = sum
				sum = 0
				return f(d)
			end
			minetest.registered_globalsteps[i] = g
			if minetest.callback_origins then minetest.callback_origins[g] = minetest.callback_origins[f] end
		end
		for _, def in pairs(minetest.registered_entities) do
			local f = def.on_step
			if f then
				def.on_step = function(self, dt, ...)
					self.arena_sum = (self.arena_sum or 0) + dt * SPEED
					if self.arena_sum < STEP then return end
					local d = self.arena_sum
					self.arena_sum = 0
					return f(self, d, ...)
				end
			end
		end
	end)
	minetest.register_on_joinplayer(function(p)
		local mt = getmetatable(p)
		if mt.arena_slow then return end
		mt.arena_slow = true
		for name, k in pairs({set_velocity = SPEED, add_velocity = SPEED, set_acceleration = SPEED * SPEED}) do
			local f = mt[name]
			mt[name] = function(self, v) return f(self, vector.multiply(v, k)) end
		end
		local get = mt.get_velocity
		mt.get_velocity = function(self) local v = get(self); return v and vector.multiply(v, 1 / SPEED) end
		local anim, rate = mt.set_animation, mt.set_animation_frame_speed
		mt.set_animation = function(self, range, speed, ...) return anim(self, range, (speed or 15) * SPEED, ...) end
		mt.set_animation_frame_speed = function(self, speed) return rate(self, (speed or 15) * SPEED) end
	end)
end

-- ---------------------------------------------------------------------------------------------------------------
-- Development door (recording, scoring, checks). The AI never sees any of this.
-- Python writes <world>/cmd.json ({"id": n, "op": ...}), the answer comes in <world>/ans-<id>.json.
local wp, t0 = minetest.get_worldpath(), minetest.get_us_time()
local function now() return (minetest.get_us_time() - t0) / 1e6 end
local function me() return minetest.get_connected_players()[1] end
local function answer(id, data)
	data.id, data.t = id, now()
	minetest.safe_file_write(wp .. "/ans-" .. id .. ".json", minetest.write_json(data))
end
local log_f
local function event(e)
	if not log_f then return end
	e.t = now()
	log_f:write(minetest.write_json(e) .. "\n")
	log_f:flush()
end

-- Still soldiers for training pictures: the same body, skins, guns and movements as the game's own soldiers.
local GUNS = {"g36", "luger", "ak47", "deagle", "m16", "beretta", "scar", "m1991", "makarov", "glock17"}
local POSES = {stand = {x = 0, y = 79}, walk = {x = 168, y = 187}, mine = {x = 189, y = 198}, walk_mine = {x = 200, y = 219}}
minetest.register_entity("arena:soldier", {
	initial_properties = {visual = "mesh", mesh = "character.b3d", textures = {"character.png"}, physical = false, pointable = true,
		collisionbox = {-0.3, 0, -0.3, 0.3, 1.7, 0.3}, selectionbox = {-0.3, 0, -0.3, 0.3, 1.7, 0.3}, static_save = false},
})
minetest.register_entity("arena:gun", {
	initial_properties = {visual = "wielditem", textures = {"wield3d:hand"}, visual_size = {x = 0.25, y = 0.25}, physical = false, pointable = false, static_save = false},
})
local staged, freeze = {}, false

-- everybody with a team who is alive: {obj, team, name}
local function people()
	local out = {}
	for _, s in ipairs(staged) do if s.obj:get_pos() then out[#out + 1] = s end end
	for name, d in pairs(bots.data) do
		if d.object and d.object:get_pos() and d.object:get_hp() > 0 then out[#out + 1] = {obj = d.object, team = d.team, name = name} end
	end
	return out
end

local function solid(name)
	local d = minetest.registered_nodes[name]
	if not d then return true end
	return not (d.drawtype == "airlike" or d.drawtype == "plantlike" or d.drawtype == "torchlike" or d.drawtype == "signlike"
		or d.drawtype == "firelike" or d.drawtype:find("glasslike") or (d.paramtype == "light" and d.walkable == false))
end
local function blocked(a, b) -- a block between two points (glass and plants don't hide anybody)
	for h in minetest.raycast(a, b, false, true) do
		if h.type == "node" and solid(minetest.get_node(h.under).name) then return true end
	end
	return false
end
local function basis(yaw, pitch)
	local sy, cy, sp, cp = math.sin(yaw), math.cos(yaw), math.sin(pitch), math.cos(pitch)
	return {x = -sy * cp, y = -sp, z = cy * cp}, {x = cy, y = 0, z = sy}, {x = -sy * sp, y = cp, z = cy * sp}
end
local function eye_of(p) local q = p:get_pos(); return {x = q.x, y = q.y + (p:get_properties().eye_height or 1.47), z = q.z} end

local ops = {}
function ops.ping(id) answer(id, {ok = true, player = me() ~= nil, map = maps.current_map and maps.current_map.name, started = bs_match.match_is_started}) end

-- people on the picture: where (box in -1..1), how far, how much of the body can be seen, friend or enemy; plus a grid of
-- the world: 0 sky, 1 wall, 2 ground, and the distance.
function ops.label(id, o)
	local a, p = minetest.get_us_time(), me()
	local ty = math.tan(math.rad(o.fov or 72) / 2)
	local tx = ty * (o.aspect or 16 / 9)
	local f, r, u = basis(p:get_look_horizontal(), p:get_look_vertical())
	local eye = eye_of(p)
	local function proj(q)
		local d = vector.subtract(q, eye)
		local z = vector.dot(d, f)
		if z < 0.15 then return nil end
		return vector.dot(d, r) / z / tx, vector.dot(d, u) / z / ty
	end
	local mine, list = bs.get_player_team_css(p), {}
	if not mine or mine == "" then mine = TEAM end
	for _, s in ipairs(people()) do
		local q = s.obj:get_pos()
		local dist = vector.distance(eye, {x = q.x, y = q.y + 1.2, z = q.z})
		if dist < (o.range or 60) then
			local x0, x1, y0, y1, seen, n = 9, -9, 9, -9, 0, 0
			local ok = true
			for _, h in ipairs({0.02, 1.75}) do
				for _, w in ipairs({-0.28, 0.28}) do
					local x, y = proj({x = q.x + r.x * w, y = q.y + h, z = q.z + r.z * w})
					if not x then ok = false else x0, x1, y0, y1 = math.min(x0, x), math.max(x1, x), math.min(y0, y), math.max(y1, y) end
				end
			end
			if ok and x1 > -1 and x0 < 1 and y1 > -1 and y0 < 1 then
				local parts = {}
				for _, h in ipairs({0.25, 0.7, 1.05, 1.35, 1.6}) do
					for _, w in ipairs({-0.17, 0, 0.17}) do
						local c = {x = q.x + r.x * w, y = q.y + h, z = q.z + r.z * w}
						local x, y = proj(c)
						n = n + 1
						if x and math.abs(x) < 1 and math.abs(y) < 1 and not blocked(eye, c) then seen = seen + 1; parts[#parts + 1] = h end
					end
				end
				if seen > 0 then
					local cx, cy = proj({x = q.x, y = q.y + 1.15, z = q.z})
					list[#list + 1] = {x0, y0, x1, y1, seen / n, dist, s.team == mine and 1 or 2, cx, cy, parts[1], parts[#parts]}
				end
			end
		end
	end
	local kinds, dists = {}, {}
	if o.cols then
		for j = 0, o.rows - 1 do
			for i = 0, o.cols - 1 do
				local x, y = ((i + 0.5) / o.cols * 2 - 1) * tx, (1 - (j + 0.5) / o.rows * 2) * ty
				local d = vector.normalize({x = f.x + r.x * x + u.x * y, y = f.y + r.y * x + u.y * y, z = f.z + r.z * x + u.z * y})
				local k, m = 0, 60
				for h in minetest.raycast(eye, vector.add(eye, vector.multiply(d, 60)), false, true) do
					if h.type == "node" and solid(minetest.get_node(h.under).name) then
						k = h.intersection_normal and h.intersection_normal.y > 0.5 and 2 or 1
						m = vector.distance(eye, h.intersection_point or h.under)
						break
					end
				end
				kinds[#kinds + 1] = k
				dists[#dists + 1] = math.floor(m * 10 + 0.5) / 10
			end
		end
	end
	answer(id, {people = list, kinds = table.concat(kinds), dists = dists, ms = (minetest.get_us_time() - a) / 1000,
		yaw = p:get_look_horizontal(), pitch = p:get_look_vertical()})
end

function ops.look(id, o)
	local p = me()
	if o.x then p:set_pos({x = o.x, y = o.y, z = o.z}) end
	if o.fly ~= nil then p:set_physics_override({gravity = o.fly and 0 or 1, speed = o.fly and 0 or 1}) end
	p:set_look_horizontal(o.yaw)
	p:set_look_vertical(o.pitch)
	answer(id, {ok = true})
end

-- places in the map where a person can stand, well spread
function ops.spots(id, o)
	local m, rnd, out = maps.current_map, PcgRandom(o.seed or 1), {}
	local lo, hi = vector.sort(m.pos1, m.pos2)
	for _ = 1, o.tries or 4000 do
		local x, z, y = rnd:next(lo.x + 2, hi.x - 2), rnd:next(lo.z + 2, hi.z - 2), rnd:next(lo.y + 1, hi.y - 3)
		local free = 0
		for yy = y, math.max(lo.y, y - 12), -1 do
			local n = minetest.get_node({x = x, y = yy, z = z}).name
			local d = minetest.registered_nodes[n]
			if n == "ignore" then break end
			if d and d.walkable then
				if free >= 2 and solid(n) then out[#out + 1] = {x, yy + 0.51, z} end
				break
			end
			free = free + 1
		end
		if #out >= (o.n or 200) then break end
	end
	answer(id, {spots = out, teams = m.teams, lo = lo, hi = hi})
end

function ops.stage(id, o)
	for _, s in ipairs(staged) do s.obj:remove() end
	staged = {}
	for _, q in ipairs(o.people or {}) do
		local obj = minetest.add_entity({x = q.x, y = q.y, z = q.z}, "arena:soldier")
		obj:set_properties({textures = {"character.png^player_" .. q.team .. "_overlay.png"}})
		obj:set_yaw(q.yaw)
		local a = POSES[q.pose] or POSES.stand
		local fr = a.x + math.floor((a.y - a.x) * q.phase)
		obj:set_animation({x = fr, y = fr}, 0, 0)
		if q.gun then
			local g = minetest.add_entity({x = q.x, y = q.y, z = q.z}, "arena:gun")
			g:set_properties({textures = {"rangedweapons:" .. GUNS[q.gun]}})
			g:set_attach(obj, "Arm_Right", {x = 0, y = 5.5, z = 3}, {x = -90, y = 225, z = 90})
		end
		staged[#staged + 1] = {obj = obj, team = q.team, name = "staged"}
	end
	answer(id, {ok = true})
end

function ops.nobots(id) -- recording: only staged soldiers, and no round that ends
	config.DisableTimer = true
	for _, d in pairs(bots.data) do if d.object then d.object:remove(); d.object = nil end end
	bots.restart_bots = function() end
	answer(id, {ok = true})
end
function ops.time(id, o) minetest.set_timeofday(o.tod); answer(id, {ok = true}) end
function ops.log(id, o)
	if o.on and not log_f then log_f = io.open(wp .. "/events.jsonl", "a") end
	if not o.on and log_f then log_f:close(); log_f = nil end
	answer(id, {ok = true})
end
function ops.state(id)
	local p = me()
	local q = p:get_pos()
	answer(id, {x = q.x, y = q.y, z = q.z, yaw = p:get_look_horizontal(), pitch = p:get_look_vertical(), hp = p:get_hp(),
		alive = not bs.spectator[p:get_player_name()], started = bs_match.match_is_started, time = time})
end

-- score: every hit on a soldier, by whom, on whom
minetest.register_on_mods_loaded(function()
	for name, def in pairs(minetest.registered_entities) do
		if name:sub(1, 8) == "bs_bots:" and def.bot_name then
			local old = def.on_punch
			def.on_punch = function(self, puncher, a, b, c, damage)
				local d = bots.data[self.bot_name]
				local hp = self.object:get_hp()
				local by = puncher and (puncher:is_player() and "player" or (puncher:get_luaentity() or {}).bot_name) or "?"
				event({event = "hit", by = by, on = self.bot_name, team = d and d.team, damage = damage, hp = hp, down = hp - (damage or 0) <= 0})
				return old(self, puncher, a, b, c, damage)
			end
		end
	end
end)
minetest.register_on_punchplayer(function(p, hitter, _, _, _, damage)
	event({event = "hurt", damage = damage, hp = p:get_hp()})
end)
bs_match.register_OnMatchStart(function() event({event = "round"}) end)
bs_match.register_OnEndMatch(function(winner) event({event = "end", winner = winner}) end)

local poll = 0
minetest.register_globalstep(function(dtime)
	local p = me()
	if not p then return end
	if log_f and bs_match.match_is_started then
		local q, who = p:get_pos(), {}
		for _, s in ipairs(people()) do
			local w = s.obj:get_pos()
			who[#who + 1] = {s.name, s.team == TEAM and 1 or 2, math.floor(w.x * 10) / 10, math.floor(w.y * 10) / 10, math.floor(w.z * 10) / 10}
		end
		event({x = q.x, y = q.y, z = q.z, yaw = p:get_look_horizontal(), pitch = p:get_look_vertical(), hp = p:get_hp(),
			alive = not bs.spectator[p:get_player_name()], people = who})
	end
	poll = poll + dtime
	if poll < 0.03 then return end
	poll = 0
	local f = io.open(wp .. "/cmd.json", "r")
	if not f then return end
	local txt = f:read("*a")
	f:close()
	local o = minetest.parse_json(txt or "")
	if not o or not o.id or o.id == ops.last then return end
	ops.last = o.id
	local fn = ops[o.op]
	if type(fn) ~= "function" then answer(o.id, {error = "unknown op " .. tostring(o.op)}); return end
	local ok, err = pcall(fn, o.id, o)
	if not ok then answer(o.id, {error = tostring(err)}) end
end)

-- recording only: nothing hurts the camera
if minetest.settings:get_bool("arena_safe", false) then
	minetest.register_on_player_hpchange(function() return 0 end, true)
end

-- no chat lines over the picture (they say who shoots at whom; the AI should use its eyes)
if minetest.settings:get_bool("arena_quiet", true) then
	local wait = 0
	-- the game writes every soldier's name in the colour of the team over the head: that would give the answer away
	minetest.register_on_mods_loaded(function()
		if rawget(_G, "cs_nametag") then cs_nametag.ApplyNametag = function() end end
	end)
	minetest.register_globalstep(function(dtime)
		wait = wait + dtime
		if wait < 0.5 then return end
		wait = 0
		for _, p in ipairs(minetest.get_connected_players()) do
			if p:hud_get_flags().chat ~= false then p:hud_set_flags({chat = false}) end
			for id, h in pairs(p.hud_get_all and p:hud_get_all() or {}) do
				if type(h.text) == "string" and h.text:find("Press dig button", 1, true) then p:hud_change(id, "text", "") end
			end
		end
	end)
end
