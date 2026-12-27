-- The split version (docs/zerok-model-plan.md, step M0): the same bot as ../survivor.lua, but every big choice is made in one place,
-- so that something else than the script can make it. choose = 0: the script chooses (checked to give the same orders as
-- ../survivor.lua, tests/test_zerok_choices.py). choose = 1: an even random choice among what is possible at that moment.
-- Zero-K survivor: our own bot for the game's survival mode (waves of aliens). Rules with a few numbers that practice can
-- change; not a neural network. It is a normal local add-on ("widget"): it sees and orders only what the player can.
-- See docs/zerok-survivor-task.md.
function widget:GetInfo()
	return { name = "BOTMMO survivor", desc = "Survives the alien waves", author = "BOT-MMORPG-AI", date = "2026-12-26", license = "GPL-2.0-or-later", layer = 0, enabled = true }
end

local P = { cons = 6, mexes = 12, erate = 1.25, guard = 0.25, ring = 330, spread = 260, laser = 3, missile = 2, riot = 2, heavy = 1.5, flak = 0.2, gauss = 0.5,
	caretakers = 4, fusion_after = 9, first_gun = 0.9, gun_rate = 4, reach = 2200, eggs = 1, eggs_below = 80, flee = 380, early_ring = 0.45, grow = 10, cons_early = 4, mexes_early = 6, riot_first = 2, brave = 3, mine_guns = 1, mine_guard = 5, army = 9, army_grow = 1.6, army_max = 45, army_first = 2, pack = 6, pack_grow = 0.35, tough_from = 9, tough_share = 0.4, hunt = 3600, home_help = 8, cell = 800, power_base = 14, power_grow = 1.6, wake = 1, rich = 260, patience = 35, facs = 2, minutes = 60, debug = 0, choose = 0, rseed = 1, hold = 30 } --@NUMBERS@

local floor, max, min, sqrt, huge, random = math.floor, math.max, math.min, math.sqrt, math.huge, math.random
local MAPX, MAPZ = Game.mapSizeX, Game.mapSizeZ
local me, ally, bx, bz
local spots, claimed, seen, D = {}, {}, {}, {}
local NAMES = { mex = "staticmex", solar = "energysolar", fusion = "energyfusion", laser = "turretlaser", missile = "turretmissile", riot = "turretriot",
	heavy = "turretheavylaser", flak = "turretaaflak", gauss = "turretgauss", nano = "staticcon", store = "staticstorage", fac = "factorycloak", con = "cloakcon",
	raid = "cloakraid", tough = "cloakassault", nest = "roost" }
local GUNS = { "laser", "missile", "riot", "heavy", "flak", "gauss" }
local isGun = {}
local lost, killed, nestsKilled, lastFactory = 0, 0, 0, -9999
local nests, packs, packOf, looks = {}, {}, {}, {}

local chosen, dice = {}, nil -- how often each choice was made; the random chooser's own dice (never the script's)

local function log(...) Spring.Echo("BOTMMO " .. table.concat({ ... }, " ")) end
local function chose(what) chosen[what] = (chosen[what] or 0) + 1 return true end
local function roll(n) -- three small generators (Wichmann-Hill): numbers in this game's Lua are only exact up to 16.7 million
	dice = dice or { P.rseed % 30268 + 1, P.rseed * 7 % 30306 + 1, P.rseed * 31 % 30322 + 1 }
	dice[1], dice[2], dice[3] = dice[1] * 171 % 30269, dice[2] * 172 % 30307, dice[3] * 170 % 30323
	return 1 + floor((dice[1] / 30269 + dice[2] / 30307 + dice[3] / 30323) % 1 * n) % n
end
local function shuffled(list)
	local t = {}
	for i, v in ipairs(list) do t[i] = v end
	for i = #t, 2, -1 do local j = roll(i) t[i], t[j] = t[j], t[i] end
	return t
end
local function d2(ax, az, x, z) return (ax - x) ^ 2 + (az - z) ^ 2 end

function widget:Initialize()
	if Spring.GetSpectatingState() then widgetHandler:RemoveWidget(self) return end
	me, ally = Spring.GetMyTeamID(), Spring.GetMyAllyTeamID()
	for k, n in pairs(NAMES) do D[k] = UnitDefNames[n] and UnitDefNames[n].id end
end

function widget:Update()
	if Spring.GetGameFrame() < 1 and random() < 0.05 then Spring.SendCommands("forcestart") end
