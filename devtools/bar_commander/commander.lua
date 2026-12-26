-- BOT-MMORPG-AI "Tank Commander": our own bot for Beyond All Reason (local offline skirmish only, dev only).
-- It plays as a normal player through the game's official "unit control" add-ons: it sees only what a player sees
-- (own sight and radar) and gives only orders a player can give. play.py fills in P (the numbers practice improves).
function widget:GetInfo()
	return { name = "BOTMMO Tank Commander", desc = "Plays one side of a local skirmish", author = "BOT-MMORPG-AI",
		date = "2026-12-25", license = "GPL-2.0", layer = 1, enabled = true }
end

local P = {} --@PARAMS@

local floor, sqrt, max, min, huge = math.floor, math.sqrt, math.max, math.min, math.huge
local give, unitPos, unitDefID = Spring.GiveOrderToUnit, Spring.GetUnitPosition, Spring.GetUnitDefID
local ground = Spring.GetGroundHeight
local me, ally, side
local D = {} -- short name -> unit def id of our side
local bx, bz, ex, ez -- our start, where the enemy should be
local spots, claimed = {}, {}
local enemies = {} -- unit id -> {x, z, def, value, building, seen}
local army, mode, wave, modeSince, respect = {}, "gather", 0, 0, 0 -- respect: enemy strength that made us retreat
local MAPX, MAPZ = Game.mapSizeX, Game.mapSizeZ
local isArmed, value = {}, {}
local enemyCom -- where the enemy commander was seen last: {id, x, z, seen}
local strike = nil -- running air strike: {start, id}
local strikes, fullSince = 0, nil -- fullSince: since when enough bombers wait
local raiders, hurt, duty = {}, {}, {} -- fast scouts; damaged tanks on their way home; tanks sent after a raider
local tried = {} -- places searched while looking for the last enemies

local function log(...) Spring.Echo("BOTMMO " .. table.concat({ ... }, " ")) end
local function d2(ax, az, x, z) return (ax - x) ^ 2 + (az - z) ^ 2 end
local function clampX(x) return max(64, min(MAPX - 64, x)) end
local function clampZ(z) return max(64, min(MAPZ - 64, z)) end

function widget:Initialize()
	local mo = Spring.GetModOptions() or {}
	if tostring(mo.botmmo_commander or "") ~= "1" or Spring.GetSpectatingState() then
		widgetHandler:RemoveWidget(self)
		return
	end
	me, ally = Spring.GetMyTeamID(), Spring.GetMyAllyTeamID()
	for id, ud in pairs(UnitDefs) do
		value[id] = ud.metalCost + ud.energyCost / 60
		isArmed[id] = #ud.weapons > 0 and not ud.customParams.iscommander
	end
	log("commander ready")
end

