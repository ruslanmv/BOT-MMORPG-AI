-- A small pretend Zero-K world (dev only), just rich enough to drive every rule of the bot. Not the real game: it only serves to check
-- that two versions of the bot give exactly the same orders (compare.py). SEED and MINUTES come from outside.
local seed = SEED
local function R(n) seed = (seed * 171 + 11) % 30269 return n and 1 + math.floor(seed / 30269 * n) or seed / 30269 end
local S, X, Z = 8, 6000, 6000
local names = { "staticmex", "energysolar", "energyfusion", "turretlaser", "turretmissile", "turretriot", "turretheavylaser", "turretaaflak", "turretgauss",
	"staticcon", "staticstorage", "factorycloak", "cloakcon", "cloakraid", "cloakassault", "roost", "alien", "commander" }
UnitDefs, UnitDefNames, ORDERS, FRAME = {}, {}, {}, 0
local def = {}
for i, n in ipairs(names) do
	local mobile = i == 13 or i == 14 or i == 15 or i == 17 or i == 18
	UnitDefs[i] = { id = i, name = n, isImmobile = not mobile, isMobileBuilder = i == 13 or i == 18, xsize = 4, zsize = 4, customParams = i == 18 and { level = 1 } or {} }
	UnitDefNames[n] = UnitDefs[i] def[n] = i