end
function widget:GameStart()
	Spring.SendCommands("setmaxspeed 100") Spring.SendCommands("setminspeed 100") --@SPEED@
end

local function setup()
	local u = Spring.GetTeamUnits(me)[1]
	if not u then return false end
	bx, _, bz = Spring.GetUnitPosition(u)
	for i = 1, Spring.GetGameRulesParam("mex_count") or 0 do
		spots[i] = { x = Spring.GetGameRulesParam("mex_x" .. i), z = Spring.GetGameRulesParam("mex_z" .. i) }
	end
	for _, k in ipairs(GUNS) do isGun[D[k]] = true end
	table.sort(spots, function(a, b) return d2(a.x, a.z, bx, bz) < d2(b.x, b.z, bx, bz) end)
	for x = P.cell / 2, MAPX, P.cell do -- places to look for nests: a grid over the part of the map where they can appear
		for z = P.cell / 2, MAPZ, P.cell do
			if d2(x, z, bx, bz) < P.hunt ^ 2 and d2(x, z, bx, bz) > 500 ^ 2 then looks[#looks + 1] = { x = x, z = z, f = 0 } end
		end
	end
	log("home", floor(bx), floor(bz), "spots", #spots, "map", MAPX, MAPZ, "looks", #looks)
	return true
end

local function count(def) return Spring.GetTeamUnitDefCount(me, def) or 0 end

local function planned(def)
	local n = 0
	for _, c in pairs(claimed) do if c.def == def then n = n + 1 end end
	return n
end

local function danger(x, z, r)
	local n = 0
	for _, e in pairs(seen) do if d2(e.x, e.z, x, z) < r * r then n = n + 1 end end
	return n
end

local function free(def, x, z, gap)
	if x < 80 or z < 80 or x > MAPX - 80 or z > MAPZ - 80 then return end
	x, z = floor(x / 16) * 16, floor(z / 16) * 16
	local y = Spring.GetGroundHeight(x, z)
	if Spring.TestBuildOrder(def, x, y, z, 0) ~= 2 then return end
	local ud = UnitDefs[def]
	local hx, hz = ud.xsize * 4 + gap, ud.zsize * 4 + gap
	for _, v in ipairs(Spring.GetUnitsInRectangle(x - hx, z - hz, x + hx, z + hz)) do
		if UnitDefs[Spring.GetUnitDefID(v) or 0] and UnitDefs[Spring.GetUnitDefID(v)].isImmobile then return end
	end
	for _, s in ipairs(spots) do if d2(x, z, s.x, s.z) < 90 ^ 2 then return end end
	for _, c in pairs(claimed) do if d2(x, z, c.x, c.z) < 70 ^ 2 then return end end
	return x, y, z
end

local function gunsNear(x, z, r)
	local n = 0
	for _, v in ipairs(Spring.GetUnitsInCylinder(x, z, r, me)) do
		if isGun[Spring.GetUnitDefID(v)] and not Spring.GetUnitIsBeingBuilt(v) then n = n + 1 end
	end
	return n
end

local function near(def, x, z, from, to, gap)
	for _ = 1, 60 do
		local a, r = random() * 6.2832, from + (to - from) * random()
		local px, py, pz = free(def, x + r * math.cos(a), z + r * math.sin(a), gap)
		if px then return px, py, pz end
	end
end

-- where the aliens come from: a random alien we know of, else the middle of the map
local function front()
	local list = {}
	for _, e in pairs(seen) do list[#list + 1] = e end
	if #list > 0 then local e = list[random(#list)] return e.x, e.z end
	return MAPX / 2, MAPZ / 2
end

local function order(u, def, x, y, z)
	if not x then return false end
	Spring.GiveOrderToUnit(u, -def, { x, y, z, 0 }, 0)
	claimed[u] = { def = def, x = x, z = z, f = Spring.GetGameFrame() }
	return true
end

local function gunHere(kind, x, z)
	return near(D[kind], x, z, 0, P.spread, 8)
end

local function nextGun()
	local best, bs = nil, huge
	local minute = Spring.GetGameFrame() / 1800
	if count(D.riot) + planned(D.riot) < P.riot_first then return "riot" end -- area damage: the first wave is a swarm
	for _, k in ipairs(GUNS) do
		if P[k] > 0 and (minute > 4 or k == "laser" or k == "missile" or k == "riot") then
			local s = (count(D[k]) + planned(D[k]) + 0.5) / P[k]
			if s < bs then best, bs = k, s end
		end
	end
	return best
end

-- What a free builder can do. Each one returns true when it gave the order, nil when it is not possible now.
local WAYS = {}
function WAYS.recycle(c)
	local best, bv = nil, 0
	for _, w in ipairs(Spring.GetFeaturesInCylinder(c.x, c.z, c.com and 700 or 1100)) do
		local metal = Spring.GetFeatureResources(w) or 0
		local wx, _, wz = Spring.GetFeaturePosition(w)
		local busy = false
		for _, o in pairs(claimed) do if o.feature == w then busy = true end end
		if metal >= 4 and not busy and d2(wx, wz, bx, bz) < 1500 ^ 2 and danger(wx, wz, 350) == 0 then
			local v = metal / (120 + sqrt(d2(wx, wz, c.x, c.z)))
			if v > bv then best, bv = w, v end
		end
	end
	if best then
		local wx, wy, wz = Spring.GetFeaturePosition(best)
		Spring.GiveOrderToUnit(c.u, CMD.RECLAIM, { wx, wy, wz, 160 }, 0)
		claimed[c.u] = { feature = best, x = wx, z = wz, f = Spring.GetGameFrame() }
		return true
	end
end
function WAYS.mine(c)
	local best, bd = nil, huge
	for i, s in ipairs(spots) do
		local taken = false
		for w, o in pairs(claimed) do if w ~= c.u and o.spot == i then taken = true end end
		for _, v in ipairs(Spring.GetUnitsInCylinder(s.x, s.z, 50)) do if Spring.GetUnitDefID(v) == D.mex then taken = true end end
		local home = sqrt(d2(s.x, s.z, bx, bz))
		if not taken and home < (c.com and 700 or P.reach) and danger(s.x, s.z, 600) == 0 then
			local d = sqrt(d2(c.x, c.z, s.x, s.z)) + 0.6 * home
			if d < bd then best, bd = i, d end
		end
	end
	if best then
		local s = spots[best]
		order(c.u, D.mex, s.x, Spring.GetGroundHeight(s.x, s.z), s.z)
		claimed[c.u].spot = best
		return true
	end
end
function WAYS.power(c)
	local big = c.minute > P.fusion_after and planned(D.fusion) == 0 and (c.mi or 0) > 15
	local k = big and "fusion" or "solar"
	if order(c.u, D[k], near(D[k], bx, bz, 60, 420, 12)) then return true end
end
function WAYS.caretaker(c)
	if order(c.u, D.nano, near(D.nano, bx, bz, 40, 260, 16)) then return true end
end
function WAYS.factory(c)
	if order(c.u, D.fac, near(D.fac, bx, bz, 130, 420, 30)) then lastFactory = Spring.GetGameFrame() return true end
end
function WAYS.minegun(c) -- the nearest mines get their own guns
	for i = 1, min(#spots, P.mine_guard) do
		local s = spots[i]
		local coming = 0
		for _, o in pairs(claimed) do if isGun[o.def] and d2(o.x, o.z, s.x, s.z) < 220 ^ 2 then coming = coming + 1 end end
		if d2(s.x, s.z, bx, bz) > 350 ^ 2 and gunsNear(s.x, s.z, 260) + coming < P.mine_guns + c.minute / 10 and danger(s.x, s.z, 600) == 0
			and #Spring.GetUnitsInCylinder(s.x, s.z, 60, me) > 0 then
			local kind = (gunsNear(s.x, s.z, 260) + coming) % 2 == 0 and "riot" or "missile"
			if order(c.u, D[kind], near(D[kind], s.x, s.z, 60, 170, 8)) then return true end
		end
	end
end
function WAYS.gun(c) -- mostly on the side the aliens come from, sometimes at a far mine
	local k = c.gun or nextGun()
	local tx, tz = front()
	local len = max(1, sqrt(d2(tx, tz, bx, bz)))
	local ring = P.ring * min(1, P.early_ring + (1 - P.early_ring) * c.minute / P.grow) -- packed at first, wider later
	local gx, gz = bx + (tx - bx) / len * ring, bz + (tz - bz) / len * ring
	if random() < P.guard and c.mines > 3 then
		local s = spots[random(min(#spots, c.mines + 1))]
		if s and #Spring.GetUnitsInCylinder(s.x, s.z, 60) > 0 then gx, gz = s.x, s.z end
	end
	if order(c.u, D[k], gunHere(k, gx, gz)) then return true end
	if order(c.u, D[k], near(D[k], bx, bz, 60, 700, 8)) then return true end
end
local ALL_WAYS = { "recycle", "mine", "power", "caretaker", "factory", "minegun", "gun" }

-- Hard limits that hold for every chooser. (A way can still turn out impossible: no free place, no wreck, ...)
local function allowed(way, c)
	if way == "recycle" then return (c.m or 0) <= 250 end -- above that "back to work" would stop it at once
	if way == "caretaker" then return count(D.fac) > 0 and count(D.nano) + planned(D.nano) < P.caretakers end
	if way == "factory" then
		return count(D.fac) > 0 and #(Spring.GetTeamUnitsByDefs(me, D.fac) or {}) < P.facs and Spring.GetGameFrame() - lastFactory > 1200
	end
	return true
end

local function work(u, com)
	local x, _, z = Spring.GetUnitPosition(u)
	local _, _, _, mi = Spring.GetTeamResources(me, "metal")
	local m = Spring.GetTeamResources(me, "metal")
	local e = Spring.GetTeamResources(me, "energy")
	local mines, minute = count(D.mex), Spring.GetGameFrame() / 1800
	local c = { u = u, com = com, x = x, z = z, mi = mi, m = m, e = e, mines = mines, minute = minute }
	-- opening (a rule for every chooser): two mines, the free factory, energy
	if com and #(Spring.GetTeamUnitsByDefs(me, D.fac) or {}) == 0 and Spring.GetGameFrame() - lastFactory > 1200 and mines >= 1 then
		-- an order can arrive late when the game runs fast: never ask for a second factory while the first may be on its way
		if order(u, D.fac, near(D.fac, bx, bz, 130, 330, 30)) then lastFactory = Spring.GetGameFrame() return end
	end
	if P.choose == 1 then
		if com and mines + planned(D.mex) == 0 and lastFactory < 0 and WAYS.mine(c) then return end -- opening: the first mine
		for _, way in ipairs(shuffled(ALL_WAYS)) do -- the first possible one of a shuffled list = an even choice among the possible ones
			if allowed(way, c) and WAYS[way](c) then return chose(way) end
		end
		return
	end
	local guns = 0
	for _, k in ipairs(GUNS) do guns = guns + count(D[k]) end
	local late = minute > P.first_gun and guns < (minute - P.first_gun + 1) * P.gun_rate
	-- out of metal: recycle wrecks and the eggs that dead aliens leave
	if P.eggs > 0 and (m or 0) < P.eggs_below and not (com and minute < 3) and WAYS.recycle(c) then return chose("recycle") end
	-- metal
	if mines + planned(D.mex) < (minute < 4 and P.mexes_early or P.mexes) and not (late and random() < 0.7) and WAYS.mine(c) then return chose("mine") end
	-- energy
	-- (the game reports power income after its own sharing, so we count our panels instead: 2 each, a fusion plant 35)
	local power = 2 * (count(D.solar) + planned(D.solar)) + 35 * (count(D.fusion) + planned(D.fusion)) + 2
	if power < max((mi or 0) * P.erate + 2, P.power_base + P.power_grow * minute) and (e or 0) < 420 and WAYS.power(c) then return chose("power") end
	if count(D.fac) > 0 and minute > 3 and count(D.nano) + planned(D.nano) < min(P.caretakers, minute / 3) and WAYS.caretaker(c) then return chose("caretaker") end
	-- metal that nobody spends: one more robot factory
	if (m or 0) > P.rich + 100 and minute > 5 and P.rich > 0 and #(Spring.GetTeamUnitsByDefs(me, D.fac) or {}) < P.facs and Spring.GetGameFrame() - lastFactory > 1200
		and WAYS.factory(c) then return chose("factory") end
	c.gun = nextGun()
	if minute > 4 and P.mine_guns > 0 and WAYS.minegun(c) then return chose("minegun") end
	if WAYS.gun(c) then return chose("gun") end
end

function widget:UnitDestroyed(u, def, team, _, attacker)
	claimed[u], seen[u] = nil, nil
	if def == D.nest then nestsKilled = nestsKilled + 1 nests[u] = nil end
	if team == me then lost = lost + 1 else killed = killed + 1 end
	if P.debug > 0 and team == me and bx then
		local x, _, z = Spring.GetUnitPosition(u)
		log(string.format("t=%.0f LOST %s at %+.0f,%+.0f by %s", Spring.GetGameFrame() / 30, UnitDefs[def].name, (x or 0) - bx, (z or 0) - bz,
			attacker and UnitDefs[attacker] and UnitDefs[attacker].name or "?"))
	end
end
function widget:UnitFinished(u, def, team)
	if P.debug > 0 and team == me and bx and UnitDefs[def].isImmobile then
		local x, _, z = Spring.GetUnitPosition(u)
		log(string.format("t=%.0f built %s at %+.0f,%+.0f", Spring.GetGameFrame() / 30, UnitDefs[def].name, x - bx, z - bz))
	end
end
local function tell()
	local t = {}
	for k, n in pairs(chosen) do t[#t + 1] = k .. "=" .. n end
	table.sort(t)
	log("choices", "choose=" .. P.choose, table.concat(t, " "))
end
function widget:GameOver(w)
	tell()
	log("gameover", "frame=" .. Spring.GetGameFrame(), "winners=" .. table.concat(w or {}, ","), "lost=" .. lost, "killed=" .. killed, "nests=" .. nestsKilled)
	Spring.SendCommands("quitforce")
end

-- behind the base, seen from the nearest alien
local function hide(x, z)
	local ax, az, ad = MAPX / 2, MAPZ / 2, huge
	for _, e in pairs(seen) do
		local d = d2(e.x, e.z, x, z)
		if d < ad then ax, az, ad = e.x, e.z, d end
	end
	local len = max(1, sqrt(d2(ax, az, bx, bz)))
	local hx = max(60, min(MAPX - 60, bx - (ax - bx) / len * 200 + random(-60, 60)))
	local hz = max(60, min(MAPZ - 60, bz - (az - bz) / len * 200 + random(-60, 60)))
	return { hx, Spring.GetGroundHeight(hx, hz), hz }
end

-- The game's own rule: waves grow with the number of living nests, and the aliens evolve faster while we kill too few nests.
-- So packs of fast robots look for nests all over the map and destroy them; they only come home when many aliens are there.
local function wantArmy(minute)
	return min(P.army_max, P.army + P.army_grow * minute)
end

local function hunt(f)
	local minute, need = f / 1800, floor(P.pack + P.pack_grow * f / 1800)
	for n, p in pairs(nests) do -- a nest that is gone although we look at the place
		if not Spring.ValidUnitID(n) and Spring.IsPosInLos(p.x, Spring.GetGroundHeight(p.x, p.z), p.z, ally) then nests[n] = nil end
	end
	for _, l in ipairs(looks) do if Spring.IsPosInLos(l.x, Spring.GetGroundHeight(l.x, l.z), l.z, ally) then l.f = f end end
	local members, waiting = {}, {}
	for _, k in ipairs({ "raid", "tough" }) do
		for _, u in ipairs(Spring.GetTeamUnitsByDefs(me, D[k]) or {}) do
			if not Spring.GetUnitIsBeingBuilt(u) then
				local x, _, z = Spring.GetUnitPosition(u)
				local v, g = { u = u, x = x, z = z }, packOf[u]
				if g and packs[g] then members[g] = members[g] or {} table.insert(members[g], v) else waiting[#waiting + 1] = v end
			end
		end
	end
	for g in pairs(packs) do -- a pack that is too small goes home and joins the next one
		if not members[g] or #members[g] < 3 then
			for _, v in ipairs(members[g] or {}) do packOf[v.u] = nil waiting[#waiting + 1] = v end
			packs[g], members[g] = nil, nil
		end
	end
	local attackers = 0
	for u, e in pairs(seen) do if not nests[u] and d2(e.x, e.z, bx, bz) < 700 ^ 2 then attackers = attackers + 1 end end
	if #waiting >= need then
		local g = f
		packs[g], members[g] = { since = f }, waiting
		for _, v in ipairs(waiting) do packOf[v.u] = g end
		waiting = {}
	end
	local tx, tz = front()
	local len = max(1, sqrt(d2(tx, tz, bx, bz)))
	local hx, hz = bx + (tx - bx) / len * 180, bz + (tz - bz) / len * 180
	for _, v in ipairs(waiting) do
		if d2(v.x, v.z, hx, hz) > 250 ^ 2 or Spring.GetUnitCommandCount(v.u) == 0 then
			local x, z = hx + random(-60, 60), hz + random(-60, 60)
			Spring.GiveOrderToUnit(v.u, CMD.FIGHT, { x, Spring.GetGroundHeight(x, z), z }, 0)
		end
	end
	local taken = {}
	for g, list in pairs(members) do
		local sx, sz = 0, 0
		for _, v in ipairs(list) do sx, sz = sx + v.x, sz + v.z end
		sx, sz = sx / #list, sz / #list
		local gx, gz, target
		local function nest()
			local best = huge
			for n, p in pairs(nests) do
				local home, d = sqrt(d2(p.x, p.z, bx, bz)), sqrt(d2(p.x, p.z, sx, sz))
				if not taken[n] and f > p.skip and home < P.hunt + 400 and d + 0.3 * home < best then best, gx, gz, target = d + 0.3 * home, p.x, p.z, n end
			end
			return target
		end
		local function search()
			local best = huge
			for i, l in ipairs(looks) do
				local v = (l.f - f) * 0.6 + sqrt(d2(l.x, l.z, sx, sz)) -- long not looked at, and close
				if not taken[-i] and v < best then best, gx, gz, target = v, l.x, l.z, -i end
			end
			return target
		end
		local function home() gx, gz = hx, hz return true end
		local DO = { nest = nest, search = search, home = home }
		local pack, way = packs[g], nil
		if P.choose == 1 then -- a random plan is kept for a while: a new one every 1.5 s would only shake the pack
			if pack.way and f < pack.till and DO[pack.way]() then way = pack.way else
				for _, w in ipairs(shuffled({ "nest", "search", "home" })) do
					if DO[w]() then way, pack.way, pack.till = w, w, f + P.hold * 30 chose(w) break end
				end
			end
		else
			if attackers >= P.home_help and d2(sx, sz, bx, bz) < 1500 ^ 2 then way = "home" home() else way = nest() and "nest" or search() and "search" end
			if way and way ~= pack.way then pack.way = way chose(way) end
		end
		if way ~= "home" then
			if target then taken[target] = true end
			local p = target and nests[target]
			if p then -- a nest that cannot be reached or seen: leave it for some minutes, look elsewhere
				p.tried = p.tried + (d2(sx, sz, p.x, p.z) < 600 ^ 2 and 45 or 15)
				if p.tried > P.patience * 30 then
					p.tried, p.skip = 0, f + 7200
					log(string.format("t=%.0f gives up nest at %.0f,%.0f pack at %.0f,%.0f valid=%s", f / 30, p.x, p.z, sx, sz, tostring(Spring.ValidUnitID(target))))
				end
			end
		end
		if gx then
			for _, v in ipairs(list) do
				local x, z = gx, gz
				if d2(v.x, v.z, sx, sz) > 450 ^ 2 and d2(sx, sz, gx, gz) > 500 ^ 2 then x, z = sx, sz end -- wait for each other
				if target and target > 0 and Spring.ValidUnitID(target) and d2(v.x, v.z, gx, gz) < 420 ^ 2 then
					Spring.GiveOrderToUnit(v.u, CMD.ATTACK, { target }, 0)
				elseif d2(v.x, v.z, x, z) > 120 ^ 2 or Spring.GetUnitCommandCount(v.u) == 0 then
					x, z = x + random(-50, 50), z + random(-50, 50)
					Spring.GiveOrderToUnit(v.u, CMD.FIGHT, { x, Spring.GetGroundHeight(x, z), z }, 0)
				end
			end
		end
	end
end

function widget:GameFrame(f)
	if f < 5 then return end
	if not bx and not setup() then return end
	if f % 15 == 0 then
		for _, u in ipairs(Spring.GetAllUnits()) do
			if Spring.GetUnitAllyTeam(u) ~= ally and Spring.GetUnitTeam(u) ~= Spring.GetGaiaTeamID() then
				local x, _, z = Spring.GetUnitPosition(u)
				seen[u] = { x = x, z = z, f = f }
				if Spring.GetUnitDefID(u) == D.nest and not nests[u] then nests[u] = { x = x, z = z, tried = 0, skip = 0 } end
			end
		end
		for u, e in pairs(seen) do if f - e.f > 600 then seen[u] = nil end end
		local rich = P.rich > 0 and f > 5400 and (Spring.GetTeamResources(me, "metal") or 0) > P.rich
		for _, u in ipairs(Spring.GetTeamUnits(me)) do
			local ud = UnitDefs[Spring.GetUnitDefID(u)]
			local done = not Spring.GetUnitIsBeingBuilt(u)
			if done and ud.isMobileBuilder then
				local c = claimed[u]
				if Spring.GetUnitCommandCount(u) == 0 and not (c and f - c.f < 45) then claimed[u] = nil c = nil end
				local x, _, z = Spring.GetUnitPosition(u)
				if P.flee > 0 and not (c and c.flee) and danger(x, z, P.flee) > 0 and gunsNear(x, z, 320) < (rich and 1 or P.brave) then
					Spring.GiveOrderToUnit(u, CMD.MOVE, hide(x, z), 0)
					claimed[u] = { flee = true, x = -999, z = -999, f = f }
					c = claimed[u]
				end
				-- back to work: the danger is gone, or the metal store is filling up while this one still recycles
				if P.wake > 0 and c and ((c.flee and f - c.f > 60 and (rich or danger(x, z, P.flee) == 0)) or (c.feature and (Spring.GetTeamResources(me, "metal") or 0) > 250)) then
					Spring.GiveOrderToUnit(u, CMD.STOP, {}, 0) claimed[u] = nil c = nil
				end
				if c and f - c.f > 1500 then Spring.GiveOrderToUnit(u, CMD.STOP, {}, 0) claimed[u] = nil c = nil end
				if not c then work(u, ud.customParams.commtype ~= nil or ud.customParams.level ~= nil) end
			elseif done and ud.id == D.fac and #(Spring.GetFactoryCommands(u, 2) or {}) == 0 then
				local minute, army = f / 1800, count(D.raid) + count(D.tough)
				local builders = minute < 4 and P.cons_early or P.cons
				local make
				if P.choose == 1 then
					make = ({ "con", "raid", "tough" })[roll(3)]
				elseif count(D.con) < P.army_first or (army >= P.army * 0.7 and count(D.con) < builders) then
					make = "con"
				elseif army < wantArmy(minute) or (rich and army < P.army_max * 1.4) then
					make = minute > P.tough_from and count(D.tough) < army * P.tough_share and "tough" or "raid"
				end
				if make then Spring.GiveOrderToUnit(u, -D[make], {}, 0) chose(make) end
			elseif done and ud.id == D.nano and Spring.GetUnitCommandCount(u) == 0 then
				local x, y, z = Spring.GetUnitPosition(u)
				Spring.GiveOrderToUnit(u, CMD.PATROL, { x + 25, y, z - 25 }, 0)
			end
		end
	end
	if f % 45 == 0 and P.army > 0 then hunt(f) end
	if f % 1800 == 0 then
		local m, ms, _, mi = Spring.GetTeamResources(me, "metal")
		local e, _, _, ei = Spring.GetTeamResources(me, "energy")
		local t = {}
		for _, k in ipairs({ "mex", "solar", "fusion", "fac", "con", "nano", "laser", "missile", "riot", "heavy", "flak", "gauss", "raid", "tough" }) do t[#t + 1] = k .. "=" .. count(D[k]) end
		if P.debug > 0 then
			for _, u in ipairs(Spring.GetTeamUnits(me)) do
				local ud, c = UnitDefs[Spring.GetUnitDefID(u)], claimed[u]
				if ud.isMobileBuilder then
					local x, _, z = Spring.GetUnitPosition(u)
					log(string.format("builder %s at %+.0f,%+.0f doing %s for %.0fs commands=%d danger=%d guns=%d", ud.name, x - bx, z - bz,
						c and (c.flee and "flee" or c.feature and "recycle" or c.def and UnitDefs[c.def].name) or "nothing", c and (f - c.f) / 30 or 0,
						Spring.GetUnitCommandCount(u), danger(x, z, P.flee), gunsNear(x, z, 320)))
				end
			end
		end
		local known = 0
		for _ in pairs(nests) do known = known + 1 end
		log(string.format("minute=%d metal=%.0f+%.1f energy=%.0f+%.1f lost=%d killed=%d nests=%d known=%d", f / 1800, m, mi, e, ei, lost, killed, nestsKilled, known), table.concat(t, " "))
	end
	if f >= P.minutes * 1800 then tell() log("timeup") Spring.SendCommands("quitforce") P.minutes = huge end
end
