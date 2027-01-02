-- BOT-MMORPG-AI: a Hedgewars player that imagines its shots, then lets a small network choose. Filled in by arena.py.
-- It plays with the normal controls only: turn, aim up or down, hold fire.
HedgewarsScriptLoad("/Scripts/Locale.lua")
local OURS, MODE, EXPLORE, LEVEL, HOGS = @OURS@, "@MODE@", @EXPLORE@, @LEVEL@, @HOGS@
local NET = @NET@
math.randomseed(@LUCK@)
local GRAV, WIND = 0.0005, 0.0000025  -- per millisecond; measured in the game, the same for every shell
local AMMO = {bazooka = amBazooka, grenade = amGrenade, mortar = amMortar}
local hogs, plan, state, t0, turns, before, thought = {}, nil, "wait", 0, 0, nil, 0

local function say(s)  -- three copies with a check number: two threads write to this screen and mix lines
    local n = 0
    for i = 1, #s do n = (n * 31 + string.byte(s, i)) % 999983 end
    for _ = 1, 3 do WriteLnToConsole("BOTMMO#" .. n .. "#" .. s .. "#") end
end

function onGameInit()
    Seed = "@SEED@"; Map = "@MAP@"; Theme = "@THEME@"; MapGen = @MAPGEN@; TemplateFilter = 0
    TurnTime = 45000; GameFlags = gfRandomOrder; CaseFreq = 5; MinesNum = 4; Explosives = 2; SuddenDeathTurns = 15
    for side = 0, 1 do
        local clan = (side == OURS) and "Ours" or "Game"
        AddTeam(clan, -1 - side, "Simple", "Island", "Default")
        for i = 1, HOGS do
            local g = AddHog(clan .. i, (side == OURS) and 0 or LEVEL, 100, "NoHat")
            hogs[#hogs + 1] = {g = g, ours = side == OURS, hp = 100}
        end
    end
end

function onAmmoStoreInit()  -- the same bag for both sides: what a normal game starts with
    for _, a in ipairs({amBazooka, amGrenade, amMortar, amShotgun, amSkip, amFirePunch}) do SetAmmo(a, 9, 0, 0, 0) end
    for _, a in ipairs({amClusterBomb, amDEagle, amDynamite, amBaseballBat, amSniperRifle}) do SetAmmo(a, 2, 1, 0, 1) end
    for _, a in ipairs({amAirAttack, amMine, amWhip, amDrill}) do SetAmmo(a, 1, 1, 0, 1) end
end

local function look()
    local out = {}
    for _, h in ipairs(hogs) do
        local hp = h.g and GetHealth(h.g) or 0
        if h.g and hp and hp > 0 then
            local x, y = GetGearPosition(h.g)
            out[#out + 1] = {x = x, y = y, hp = hp, ours = h.ours, g = h.g}
        end
    end
    return out
end

local function total(ours)
    local hp, n = 0, 0
    for _, h in ipairs(look()) do if h.ours == ours then hp = hp + h.hp; n = n + 1 end end
    return hp, n
end

local function solid(x, y, r) return TestRectForObstacle(math.floor(x - r), math.floor(y - r), math.floor(x + r), math.floor(y + r), true) end
local function box(x1, y1, x2, y2) return TestRectForObstacle(math.floor(x1), math.floor(y1), math.floor(x2), math.floor(y2), true) end

-- One imagined shot: where does it go off? Real laws of the game: gravity, wind, walls, and for the grenade bounces
-- that keep 80% of the speed (measured in the game).
local function imagine(me, all, wind, c, fine)
    local a = c.angle * math.pi / 2048
    local vx, vy = math.sin(a) * c.power * c.side, -math.cos(a) * c.power
    local grenade = c.weapon == "grenade"
    local x, y, t, fuse = me.x, me.y, 0, grenade and c.fuse * 1000 or 1e9
    local w = c.weapon == "bazooka" and wind * WIND or 0
    local away = false
    while t < 9000 do
        local dt = math.min(20, math.max(fine and 1 or 4, (fine or 5) / (math.abs(vx) + math.abs(vy) + 0.01)), fuse - t)
        x = x + vx * dt; y = y + vy * dt + GRAV * dt * dt / 2
        vx = vx + w * dt; vy = vy + GRAV * dt; t = t + dt
        if y > LAND_HEIGHT or x < -400 or x > LAND_WIDTH + 400 then return nil end
        if t >= fuse then return x, y, t, vx, vy end
        away = away or math.abs(x - me.x) + math.abs(y - me.y) > 24
        local hog
        if away then
            for i = 1, #all do
                local h = all[i]
                if math.abs(h.x - x) < 13 and math.abs(h.y - y) < 14 then hog = h end
            end
        end
        if hog or solid(x, y, grenade and 5 or 3) then
            if not grenade then return x, y, t, vx, vy end
            local right, down = vx > 0 and 1 or -1, vy > 0 and 1 or -1
            local wall = box(x + right * 5 - 1, y - 3, x + right * 5 + 1, y + 3)
            local floor = box(x - 3, y + down * 5 - 1, x + 3, y + down * 5 + 1)
            if hog then
                if math.abs(hog.x - x) > math.abs(hog.y - y) then wall = true else floor = true end
            end
            if not wall and not floor then floor = true end
            x = x - vx * dt; y = y - vy * dt
            if floor then vx = vx * 0.8; vy = -vy * 0.8 end
            if wall then vx = -vx * 0.8; vy = vy * 0.8 end
            if floor and not wall and math.abs(vx) + math.abs(vy) < 0.04 then return x, y, fuse, 0, 0 end
        end
    end
    return nil
end

local function drop(x, y)  -- how far is the ground below this place? 300 = water or a deep pit
    for d = 0, 300, 20 do if solid(x, y + d, 4) then return d end end
    return 300
end

-- What the network sees of one imagined shot.
local function features(me, all, c, x, y, t, steady, wind)
    local f = {1, c.weapon == "bazooka" and 1 or 0, c.weapon == "grenade" and 1 or 0, c.weapon == "mortar" and 1 or 0,
               c.power, t / 3000, wind / 100, math.min(1, math.sqrt((x - me.x) ^ 2 + (y - me.y) ^ 2) / 300), me.hp / 100, steady}
    local near = {}
    for _, h in ipairs(all) do near[#near + 1] = {d = math.sqrt((h.x - x) ^ 2 + (h.y - y) ^ 2), h = h} end
    table.sort(near, function(p, q) return p.d < q.d end)
    for i = 1, 3 do
        local n = near[i]
        if n and n.d < 160 then
            local h = n.h
            local push = h.x >= x and 1 or -1
            local s = h.ours and -1 or 1
            for _, v in ipairs({s, s * math.max(0, 1 - n.d / 60), s * math.max(0, 1 - n.d / 110), h.hp / 100, (h.x - x) / 60, (h.y - y) / 60,
                                s * drop(h.x + push * 50, h.y) / 300, s * drop(h.x + push * 110, h.y) / 300}) do f[#f + 1] = v end
        else for _ = 1, 8 do f[#f + 1] = 0 end end
    end
    return f
end

local function simple(all, x, y)  -- the plain rule: points by distance, no learning
    local v = 0
    for _, h in ipairs(all) do
        local d = math.sqrt((h.x - x) ^ 2 + (h.y - y) ^ 2)
        v = v + math.min(h.hp, math.max(0, 50 - d / 2)) * (h.ours and -1.2 or 1)
    end
    return v
end

local function net(f)
    local a = f
    for k, L in ipairs(NET) do
        local b = {}
        for j, row in ipairs(L) do
            local s = row[#a + 1]
            for i = 1, #a do s = s + row[i] * a[i] end
            b[j] = (k < #NET) and math.max(0, s) or s
        end
        a = b
    end
    return a[1]
end

local function think(me)
    local all, wind, good, tried = look(), GetWind(), {}, 0
    local function try(c)
        tried = tried + 1
        if c.angle < 0 or c.angle > 1900 or c.power < 0.1 or c.power > 1 then return end
        local x, y, t, vx, vy = imagine(me, all, wind, c)
        if not x then return end
        local s = simple(all, x, y)
        local near = 1e9
        for _, h in ipairs(all) do if not h.ours then near = math.min(near, math.abs(h.x - x) + math.abs(h.y - y)) end end
        good[#good + 1] = {c = c, x = x, y = y, t = t, vx = vx, vy = vy, s = s, near = near}
    end
    for side = -1, 1, 2 do
        for angle = 40, 1500, 73 do
            for p = 3, 20 do
                try({weapon = "bazooka", side = side, angle = angle, power = p / 20})
                try({weapon = "grenade", side = side, angle = angle, power = p / 20, fuse = math.random(1, 5)})
            end
        end
        for angle = 20, 1500, 12 do try({weapon = "mortar", side = side, angle = angle, power = 1}) end  -- it has one strength only
    end
    for _ = 1, 2 do  -- look closer around the best ones
        table.sort(good, function(p, q) return p.s - p.near / 1000 > q.s - q.near / 1000 end)
        local n = math.min(40, #good)
        for i = 1, n do
            local c = good[i].c
            for _ = 1, 10 do
                try({weapon = c.weapon, side = c.side, fuse = c.fuse, angle = c.angle + math.random(-36, 36), power = c.weapon == "mortar" and 1 or c.power + (math.random() - 0.5) * 0.06})
            end
        end
    end
    table.sort(good, function(p, q) return p.s - p.near / 1000 > q.s - q.near / 1000 end)
    if #good == 0 then return nil end
    local any = good[math.random(#good)]
    -- Would it still work if things go a little differently? Look at the best ones again, with small steps and small mistakes.
    for i = 1, math.min(60, #good) do
        local g, sum, same = good[i], 0, 0
        for k = -1, 1 do
            local c = {weapon = g.c.weapon, side = g.c.side, fuse = g.c.fuse, angle = g.c.angle + k, power = math.min(1, g.c.power + k * 0.001)}
            local x, y, t, vx, vy = imagine(me, all, wind, c, 2 + k * 0.3)
            if x then
                sum = sum + simple(all, x, y)
                if math.abs(x - g.x) + math.abs(y - g.y) < 25 then same = same + 1 end
                if k == 0 then g.x, g.y, g.t, g.vx, g.vy = x, y, t, vx, vy end
            end
        end
        g.s, g.steady = sum / 3, same / 3
    end
    while #good > 60 do table.remove(good) end
    table.sort(good, function(p, q) return p.s - p.near / 1000 > q.s - q.near / 1000 end)
    local pick = good[1]
    if MODE == "random" then any.steady = 0; pick = any
    elseif MODE == "net" or EXPLORE > 0 then
        local best = -1e9
        for i = 1, #good do
            local g = good[i]
            g.f = features(me, all, g.c, g.x, g.y, g.t, g.steady, wind)
            g.v = (MODE == "net") and net(g.f) or g.s
            local v = g.v + EXPLORE * 12 * (math.random() + math.random() - 1)
            if v > best then best = v; pick = g end
        end
        if math.random() < EXPLORE * 0.15 then pick = good[math.random(#good)] end
    end
    pick.f = pick.f or features(me, all, pick.c, pick.x, pick.y, pick.t, pick.steady, wind)
    pick.tried = tried
    return pick
end

local function report()  -- what the last shot really brought
    if not before then return end
    local e, en = total(false)
    local o, on = total(true)
    local f = {}
    for i, v in ipairs(before.f) do f[i] = string.format("%.3g", v) end
    say(string.format("shot %s %.0f %.0f %d %d %d %d %s %.1f %s", before.c.weapon, before.x, before.y, before.bx or -1, before.by or -1,
        before.e - e, before.o - o, (before.en - en) .. "/" .. (before.on - on), before.v or before.s, table.concat(f, ",")))
    before = nil
end

function onNewTurn()
    report()
    turns = turns + 1
    plan, state, t0 = nil, "wait", GameTime
end

function onGameTick()
    if turns > 160 then say("result draw turns " .. turns); EndLuaTest(TEST_SUCCESSFUL); return end
    local me = CurrentHedgehog
    if me and GetHogLevel(me) > 0 and band(GetState(me), gstHHThinking) ~= 0 then  -- fair play: it gets its real time to think
        WaitReal(1); thought = thought + 1
    end
    if not me or GetHogLevel(me) ~= 0 or turns == 0 then return end
    local t = GameTime - t0
    if state == "wait" and t > 1200 then
        local x, y = GetGearPosition(me)
        plan = think({x = x, y = y, g = me, hp = GetHealth(me)})
        if not plan then SetWeapon(amSkip); state, t0 = "skip", GameTime; return end
        local e, en = total(false)
        local o, on = total(true)
        plan.e, plan.en, plan.o, plan.on = e, en, o, on
        SetWeapon(AMMO[plan.c.weapon]); state, t0 = "turn", GameTime
    elseif state == "turn" and t > 100 then
        if plan.c.fuse then ParseCommand("timer " .. plan.c.fuse) end
        HogTurnLeft(me, plan.c.side < 0); state = "aim"
    elseif state == "aim" then
        local now = GetGearValues(me)
        local want = math.floor(plan.c.angle + 0.5)
        if now > want then SetGearMessage(me, gmUp) elseif now < want then SetGearMessage(me, gmDown)
        else SetGearMessage(me, 0); state, t0 = "fire", GameTime end
    elseif state == "fire" then
        if t < (plan.c.weapon == "mortar" and 30 or plan.c.power * 1500) then SetGearMessage(me, gmAttack) else SetGearMessage(me, 0); state = "fly"; before = plan end
    elseif state == "skip" and t > 200 then
        SetGearMessage(me, gmAttack); if t > 260 then SetGearMessage(me, 0); state = "fly" end
    end
end

local SHELL = {[gtShell] = true, [gtGrenade] = true, [gtMortar] = true}
function onGearDelete(g)
    if before and SHELL[GetGearType(g)] and not before.bx then before.bx, before.by = GetGearPosition(g) end
    for _, h in ipairs(hogs) do if h.g == g then h.g = nil end end
end

function onGameResult(winner)
    report()
    local e, en = total(false)
    local o, on = total(true)
    say(string.format("result %s turns %d ours %d %d game %d %d thought %d", winner == OURS and "won" or (winner == -1 and "draw" or "lost"), turns, on, o, en, e, thought))
    EndLuaTest(TEST_SUCCESSFUL)
end