end
Game = { mapSizeX = X, mapSizeZ = Z }
CMD = { RECLAIM = 90, MOVE = 10, STOP = 0, PATROL = 15, FIGHT = 16, ATTACK = 20 }
widget, widgetHandler = {}, {}
local units, features, nid, nfe, metal, energy = {}, {}, 0, 1000000, 300, 300
local params = { mex_count = 14 }
for i = 1, 14 do params["mex_x" .. i], params["mex_z" .. i] = 700 + R(3000), 700 + R(3000) end
params.mex_x1, params.mex_z1, params.mex_x2, params.mex_z2 = 1300, 1500, 1750, 1350
local function add(d, x, z, team) nid = nid + 1 units[nid] = { id = nid, d = d, x = x, z = z, team = team, hp = 100, built = true, n = 0 } return units[nid] end
add(def.commander, 1500, 1500, 0)
for _ = 1, 5 do add(def.roost, 2500 + R(2200), 2500 + R(2200), 1) end
local function ids() local t = {} for i in pairs(units) do t[#t + 1] = i end table.sort(t) return t end
local function dist(a, b) return math.sqrt((a.x - b.x) ^ 2 + (a.z - b.z) ^ 2) end
local function lit(x, z) for _, i in ipairs(ids()) do local u = units[i] if u.team == 0 and (u.x - x) ^ 2 + (u.z - z) ^ 2 < 700 ^ 2 then return true end end return false end
local function pick(f) local t = {} for _, i in ipairs(ids()) do if f(units[i]) then t[#t + 1] = i end end return t end
Spring = {
	Echo = function(s) if s:find("choices") then CHOICES = s end end, SendCommands = function() end, GetSpectatingState = function() return false end,
	GetMyTeamID = function() return 0 end, GetMyAllyTeamID = function() return 0 end, GetGaiaTeamID = function() return 2 end,
	GetGameFrame = function() return FRAME end, GetGameRulesParam = function(k) return params[k] end, GetGroundHeight = function() return 10 end,
	GetTeamUnits = function(t) return pick(function(u) return u.team == t end) end,
	GetTeamUnitsByDefs = function(t, d) return pick(function(u) return u.team == t and u.d == d end) end,
	GetTeamUnitDefCount = function(t, d) return #pick(function(u) return u.team == t and u.d == d end) end,
	GetAllUnits = function() return pick(function(u) return u.team == 0 or lit(u.x, u.z) end) end,
	GetUnitPosition = function(i) local u = units[i] if u then return u.x, 10, u.z end end,
	GetUnitDefID = function(i) return units[i] and units[i].d end, GetUnitTeam = function(i) return units[i].team end, GetUnitAllyTeam = function(i) return units[i].team end,
	ValidUnitID = function(i) return units[i] ~= nil and (units[i].team == 0 or lit(units[i].x, units[i].z)) end, IsPosInLos = function(x, _, z) return lit(x, z) end,
	GetUnitIsBeingBuilt = function(i) return not units[i].built end, GetUnitCommandCount = function(i) return units[i].job and 1 or 0 end,
	GetFactoryCommands = function(i) return units[i].job and { 1 } or {} end,
	GetUnitsInCylinder = function(x, z, r, t) return pick(function(u) return (not t or u.team == t) and (u.x - x) ^ 2 + (u.z - z) ^ 2 < r * r end) end,
	GetUnitsInRectangle = function(a, b, c, d) return pick(function(u) return u.x >= a and u.x <= c and u.z >= b and u.z <= d end) end,
	TestBuildOrder = function(_, x, _, z) return (x * 7 + z * 13) % 11 < 9 and 2 or 0 end,
	GetTeamResources = function(_, k) if k == "metal" then return metal, 1000, 0, 2 * Spring.GetTeamUnitDefCount(0, 1) + 1 end return energy, 1000, 0, 5 end,
	GetFeaturesInCylinder = function(x, z, r) local t = {} for i, w in pairs(features) do if (w.x - x) ^ 2 + (w.z - z) ^ 2 < r * r then t[#t + 1] = i end end table.sort(t) return t end,
	GetFeatureResources = function(i) return features[i].m end, GetFeaturePosition = function(i) return features[i].x, 10, features[i].z end,
	GiveOrderToUnit = function(i, c, p)
		local t = {}
		for k, v in ipairs(p) do t[k] = string.format("%.3f", v) end
		ORDERS[#ORDERS + 1] = FRAME .. " " .. i .. " " .. c .. " " .. table.concat(t, ",")
		local u = units[i]
		u.job = c ~= CMD.STOP and { c = c, p = p, f = FRAME } or nil
	end,
}
local function die(u) local d = u.d units[u.id] = nil if widget.UnitDestroyed then widget:UnitDestroyed(u.id, d, u.team, nil, nil) end nfe = nfe + 1 features[nfe] = { x = u.x, z = u.z, m = 5 + R(30) } end
local function step()
	metal, energy = math.min(1000, metal + 0.6 * (1 + 2 * Spring.GetTeamUnitDefCount(0, 1))), math.min(1000, energy + 4)
	for _, i in ipairs(ids()) do
		local u = units[i]
		local j = u and u.job
		if j then
			local age, tx, tz = FRAME - j.f, j.p[1], j.p[3]
			if j.c < 0 and #j.p == 0 then
				if age > 200 and metal > 20 then metal = metal - 20 add(-j.c, u.x + 60 + R(40), u.z + 60, 0) u.job = nil end
			elseif j.c < 0 then
				if age > 150 and metal > 30 then metal = metal - 30 u.x, u.z = tx + 40, tz u.job = nil add(-j.c, tx, tz, 0) end
			elseif j.c == CMD.RECLAIM then
				if age > 120 then
					for w, o in pairs(features) do if o.x == tx and o.z == j.p[3] then metal = metal + o.m features[w] = nil break end end
					u.job = nil
				end
			else
				local t = j.c == CMD.ATTACK and units[j.p[1]] or { x = tx, z = tz }
				if not t.x or not t.z then u.job = nil else
					local d = dist(u, t)
					if d < 45 then u.x, u.z = t.x, t.z u.job = nil if t.id then t.hp = t.hp - 12 end else u.x, u.z = u.x + (t.x - u.x) / d * 40, u.z + (t.z - u.z) / d * 40 end
				end
			end
		end
	end
	if FRAME % 900 < 15 then for _ = 1, 2 + R(1 + math.floor(FRAME / 3600)) do local n = pick(function(u) return u.d == def.roost end) local h = units[n[1 + R(#n + 1) % math.max(1, #n)]] or { x = X - 400, z = Z - 400 } add(def.alien, h.x + R(80), h.z + R(80), 1) end end
	if FRAME % 5400 < 15 then add(def.roost, 1800 + R(3000), 1800 + R(3000), 1) end
	for _, i in ipairs(pick(function(u) return u.d == def.alien end)) do
		local u, best, bd = units[i], nil, 1e9
		for _, k in ipairs(pick(function(v) return v.team == 0 end)) do local d = dist(u, units[k]) if d < bd then best, bd = units[k], d end end
		if best then
			if bd < 60 then best.hp = best.hp - 10 u.hp = u.hp - 15 else u.x, u.z = u.x + (best.x - u.x) / bd * 30, u.z + (best.z - u.z) / bd * 30 end
			for _, k in ipairs(pick(function(v) return v.team == 0 and v.d >= 4 and v.d <= 9 and dist(u, v) < 400 end)) do u.hp = u.hp - 8 end
		end
	end
	for _, i in ipairs(ids()) do local u = units[i] if u.hp <= 0 and u.d ~= def.commander then die(u) end end
end
function RUN()
	math.randomseed(SEED)
	widget:Initialize()
	while FRAME < MINUTES * 1800 do FRAME = FRAME + 15 step() widget:GameFrame(FRAME) end
	return #ORDERS, table.concat(ORDERS, "\n")
end