local function setup()
	local u = Spring.GetTeamUnits(me)[1]
	if not u then return false end
	side = UnitDefs[unitDefID(u)].name:sub(1, 3)
	local names = side == "cor"
		and { com = "corcom", mex = "cormex", solar = "corsolar", wind = "corwin", adv = "coradvsol", vp = "corvp", cv = "corcv",
			light = "corgator", main = "corraid", siege = "corlevlr", scout = "corfav", llt = "corllt", radar = "corrad", nano = "cornanotc",
			mstor = "cormstor", estor = "corestor", ap = "corap", eye = "corfink", bomber = "corshad", gunship = "corbw" }
		or { com = "armcom", mex = "armmex", solar = "armsolar", wind = "armwin", adv = "armadvsol", vp = "armvp", cv = "armcv",
			light = "armflash", main = "armstump", siege = "armjanus", scout = "armfav", llt = "armllt", radar = "armrad", nano = "armnanotc",
			mstor = "armmstor", estor = "armestor", ap = "armap", eye = "armpeep", bomber = "armthund", gunship = "armkam" }
	for k, n in pairs(names) do D[k] = UnitDefNames[n] and UnitDefNames[n].id end
	bx, _, bz = unitPos(u)
	ex, ez = MAPX - bx, MAPZ - bz -- maps are mirrored: the enemy starts opposite us
	local f = WG.resource_spot_finder
	for _, s in ipairs(f and f.metalSpotsList or {}) do spots[#spots + 1] = { x = s.x, z = s.z, y = s.y } end
	log("start", side, floor(bx), floor(bz), "spots", #spots)
	return true
end

local function count(def, finished)
	local n = 0
	for _, u in ipairs(Spring.GetTeamUnitsByDefs(me, def) or {}) do
		if not finished or not Spring.GetUnitIsBeingBuilt(u) then n = n + 1 end
	end
	return n
end

local function remember(u)
	local def = unitDefID(u)
	local x, _, z = unitPos(u)
	if not x then return end
	local old = enemies[u]
	def = def or (old and old.def)
	local ud = def and UnitDefs[def]
	enemies[u] = { x = x, z = z, def = def, value = def and value[def] or 120, building = ud and ud.isImmobile or false, mine = ud and ud.extractsMetal > 0,
		armed = def == nil or isArmed[def] or (ud.customParams.iscommander and true), com = ud and ud.customParams.iscommander,
		seen = Spring.GetGameFrame() }
	if enemies[u].com then enemyCom = { id = u, x = x, z = z, seen = enemies[u].seen } end
end

local function look(f)
	for _, u in ipairs(Spring.GetAllUnits()) do
		if Spring.GetUnitAllyTeam(u) ~= ally and Spring.GetUnitTeam(u) ~= Spring.GetGaiaTeamID() then remember(u) end
	end
	for u, e in pairs(enemies) do
		if e.seen < f then
			local gone = Spring.IsPosInLos(e.x, ground(e.x, e.z), e.z, ally) -- we look at the place and it is not there
			if gone or (not e.building and f - e.seen > 900) then enemies[u] = nil end
		end
	end
end
function widget:UnitCreated(u, def, team)
	if P.debug > 0 and team == me and Spring.GetGameFrame() < 9000 then log(string.format("t=%.0f start %s", Spring.GetGameFrame() / 30, UnitDefs[def].name)) end
end
function widget:UnitFinished(u, def, team)
	if P.debug > 0 and team == me and Spring.GetGameFrame() < 9000 then log(string.format("t=%.0f done %s", Spring.GetGameFrame() / 30, UnitDefs[def].name)) end
end
local tally = {} -- metal lost and destroyed, by unit type
function widget:UnitDestroyed(u, def, team, _, attackerDef)
	enemies[u], army[u], claimed[u] = nil, nil, nil
	if P.debug > 0 and def and team == me and Spring.GetGameFrame() < 9000 then
		log(string.format("t=%.0f LOST %s to %s", Spring.GetGameFrame() / 30, UnitDefs[def].name, attackerDef and UnitDefs[attackerDef].name or "?"))
	end
	if P.debug > 0 and team == me and UnitDefs[def].canFly then
		local x, _, z = Spring.GetUnitPosition(u)
		log(string.format("t=%.0f plane down %s at %.0f,%.0f by %s", Spring.GetGameFrame() / 30, UnitDefs[def].name, x or 0, z or 0,
			attackerDef and UnitDefs[attackerDef].name or "?"))
	end
	if P.debug > 0 and def then
		local who = team == me and "lost" or "killed"
		local k = who .. " " .. UnitDefs[def].name
		tally[k] = (tally[k] or 0) + 1
		if attackerDef and team == me then
			local b = "lost to " .. UnitDefs[attackerDef].name
			tally[b] = (tally[b] or 0) + 1
		end
	end
end

local function threat(x, z, r)
	local s = 0
	for _, e in pairs(enemies) do
		if e.armed and d2(e.x, e.z, x, z) < r * r then s = s + (e.com and 500 or e.value) end
	end
	return s
end

-- A free place for a building near (x, z), keeping lanes open for tanks.
local function place(def, x, z, from, gap)
	local ud = UnitDefs[def]
	local hx, hz = ud.xsize * 4 + gap, ud.zsize * 4 + gap
	for r = from, 1500, 72 do
		local n = max(6, floor(r / 40))
		local a0 = math.random() * 6.28
		for i = 1, n do
			local a = a0 + i * 6.2832 / n
			local px, pz = floor((x + r * math.cos(a)) / 16) * 16, floor((z + r * math.sin(a)) / 16) * 16
			if px > 100 and pz > 100 and px < MAPX - 100 and pz < MAPZ - 100 then
				local py = ground(px, pz)
				if Spring.TestBuildOrder(def, px, py, pz, 0) == 2 and #Spring.GetUnitsInRectangle(px - hx, pz - hz, px + hx, pz + hz) == 0 then
					local ok = true
					for _, s in ipairs(spots) do if d2(px, pz, s.x, s.z) < 110 ^ 2 then ok = false break end end
					if ok then return px, py, pz end
				end
			end
		end
	end
end

local function build(u, def, x, z, from, gap)
	local px, py, pz = place(def, x, z, from, gap)
	if not px then return false end
	local face = math.abs(ex - px) > math.abs(ez - pz) and (ex > px and 1 or 3) or (ez > pz and 0 or 2)
	give(u, -def, { px, py, pz, face }, 0)
	claimed[u] = { def = def }
	return true
end

local function freeSpot(u, reach)
	local x, _, z = unitPos(u)
	local best, bd = nil, huge
	for i, s in ipairs(spots) do
		local home = d2(bx, bz, s.x, s.z)
		if home < reach * reach then
			local taken = false
			for w, c in pairs(claimed) do if w ~= u and c.spot == i then taken = true end end
			for _, v in ipairs(Spring.GetUnitsInCylinder(s.x, s.z, 60)) do
				local vd = unitDefID(v)
				if vd and UnitDefs[vd].isImmobile then taken = true end
			end
			for _, e in pairs(enemies) do if e.building and d2(e.x, e.z, s.x, s.z) < 60 ^ 2 then taken = true end end
			if not taken and threat(s.x, s.z, 650) < 60 then
				local d = sqrt(d2(x, z, s.x, s.z)) + 0.35 * sqrt(home)
				if d < bd then best, bd = i, d end
			end
		end
	end
	return best
end

local wreck
local function builderJob(u, isCom, f)
	local m, mStore, _, mIn = Spring.GetTeamResources(me, "metal")
	local e, eStore, _, eIn, eOut = Spring.GetTeamResources(me, "energy")
	local vps, mexes = count(D.vp), count(D.mex)
	local ux, _, uz = unitPos(u)
	local function mex(reach)
		local i = freeSpot(u, reach)
		if P.debug > 0 then log("mex?", u, tostring(i), "of", #spots, "e", floor(e), "m", floor(m)) end
		if not i then return false end
		give(u, -D.mex, { spots[i].x, spots[i].y or ground(spots[i].x, spots[i].z), spots[i].z, 0 }, 0)
		claimed[u] = { def = D.mex, spot = i }
		return true
	end
	local planned = 0
	for w, c in pairs(claimed) do if w ~= u and (c.def == D.wind or c.def == D.solar or c.def == D.adv) then planned = planned + 1 end end
	local wind = (Game.windMin + Game.windMax) / 2 > 8 and D.wind or D.solar
	local function energy()
		local def = wind
		if not isCom and D.adv and mIn > 14 then def = D.adv end
		return build(u, def, bx, bz, 230, 18)
	end
	if vps == 0 then
		if mexes < P.start_mines and m > 100 and mex(900) then return end
		if eIn < P.start_energy and planned < 1 and energy() then return end
		if true then
			local dx, dz = ex - bx, ez - bz
			local l = sqrt(dx * dx + dz * dz)
			if build(u, D.vp, bx + dx / l * 260, bz + dz / l * 260, 0, 60) then return end
		end
	end
	local need = P.energy * mIn + 30 -- energy we want for the metal we earn
	local air = P.air >= 1 and f > P.air_minute * 1800
	if air then need = need + P.air_energy end
	-- metal piles up and energy is what stops us: two more energy jobs at a time
	if m > P.bank and e < 0.5 * eStore then need = need + P.energy_push end
	local short = e < P.energy_low * eStore
	local function gun()
		if count(D.llt) >= P.base_guns then return false end
		local dx, dz = ex - bx, ez - bz
		local l = sqrt(dx * dx + dz * dz)
		local turn = (count(D.llt) % 2 == 0 and 1 or -1) * 0.45
		local ax, az = dx / l * math.cos(turn) - dz / l * math.sin(turn), dx / l * math.sin(turn) + dz / l * math.cos(turn)
		return build(u, D.llt, bx + ax * 430, bz + az * 430, 0, 16)
	end
	if air and count(D.ap) == 0 then
		local other = false
		for w, c in pairs(claimed) do if w ~= u and c.def == D.ap then other = true end end
		if not other then
			local dx, dz = ex - bx, ez - bz
			local l = sqrt(dx * dx + dz * dz)
			if build(u, D.ap, bx - dx / l * 200, bz - dz / l * 200, 0, 40) then return end
		end
	end
	if isCom then
		-- the commander stays near home: energy for the first builders, then guns, then the mines close by
		if eIn < P.com_energy and planned < 1 and energy() then return end
		if count(D.llt) < 1 and gun() then return end
		if f < P.com_help * 1800 and not short then
			local v = Spring.GetTeamUnitsByDefs(me, D.vp)[1]
			if v then give(u, CMD.GUARD, { v }, 0) claimed[u] = { guard = true, at = f } return end
		end
		if gun() then return end
	elseif mexes < P.early_mines and e > 150 and mex(99999) then return end
	-- energy only when the stock really runs low: a mine pays for itself in about 20 seconds, a solar panel does not
	if short and planned < (m > 250 and 3 or 1) and energy() then return end
	if isCom and mexes < 5 and mex(P.com_reach) then return end
	if eIn < need and m > 120 and planned < 2 and energy() then return end
	local broken = 0
	for _ in pairs(hurt) do broken = broken + 1 end
	if broken > 0 and d2(ux, uz, bx, bz) < 900 ^ 2 and u % 2 == 0 then
		local v = Spring.GetTeamUnitsByDefs(me, D.vp)[1]
		if v then
			local x, _, z = unitPos(v)
			give(u, CMD.REPAIR, { x, ground(x, z), z, 420 }, 0)
			claimed[u] = { guard = true, at = f }
			return
		end
	end
	if gun() then return end
	-- a gun tower next to the mine that lies most open
	if mexes >= 3 and count(D.llt) < mexes * P.turrets then
		local best, bs = nil, 0
		for _, v in ipairs(Spring.GetTeamUnitsByDefs(me, D.mex)) do
			local x, _, z = unitPos(v)
			if #(Spring.GetUnitsInCylinder(x, z, 420, me) or {}) < 6 then
				local guns = 0
				for _, g in ipairs(Spring.GetTeamUnitsByDefs(me, D.llt) or {}) do
					local gx, _, gz = unitPos(g)
					if d2(gx, gz, x, z) < 450 ^ 2 then guns = guns + 1 end
				end
				local q = guns == 0 and 3000 / (600 + sqrt(d2(x, z, ux, uz))) + 3000 / (600 + sqrt(d2(x, z, ex, ez))) or 0
				if q > bs then best, bs = { x = x, z = z }, q end
			end
		end
		if best and (not isCom or d2(best.x, best.z, bx, bz) < P.com_reach ^ 2) then
			local l2 = sqrt(d2(best.x, best.z, ex, ez))
			if build(u, D.llt, best.x + (ex - best.x) / l2 * 90, best.z + (ez - best.z) / l2 * 90, 0, 16) then return end
		end
	end
	if m < 0.7 * mStore then
		local w = wreck(ux, uz, isCom and 700 or P.scavenge)
		if w then
			give(u, CMD.RECLAIM, { w.x, ground(w.x, w.z), w.z, 220 }, 0)
			claimed[u] = { reclaim = true, at = f }
			return
		end
	end
	if mex(isCom and P.com_reach or 99999) then return end
	if air and count(D.ap, true) > 0 and d2(ux, uz, bx, bz) < 1400 ^ 2 and e > 0.3 * eStore then
		local helpers = 0
		for w, c in pairs(claimed) do if w ~= u and c.air then helpers = helpers + 1 end end
		if helpers < P.air_help and #(Spring.GetTeamUnitsByDefs(me, D.cv) or {}) >= P.air_crew + helpers then
			give(u, CMD.GUARD, { Spring.GetTeamUnitsByDefs(me, D.ap)[1] }, 0)
			claimed[u] = { guard = true, air = true, at = f }
			return
		end
	end
	if m > P.bank and vps * P.metal_per_factory < mIn then
		local dx, dz = ex - bx, ez - bz
		local l = sqrt(dx * dx + dz * dz)
		if build(u, D.vp, bx + dx / l * 260, bz + dz / l * 260, 0, 60) then return end
	end
	if not isCom and D.nano and m > P.bank * 0.7 and count(D.nano) < vps * P.nanos then
		local vp = Spring.GetTeamUnitsByDefs(me, D.vp)[1]
		if vp then
			local x, _, z = unitPos(vp)
			if build(u, D.nano, x, z, 130, 24) then return end
		end
	end
	if count(D.radar) == 0 and mexes >= 4 and build(u, D.radar, bx, bz, 150, 10) then return end
	local vp = Spring.GetTeamUnitsByDefs(me, D.vp)
	if vp[1] then give(u, CMD.GUARD, { vp[(u % #vp) + 1] }, 0) claimed[u] = { guard = true, at = f } end
end

-- The nearest safe wreck worth collecting.
wreck = function(x, z, r)
	local best, bs = nil, 0
	for _, w in ipairs(Spring.GetFeaturesInCylinder(x, z, r) or {}) do
		local m = Spring.GetFeatureResources(w) or 0
		if m > 25 then
			local wx, _, wz = Spring.GetFeaturePosition(w)
			local s = m / (150 + sqrt(d2(wx, wz, x, z)))
			if s > bs and threat(wx, wz, 600) < 60 then best, bs = { x = wx, z = wz }, s end
		end
	end
	return best
end

local emptySince
local function builders(f)
	-- emergency: with no energy left every job stalls, except solar panels, which need none
	local e, eStore = Spring.GetTeamResources(me, "energy")
	if e > 0.05 * eStore then emptySince = nil elseif not emptySince then emptySince = f end
	local rescue = 0
	for _, c in pairs(claimed) do if c.rescue then rescue = rescue + 1 end end
	local empty = emptySince and f - emptySince > 150
	for _, def in ipairs({ D.com, D.cv }) do
		for _, u in ipairs(Spring.GetTeamUnitsByDefs(me, def) or {}) do
			if not Spring.GetUnitIsBeingBuilt(u) then
				local x, _, z = unitPos(u)
				local danger = threat(x, z, def == D.com and 420 or 520)
				local c = claimed[u]
				if def == D.com and danger > 0 then
					-- the commander's own cannon destroys anything close
					local best, bd = nil, 240 ^ 2
					for v, e in pairs(enemies) do
						local q = d2(e.x, e.z, x, z)
						if q < bd and not e.com then best, bd = v, q end
					end
					local en = Spring.GetTeamResources(me, "energy")
					if best and en > 500 then give(u, CMD.DGUN, { best }, 0) claimed[u] = nil end
				end
				if danger > (def == D.com and P.com_fear or 80) and d2(x, z, bx, bz) > 350 ^ 2 then
					give(u, CMD.MOVE, { bx, ground(bx, bz), bz }, 0)
					claimed[u] = { flee = true, at = f }
				elseif empty and rescue < 2 and not (c and c.rescue) and build(u, D.solar, bx, bz, 230, 18) then
					claimed[u].rescue = true
					rescue = rescue + 1
				elseif not c or Spring.GetUnitCommandCount(u) == 0 or (c and (c.guard or c.flee) and f - c.at > 300) then
					claimed[u] = nil
					builderJob(u, def == D.com, f)
				end
			end
		end
	end
end

local function factories(f_now)
	local saving = false
	if P.air >= 1 and f_now > P.air_minute * 1800 and Spring.GetTeamResources(me, "metal") < 200 then
		local v = 0
		for u in pairs(army) do v = v + (value[unitDefID(u) or 0] or 0) end
		saving = v > P.hold
	end
	local cvs, mexes = count(D.cv), count(D.mex)
	local total = 0
	for _ in pairs(army) do total = total + 1 end
	for _, u in ipairs(Spring.GetTeamUnitsByDefs(me, D.vp) or {}) do
		if not Spring.GetUnitIsBeingBuilt(u) and #(Spring.GetFactoryCommands(u, -1) or {}) < 2 then
			local want = P.workers + mexes * P.workers_per_mine
			local pick
			if count(D.cv) >= 1 and D.scout and count(D.scout) < P.raiders and f_now > P.raid_minute * 1800 then pick = D.scout
			elseif cvs < min(want, 14) and (cvs < P.first_workers or total > cvs * P.tanks_per_worker) then
				pick = D.cv
				cvs = cvs + 1
			else
				local s = P.light + P.main + P.siege
				local r = math.random() * s
				pick = r < P.light and D.light or (r < P.light + P.main and D.main or D.siege)
			end
			if not saving or pick == D.cv then give(u, -pick, {}, 0) end
		end
	end
end

local function striker() return P.gunships >= 0.5 and D.gunship or D.bomber end
local function airForce(f)
	if P.air < 1 then return end
	local bombers = {}
	for _, u in ipairs(Spring.GetTeamUnitsByDefs(me, striker()) or {}) do
		if not Spring.GetUnitIsBeingBuilt(u) then bombers[#bombers + 1] = u end
	end
	local eyes = Spring.GetTeamUnitsByDefs(me, D.eye) or {}
	local want = P.air * (1 + 0.4 * strikes)
	for _, u in ipairs(Spring.GetTeamUnitsByDefs(me, D.ap) or {}) do
		if not Spring.GetUnitIsBeingBuilt(u) and #(Spring.GetFactoryCommands(u, -1) or {}) < 1 then
			give(u, -((#eyes < 1 and #bombers >= want - 1) and D.eye or striker()), {}, 0)
		end
	end
	-- the scout plane waits behind the base, flies out with the bombers and searches for the commander
	for i, u in ipairs(eyes) do
		if not Spring.GetUnitIsBeingBuilt(u) then
			local px, pz
			if strike and strike.via then px, pz = strike.via[1], strike.via[2]
			elseif strike then
				local known = f - enemyCom.seen < 300
				local a, r = f / 60 + i * 2, known and 200 or 300 + ((f - strike.start) % 900)
				px, pz = clampX(enemyCom.x + r * math.cos(a)), clampZ(enemyCom.z + r * math.sin(a))
			else
				local dx, dz = bx - ex, bz - ez
				local l = sqrt(dx * dx + dz * dz)
				px, pz = clampX(bx + dx / l * P.air_park), clampZ(bz + dz / l * P.air_park)
			end
			give(u, CMD.MOVE, { px, ground(px, pz), pz }, 0)
		end
	end
	if #bombers < want then fullSince = nil elseif not fullSince then fullSince = f end
	local tired = fullSince and f - fullSince > P.air_patience * 30
	if not enemyCom then enemyCom = { id = -1, x = ex, z = ez, seen = f } end -- never seen: try its start position
	if not strike and #bombers >= want and (tired or #eyes > 0) then
		-- fly round the edge of the map, on the side with fewer known enemies, not through the armies in the middle
		local sides = { { bx, ez }, { ex, bz } }
		local best, few = 1, nil
		for i, c in ipairs(sides) do
			local cx, cz = c[1] < MAPX / 2 and 150 or MAPX - 150, c[2] < MAPZ / 2 and 150 or MAPZ - 150
			sides[i] = { cx, cz }
			local n = 0
			for _, k in pairs(enemies) do if d2(k.x, k.z, cx, cz) < 1800 ^ 2 then n = n + 1 end end
			if not few or n < few then best, few = i, n end
		end
		strike = { start = f, via = P.air_edge >= 0.5 and sides[best] or nil }
		strikes = strikes + 1
		log(string.format("air strike %d with %d bombers t=%d", strikes, #bombers, f / 30))
	end
	if strike then
		if #bombers < 2 or f - strike.start > 2700 then
			log(string.format("air strike over, bombers left %d, enemy commander health %s t=%d", #bombers,
				tostring(enemyCom.id > 0 and Spring.GetUnitHealth(enemyCom.id)), f / 30))
			strike = nil
			for _, u in ipairs(bombers) do give(u, CMD.MOVE, { bx, ground(bx, bz), bz }, 0) end
			return
		end
		local visible = enemyCom.id > 0 and Spring.GetUnitLosState(enemyCom.id, ally)
		local see = visible and visible.los
		if P.debug == 1 and f % 90 < 30 then
			local near, sx, sz = 0, 0, 0
			local cx, _, cz = Spring.GetUnitPosition(enemyCom.id > 0 and enemyCom.id or 0)
			for _, u in ipairs(bombers) do
				local ux, _, uz = Spring.GetUnitPosition(u)
				if ux then
					sx, sz = sx + ux, sz + uz
					if d2(ux, uz, cx or enemyCom.x, cz or enemyCom.z) < 700 ^ 2 then near = near + 1 end
				end
			end
			log(string.format("strike +%ds bombers=%d near=%d see=%s health=%s com=%d,%d group=%d,%d", (f - strike.start) / 30, #bombers, near,
				tostring(see), tostring(see and Spring.GetUnitHealth(enemyCom.id)), cx or enemyCom.x, cz or enemyCom.z,
				sx / #bombers, sz / #bombers))
		end
		-- bombs are kept until the commander is really in sight; before that the group only flies towards it
		local changed = see ~= strike.see
		strike.see = see
		if strike.via and ((strike.there or 0) >= 0.7 * #bombers or f - strike.start > 1200) then
			strike.via, strike.start, changed = nil, f, true
		end
		strike.there = 0
		for _, u in ipairs(bombers) do
			local ux, _, uz = Spring.GetUnitPosition(u)
			if strike.via then
				if changed or f - strike.start < 31 or Spring.GetUnitCommandCount(u) == 0 then
					local c = strike.via
					give(u, CMD.MOVE, { c[1], ground(c[1], c[2]), c[2] }, 0)
				end
				if ux and d2(ux, uz, strike.via[1], strike.via[2]) < 500 ^ 2 then strike.there = (strike.there or 0) + 1 end
			elseif see then
				if changed or Spring.GetUnitCommandCount(u) == 0 then give(u, CMD.ATTACK, { enemyCom.id }, 0) end
			elseif ux and (changed or Spring.GetUnitCommandCount(u) == 0) then
				local a = (u % 8) / 8 * 6.28 + f / 200
				local r = d2(ux, uz, enemyCom.x, enemyCom.z) < 600 ^ 2 and 450 or 0
				local px, pz = clampX(enemyCom.x + r * math.cos(a)), clampZ(enemyCom.z + r * math.sin(a))
				if f - strike.start > P.air_blind * 30 then give(u, CMD.ATTACK, { px, ground(px, pz), pz }, 0)
				else give(u, CMD.MOVE, { px, ground(px, pz), pz }, 0) end
			end
		end
	else
		-- waiting bombers stand behind the base, out of reach of the fighting
		local dx, dz = bx - ex, bz - ez
		local l = sqrt(dx * dx + dz * dz)
		local px, pz = clampX(bx + dx / l * P.air_park), clampZ(bz + dz / l * P.air_park)
		for i, u in ipairs(bombers) do
			local ux, _, uz = Spring.GetUnitPosition(u)
			if ux and d2(ux, uz, px, pz) > 500 ^ 2 and Spring.GetUnitCommandCount(u) == 0 then
				local qx, qz = clampX(px + (i % 4) * 60), clampZ(pz + math.floor(i / 4) * 60)
				give(u, CMD.MOVE, { qx, ground(qx, qz), qz }, 0)
			end
		end
	end
end

local function armyCentre()
	local n, x, z, v = 0, 0, 0, 0
	for u in pairs(army) do
		local ux, _, uz = unitPos(u)
		if ux then n, x, z, v = n + 1, x + ux, z + uz, v + value[unitDefID(u)] end
	end
	if n == 0 then return bx, bz, 0, 0 end
	return x / n, z / n, v, n
end

local function strengthNear(x, z, r)
	local v = 0
	for u in pairs(army) do
		local ux, _, uz = unitPos(u)
		if ux and d2(ux, uz, x, z) < r * r then
			local hp, mx = Spring.GetUnitHealth(u)
			v = v + value[unitDefID(u)] * (hp and hp / mx or 1)
		end
	end
	return v
end

local function chooseTarget(cx, cz)
	local best, bs = nil, -huge
	for _, e in pairs(enemies) do
		local s = (e.building and 1 or 0.5) * min(e.value, 700) + (e.com and P.hunt or 0) - sqrt(d2(e.x, e.z, cx, cz)) * P.near
		if s > bs then best, bs = e, s end
	end
	if best then return best.x, best.z end
	-- nothing known: look at the enemy start, then at every metal spot
	if not tried.start then
		if d2(cx, cz, ex, ez) < 500 ^ 2 then tried.start = true end
		return ex, ez
	end
	local bi, bd = nil, huge
	for i, s in ipairs(spots) do
		if not tried[i] then
			if Spring.IsPosInLos(s.x, ground(s.x, s.z), s.z, ally) then tried[i] = true
			else
				local q = d2(cx, cz, s.x, s.z)
				if q < bd then bi, bd = i, q end
			end
		end
	end
	if bi then return spots[bi].x, spots[bi].z end
	tried = {}
	return ex, ez
end

local function order(cmd, x, z, only)
	local k = 0
	for u in pairs(army) do
		if not only or only(u) then
			local a = (u % 12) / 12 * 6.28
			local r = 40 + (u % 5) * 45
			local px, pz = clampX(x + r * math.cos(a)), clampZ(z + r * math.sin(a))
			give(u, cmd, { px, ground(px, pz), pz }, 0)
			k = k + 1
		end
	end
	return k
end

-- Every enemy group near our buildings gets its own answer: the nearest tanks, about twice as strong as the group.
local function defend(cx, cz)
	duty = {}
	local groups = {}
	local assets = {}
	for _, m in ipairs(Spring.GetTeamUnits(me)) do
		local ud = UnitDefs[unitDefID(m)]
		if ud.isImmobile or ud.isBuilder then
			local x, _, z = unitPos(m)
			assets[#assets + 1] = { x, z }
		end
	end
	for _, e in pairs(enemies) do
		if not e.building and e.armed then
			local close = false
			for _, a in ipairs(assets) do
				if d2(e.x, e.z, a[1], a[2]) < P.guard ^ 2 then close = true break end
			end
			if close then
				local g
				for _, o in ipairs(groups) do if d2(o.x, o.z, e.x, e.z) < 450 ^ 2 then g = o break end end
				if not g then g = { x = e.x, z = e.z, v = 0 } groups[#groups + 1] = g end
				g.v = g.v + (e.com and 600 or e.value)
			end
		end
	end
	table.sort(groups, function(p, q) return p.v > q.v end)
	for _, g in ipairs(groups) do
		local near = {}
		for u in pairs(army) do
			if not duty[u] and not hurt[u] then
				local x, _, z = unitPos(u)
				local q = d2(x, z, g.x, g.z)
				if q < P.answer_range ^ 2 then near[#near + 1] = { u, q } end
			end
		end
		table.sort(near, function(p, q) return p[2] < q[2] end)
		local have, need = 0, max(150, g.v * P.answer)
		for _, n in ipairs(near) do
			if have >= need then break end
			have = have + value[unitDefID(n[1])]
			duty[n[1]] = true
			give(n[1], CMD.FIGHT, { g.x, ground(g.x, g.z), g.z }, 0)
		end
	end
	return #groups
end

local function repairs()
	local vp = Spring.GetTeamUnitsByDefs(me, D.vp)[1]
	local hx, hz = bx, bz
	if vp then hx, _, hz = unitPos(vp) end
	for u in pairs(army) do
		local hp, mx = Spring.GetUnitHealth(u)
		if hp then
			local x, _, z = unitPos(u)
			if hurt[u] and hp > 0.85 * mx then hurt[u] = nil
			elseif not hurt[u] and hp < P.repair * mx and d2(x, z, hx, hz) > 300 ^ 2 then hurt[u] = true end
			if hurt[u] and d2(x, z, hx, hz) > 260 ^ 2 then give(u, CMD.MOVE, { hx + (u % 9) * 40 - 160, ground(hx, hz), hz + (u % 7) * 40 - 120 }, 0) end
		end
	end
	for u in pairs(hurt) do if not army[u] then hurt[u] = nil end end
end

local function raid()
	for u in pairs(raiders) do
		local x, _, z = unitPos(u)
		if not x or Spring.GetUnitIsDead(u) then raiders[u] = nil
		else
			local best, bs = nil, -huge
			for _, e in pairs(enemies) do
				if (e.mine or (e.def and UnitDefs[e.def].isBuilder and not e.com)) and threat(e.x, e.z, 480) < 90 then
					local v = (e.mine and 500 or 300) - sqrt(d2(x, z, e.x, e.z)) * 0.3
					if v > bs then best, bs = e, v end
				end
			end
			if best then give(u, CMD.FIGHT, { best.x, ground(best.x, best.z), best.z }, 0)
			elseif Spring.GetUnitCommandCount(u) == 0 then
				-- look for mines: a random metal spot on the enemy's half
				for _ = 1, 12 do
					local s = spots[math.random(#spots)]
					if s and d2(s.x, s.z, ex, ez) < d2(s.x, s.z, bx, bz) and threat(s.x, s.z, 480) < 90 then
						give(u, CMD.FIGHT, { s.x, ground(s.x, s.z), s.z }, 0)
						break
					end
				end
			end
		end
	end
end

local function commandArmy(f)
	for u in pairs(army) do if not unitPos(u) or Spring.GetUnitIsDead(u) then army[u] = nil end end
	for _, u in ipairs(Spring.GetTeamUnits(me)) do
		local def = unitDefID(u)
		if not Spring.GetUnitIsBeingBuilt(u) then
			if def == D.light or def == D.main or def == D.siege then army[u] = true end
			if def == D.scout then raiders[u] = true end
		end
	end
	local cx, cz, total, n = armyCentre()
	repairs()
	raid()
	defend(cx, cz)
	local function free(u) return not duty[u] and not hurt[u] end
	local dx, dz = ex - bx, ez - bz
	local l = sqrt(dx * dx + dz * dz)
	local rx, rz = bx + dx / l * P.rally, bz + dz / l * P.rally
	local needed = min(max(P.wave * (1 + P.wave_growth * wave), respect * P.revenge), P.wave_max)
	if mode == "gather" then
		order(CMD.FIGHT, rx, rz, function(u)
			if not free(u) then return false end
			local x, _, z = unitPos(u)
			return d2(x, z, rx, rz) > 350 ^ 2
		end)
		if total >= needed and (f - modeSince > 900 or wave == 0) then
			mode, modeSince, wave = "attack", f, wave + 1
			log(string.format("attack wave=%d tanks=%d value=%d t=%d", wave, n, total, f / 30))
		end
		return
	end
	local tx, tz = chooseTarget(cx, cz)
	local near = strengthNear(cx, cz, 900)
	local foe = threat(cx, cz, 900)
	if foe > near * P.retreat or total < P.wave * 0.4 then
		mode, modeSince, respect = "gather", f, foe
		log(string.format("retreat tanks=%d mine=%d foe=%d t=%d", n, near, foe, f / 30))
		order(CMD.MOVE, rx, rz, free)
		return
	end
	-- the front waits for the rest, so the tanks arrive together
	local function forward(u)
		local x, _, z = unitPos(u)
		return d2(x, z, cx, cz) < 700 ^ 2 or d2(x, z, tx, tz) > d2(cx, cz, tx, tz)
	end
	order(CMD.FIGHT, tx, tz, function(u) return free(u) and forward(u) end)
	order(CMD.FIGHT, cx, cz, function(u) return free(u) and not forward(u) end)
end

local ready = false
function widget:GameFrame(f)
	if not ready then
		if f >= 5 then ready = setup() end
		return
	end
	if f % 15 == 3 then look(f) end
	if f % 15 == 6 then builders(f) end
	if f % 30 == 9 then factories(f) end
	if f % 60 == 12 then commandArmy(f) end
	if f % 30 == 21 then airForce(f) end
	if f % 1800 == 0 then
		local _, _, total, n = armyCentre()
		local _, _, _, mIn = Spring.GetTeamResources(me, "metal")
		local _, _, _, eIn = Spring.GetTeamResources(me, "energy")
		local bank = Spring.GetTeamResources(me, "metal")
		if P.debug > 0 then
			local seen = {}
			for _, e in pairs(enemies) do local n = e.def and UnitDefs[e.def].name or "radar" seen[n] = (seen[n] or 0) + 1 end
			local t = {}
			for n, k in pairs(seen) do t[#t + 1] = n .. " x" .. k end
			log("enemies known: " .. table.concat(t, ", "))
			local k = {}
			for n, c in pairs(tally) do k[#k + 1] = n .. " x" .. c end
			table.sort(k)
			log("tally: " .. table.concat(k, ", "))
			local e, es, pull, inc, out = Spring.GetTeamResources(me, "energy")
			local m, ms, mp, mi, mo = Spring.GetTeamResources(me, "metal")
			log(string.format("energy have=%d of %d pull=%d in=%d out=%d | metal have=%d pull=%.1f in=%.1f out=%.1f | mines done %d of %d wind %.1f",
				e, es, pull, inc, out, m, mp, mi, mo, count(D.mex, true), count(D.mex), select(4, Spring.GetWind())))
			local t = {}
			for _, u in ipairs(Spring.GetTeamUnits(me)) do
				local mm, mu, em, eu = Spring.GetUnitResources(u)
				local n = UnitDefs[unitDefID(u)].name
				t[n] = t[n] or { 0, 0, 0, 0 }
				t[n][1] = t[n][1] + 1 t[n][2] = t[n][2] + (em or 0) t[n][3] = t[n][3] + (eu or 0) t[n][4] = t[n][4] + (mu or 0)
			end
			for n, v in pairs(t) do log(string.format("  %s x%d makes %.0f uses %.0f metal %.1f", n, v[1], v[2], v[3], v[4])) end
		end
		local dealt, taken = Spring.GetTeamDamageStats(me)
		log(string.format("score dealt=%d taken=%d", dealt or 0, taken or 0))
		log(string.format("minute=%d mines=%d workers=%d factories=%d bombers=%d guns=%d tanks=%d value=%d metal=%.1f bank=%d energy=%.0f mode=%s",
			f / 1800, count(D.mex), count(D.cv), count(D.vp), count(D.bomber) + count(D.gunship), count(D.llt), n, total, mIn, bank, eIn, mode))
	end
end
