-- BOT-MMORPG-AI: a Hedgewars player that imagines its shots, then lets a small network choose. Filled in by arena.py.
-- It plays with the normal controls only: turn, aim up or down, hold fire.
HedgewarsScriptLoad("/Scripts/Locale.lua")
local OURS, MODE, EXPLORE, LEVEL, HOGS, WALK = @OURS@, "@MODE@", @EXPLORE@, @LEVEL@, @HOGS@, @WALK@
local NET = @NET@
math.randomseed(@LUCK@)
local GRAV, WIND = 0.0005, 0.0000025  -- per millisecond; measured in the game, the same for every shell
local AMMO = {bazooka = amBazooka, grenade = amGrenade, mortar = amMortar, shotgun = amShotgun, deagle = amDEagle, sniper = amSniperRifle, air = amAirAttack}
local GUN = {shotgun = 2, deagle = 4, sniper = 2}  -- straight shots, and how many of them one turn has
local hogs, plan, state, t0, turns, before, thought, walked = {}, nil, "wait", 0, 0, nil, 0, false
local stood, jump, tries, shots, scoped = nil, nil, 0, 1, false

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

-- One imagined flight with the real laws of the game: gravity, wind, walls. For a grenade: every bounce as the game does it
-- (it keeps 80% of its speed; in a corner it turns round), and the place after 1, 2, 3, 4 and 5 seconds in one go.
local function imagine(me, all, wind, c)
    local a = math.floor(c.angle + 0.5) * math.pi / 2048
    local vx, vy = math.sin(a) * c.power * c.side, -math.cos(a) * c.power
    local grenade = c.weapon == "grenade"
    local r, last = grenade and 5 or 4, grenade and (c.fuse or 5) * 1000 or 9000
    local x, y, t, adv = me.x, me.y, 0, 1
    local w = c.weapon == "bazooka" and wind * WIND or 0
    local at, close, until_ = {}, all, 0
    local function hogs_at(px, py, rx, ry)
        for i = 1, #close do
            local h = close[i]
            if (h.g ~= me.g or t > 400) and math.abs(h.x - px) < 9 + rx and math.abs(h.y - py) < 9 + ry then return true end
        end
        return false
    end
    while t < last do
        if y > LAND_HEIGHT or x < -600 or x > LAND_WIDTH + 600 then break end
        local gx, gy = math.floor(x), math.floor(y)
        local m = 20
        if t >= until_ then  -- which hedgehogs are near enough to matter in the next moments?
            until_ = t + 40; close = {}
            for i = 1, #all do
                local h = all[i]
                if math.abs(h.x - x) < 110 and math.abs(h.y - y) < 110 then close[#close + 1] = h end
            end
        end
        if t > 30 and adv == 1 and not box(gx - m, gy - m, gx + m, gy + m) and not hogs_at(gx, gy, m, m) then  -- free air: one big step
            local dt = math.max(1, math.min(40, math.floor((m - r - 2) / (math.max(math.abs(vx), math.abs(vy)) + 0.02)), 1000 - t % 1000))
            x = x + vx * dt + w * dt * dt / 2; y = y + vy * dt + GRAV * dt * dt / 2
            vx = vx + w * dt; vy = vy + GRAV * dt; t = t + dt
        elseif not grenade then
            x = x + vx; y = y + vy; vx = vx + w; vy = vy + GRAV; t = t + 1
            gx, gy = math.floor(x), math.floor(y)
            if box(gx - r + 1, gy - r + 1, gx + r - 1, gy + r - 1) or hogs_at(gx, gy, r, r) then return x, y, t end
        else
            local ox, oy = vx, vy
            local down, right = vy < 0 and -1 or 1, vx < 0 and -1 or 1
            local function floor(d) return box(gx - r + 1, gy + d * r, gx + r - 1, gy + d * r) or hogs_at(gx, gy + d * r, r - 1, 0) end
            local function wall(d) return box(gx + d * r, gy - r + 1, gx + d * r, gy + r - 1) or hogs_at(gx + d * r, gy, 0, r - 1) end
            local v, h, falling = 0, 0, true
            if floor(down) then v = down; vx = vx * 0.8; vy = -vy * 0.8; falling = false
            elseif adv == 1 and floor(-down) then v = -down; if down == -1 then falling = true end end
            if wall(right) then h = right; vx = -vx * 0.8; vy = vy * 0.8
            elseif adv == 1 and wall(-right) then h = -right end
            if v ~= 0 and h ~= 0 and adv == 1 and (v == -1 or math.abs(ox) + math.abs(oy) > 0.2) then  -- a corner
                vx = math.abs(oy * 0.64) * (ox < 0 and -1 or 1); vy = math.abs(ox * 0.8) * (oy < 0 and -1 or 1)
                if v > 0 and h > 0 and ox >= 0 and oy >= 0 then vx = -math.abs(vx); vy = -math.abs(vy)
                elseif v > 0 and h < 0 and (ox < 0 or oy < 0) then
                    vy = (oy >= 0) and -math.abs(vy) or math.abs(vy); if oy >= 0 then vx = math.abs(vx) end
                elseif v < 0 and h > 0 and ox >= 0 then vx = -math.abs(vx); vy = math.abs(vy)
                elseif v < 0 and h < 0 and ox < 0 and oy < 0 then vx = math.abs(vx) end
                falling = false; adv = 10
            end
            if adv > 1 then adv = adv - 1 end
            if falling then vy = vy + GRAV end
            x = x + vx; y = y + vy; t = t + 1
            if not falling and math.abs(vx) + math.abs(vy) < 0.05 then
                for f = math.ceil(t / 1000), 5 do at[f] = {x, y} end
                break
            end
        end
        if grenade and t % 1000 == 0 then at[t / 1000] = {x, y} end
    end
    if not grenade then return nil end
    return at
end

-- A shotgun pellet flies straight on until it touches something.
local function pellet(me, all, side, angle)
    local a = angle * math.pi / 2048
    local dx, dy, x, y = math.sin(a) * side, -math.cos(a), me.x, me.y
    for i = 1, 1500 do
        x = x + dx * 2; y = y + dy * 2
        if x < -50 or x > LAND_WIDTH + 50 or y < -400 or y > LAND_HEIGHT then return nil end
        if i > 6 then
            for k = 1, #all do local h = all[k]; if h.g ~= me.g and math.abs(h.x - x) < 9 and math.abs(h.y - y) < 9 then return x, y end end
        end
        if solid(x, y, 1) then return x, y end
    end
    return nil
end

local function drop(x, y)  -- how far is the ground below this place? 300 = water or a deep pit
    for d = 0, 300, 20 do if solid(x, y + d, 4) then return d end end
    return 300
end

-- What the network sees of one imagined shot.
local function features(me, all, c, x, y, t, steady, wind)
    local f = {1, c.weapon == "bazooka" and 1 or 0, c.weapon == "grenade" and 1 or 0, c.weapon == "mortar" and 1 or 0, GUN[c.weapon] and 1 or 0,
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

local bombs  -- where the six bombs of an air strike would land
local function simple(all, x, y, weapon)
    local v = 0
    for _, h in ipairs(all) do
        local d, hit = math.sqrt((h.x - x) ^ 2 + (h.y - y) ^ 2), 0
        if weapon == "shotgun" then hit = 2 * math.max(0, math.min(25, 31 - d))
        elseif weapon == "deagle" then hit = d < 12 and 28 or 0
        elseif weapon == "sniper" then hit = d < 12 and 50 or 0
        elseif weapon == "air" then  -- six bombs in a row, 30 apart, straight down
            for k = -2.5, 2.5 do
                local bx, by = x + k * 30, h.y - 1e9
                if bombs and bombs[k] then by = bombs[k] end
                hit = hit + math.max(0, 30 - math.sqrt((h.x - bx) ^ 2 + (h.y - by) ^ 2) / 2)
            end
        else hit = math.max(0, 50 - d / 2) end
        v = v + math.min(h.hp, hit) * (h.ours and -1.2 or 1)
    end
    if weapon == "mortar" then  -- its pieces fly on and hit whoever is near, also us
        for _, h in ipairs(all) do if h.ours and math.abs(h.x - x) < 160 and y - h.y > -200 and y - h.y < 260 then v = v - 25 end end
    end
    if weapon == "deagle" or weapon == "sniper" or weapon == "air" then v = v - 12 end  -- we have only a few of these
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

local function search(me, all, wind, coarse, only)
    local good, tried = {}, 0
    local function add(c, x, y, t)
        local near = 1e9
        for _, h in ipairs(all) do if not h.ours then near = math.min(near, math.abs(h.x - x) + math.abs(h.y - y)) end end
        good[#good + 1] = {c = c, x = x, y = y, t = t, s = simple(all, x, y, c.weapon), near = near}
    end
    local function try(c)
        if c.angle < 0 or c.angle > 1900 or c.power < 0.1 or c.power > 1 then return end
        tried = tried + 1
        if c.weapon == "air" then
            bombs = {}
            for k = -2.5, 2.5 do
                local bx, by = c.tx + k * 30, -300
                local landed = false
                while by < LAND_HEIGHT and not landed do
                    by = by + 8
                    landed = solid(bx, by, 4)
                    for _, h in ipairs(all) do landed = landed or math.abs(h.x - bx) < 12 and math.abs(h.y - by) < 12 end
                end
                bombs[k] = by
            end
            add(c, c.tx, c.ty, 0); return
        end
        if GUN[c.weapon] then
            local x, y = pellet(me, all, c.side, c.angle)
            if x then add(c, x, y, 0) end
            return
        end
        local x, y, t = imagine(me, all, wind, c)
        if c.weapon ~= "grenade" then
            if x then add(c, x, y, t) end
        elseif c.fuse then if x[c.fuse] then add(c, x[c.fuse][1], x[c.fuse][2], c.fuse * 1000) end
        else
            for f, p in pairs(x) do add({weapon = "grenade", side = c.side, angle = c.angle, power = c.power, fuse = f}, p[1], p[2], f * 1000) end
        end
    end
    local wide = coarse and 2 or 1
    for _, h in ipairs(all) do
        if not h.ours then
            for k = -8, 8, 4 do
                local dx, dy = h.x - me.x, h.y + k - me.y
                local angle = math.floor(math.atan2(math.abs(dx), -dy) * 2048 / math.pi + 0.5)
                try({weapon = "shotgun", side = dx < 0 and -1 or 1, angle = angle, power = 0.5})
                if not only then
                    if GetAmmoCount(me.g, amDEagle) > 0 then try({weapon = "deagle", side = dx < 0 and -1 or 1, angle = angle, power = 0.5}) end
                    if GetAmmoCount(me.g, amSniperRifle) > 0 then try({weapon = "sniper", side = dx < 0 and -1 or 1, angle = angle, power = 0.5}) end
                end
            end
            if not only and GetAmmoCount(me.g, amAirAttack) > 0 then
                for k = -60, 60, 30 do try({weapon = "air", side = 1, angle = 500, power = 0.5, tx = h.x + k, ty = h.y}) end
            end
        end
    end
    for side = -1, only and -2 or 1, 2 do
        for angle = 40, 1500, 73 * wide do
            for p = 3, 20, wide do try({weapon = "bazooka", side = side, angle = angle, power = p / 20}) end
        end
        for angle = 60, coarse and 0 or 1500, 145 do
            for p = 3, 20, 3 do try({weapon = "grenade", side = side, angle = angle, power = p / 20}) end
        end
        for angle = 20, 1500, 12 * wide do try({weapon = "mortar", side = side, angle = angle, power = 1}) end  -- it has one strength only
    end
    local function order() table.sort(good, function(p, q) return p.s - p.near / 1000 > q.s - q.near / 1000 end) end
    for _ = 1, only and 0 or coarse and 1 or 2 do  -- look closer around the best ones
        order()
        for i = 1, math.min(coarse and 12 or 24, #good) do
            local c = good[i].c
            for _ = 1, c.fuse and 4 or (GUN[c.weapon] or c.weapon == "air") and 0 or 8 do
                try({weapon = c.weapon, side = c.side, fuse = c.fuse, angle = c.angle + math.random(-36, 36),
                     power = c.weapon == "mortar" and 1 or c.power + (math.random() - 0.5) * 0.06})
            end
        end
    end
    order()
    return good, tried
end

-- Where could it walk? As the game does it, pixel by pixel: up to 6 pixels up or down at each step, else it stands before a wall or
-- falls. We stop before falls that hurt and before water. Gives the places on the way.
local function walk(me, dir, far, every)
    local x, y, out, jumps = math.floor(me.x), math.floor(me.y), {}, 0
    local function wall(py) return box(x + dir * 9, py - 8, x + dir * 9, py + 8) end
    local function ground(py) return box(x - 8, py + 9, x + 8, py + 9) end
    while math.abs(x - me.x) < far do
        if x < 20 or x > LAND_WIDTH - 20 then break end
        local up = 0
        while up < 6 and wall(y - up) and not box(x - 8, y - up - 10, x + 8, y - up - 10) do up = up + 1 end
        if wall(y - up) then  -- a wall: would a jump get over it?
            local free
            for d = 7, 54 do  -- a small jump, or a backflip for a high wall
                if box(x - 8, y - d - 9, x + 8, y - d - 9) then break end
                if not wall(y - d) and not box(x - 8, y - d - 9, x + 8, y - d - 9) then free = d; break end end
            jumps = jumps + 1
            if not free or jumps > 4 then break end
            up = free
        end
        x = x + dir; y = y - up
        local fall = 0
        while fall < 100 and not ground(y + fall) do fall = fall + 1 end
        if fall >= 100 or y + fall > LAND_HEIGHT - 30 then break end
        y = y + fall
        if math.abs(x - me.x) >= every * (#out + 1) then out[#out + 1] = {x = x, y = y} end
    end
    return out
end

local function think(me, walked)
    local all, wind = look(), GetWind()
    local good, tried = search(me, all, wind)
    if WALK and not walked and MODE ~= "random" then  -- would another place nearby give a better shot?
        local here, best, to = #good > 0 and good[1].s or -50, 0, nil
        for dir = -1, 1, 2 do
            for n, p in ipairs(walk(me, dir, 420, 70)) do
                local all2 = {}
                for i, h in ipairs(all) do all2[i] = (h.g == me.g) and {x = p.x, y = p.y, hp = h.hp, ours = true, g = h.g} or h end
                local g2 = search({x = p.x, y = p.y, g = me.g, hp = me.hp}, all2, wind, true)
                local v = (#g2 > 0 and g2[1].s or -50) - n  -- a shorter way is safer
                if v > here + 8 and v > best then best, to = v, p.x end
            end
        end
        if to then return {to = to} end
    end
    if #good == 0 then return nil end
    local any = good[math.random(#good)]
    -- Would it still work if things go a little differently? Look at the best ones again, with small steps and small mistakes.
    for i = 1, math.min(30, #good) do
        local g, sum, same = good[i], 0, 0
        if g.c.weapon == "air" then sum, same = 3 * g.s, 3 end
        for k = -1, g.c.weapon == "air" and -2 or 1 do
            local c = {weapon = g.c.weapon, side = g.c.side, angle = g.c.angle + k, power = math.min(1, g.c.power + k * 0.001)}
            local x, y
            if GUN[c.weapon] then x, y = pellet(me, all, c.side, c.angle) else x, y = imagine(me, all, wind, c) end
            if g.c.fuse then local p = x[g.c.fuse]; x, y = p and p[1], p and p[2] end
            if x then
                sum = sum + simple(all, x, y, c.weapon)
                if math.abs(x - g.x) + math.abs(y - g.y) < 25 then same = same + 1 end
            end
        end
        g.s, g.steady = sum / 3, same / 3
    end
    while #good > 30 do table.remove(good) end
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
    plan, state, t0, walked = nil, GetHogLevel(CurrentHedgehog) == 0 and "wait" or "over", GameTime, false
    shots, scoped = 1, false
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
        local clock = RealMs()
        plan = think({x = x, y = y, g = me, hp = GetHealth(me)}, walked)
        say(string.format("thinks %.0f turn %d tried %s", RealMs() - clock, turns, tostring(plan and plan.tried)))
        if plan and plan.to then state, t0, stood, jump, tries = "walk", GameTime, nil, nil, 0; return end
        if not plan then SetWeapon(amSkip); state, t0 = "skip", GameTime; return end
        local e, en = total(false)
        local o, on = total(true)
        plan.e, plan.en, plan.o, plan.on = e, en, o, on
        SetWeapon(AMMO[plan.c.weapon]); state, t0 = "turn", GameTime
    elseif state == "walk" then
        local x = GetGearPosition(me)
        local left = plan.to < x
        if jump then  -- in the air or getting ready: first a long jump, next time a backflip (turned away from the wall)
            local j = GameTime - jump
            if tries % 2 == 1 then if j == 1 then SetGearMessage(me, gmLJump) elseif j == 2 then SetGearMessage(me, 0) end
            else
                if j == 1 then HogTurnLeft(me, not left) elseif j == 20 or j == 220 then SetGearMessage(me, gmHJump)
                elseif j == 21 or j == 221 then SetGearMessage(me, 0) end
            end
            if j > 1500 then jump = nil; stood = nil end
            return
        end
        if t % 400 == 0 then
            if stood and math.abs(x - stood) < 3 then tries = tries + 1; jump = GameTime; SetGearMessage(me, 0); return end
            stood = x
        end
        if math.abs(x - plan.to) < 4 or t > 20000 or tries > 8 then
            SetGearMessage(me, 0); walked, state, t0 = true, "wait", GameTime
        else SetGearMessage(me, left and gmLeft or gmRight) end
    elseif state == "turn" and t > 100 then
        if plan.c.fuse then ParseCommand("timer " .. plan.c.fuse) end
        if plan.c.tx then ParseCommand("put") end
        HogTurnLeft(me, plan.c.side < 0); state, shots = "aim", 1
    elseif state == "aim" then
        local now = GetGearValues(me)
        local want = math.floor(plan.c.angle + 0.5)
        if now > want then SetGearMessage(me, gmUp) elseif now < want then SetGearMessage(me, gmDown)
        else SetGearMessage(me, 0); state, t0 = "fire", GameTime end
    elseif state == "fire" then
        if t < ((plan.c.weapon == "mortar" or GUN[plan.c.weapon] or plan.c.tx) and 30 or plan.c.power * 1500) then SetGearMessage(me, gmAttack) else
            SetGearMessage(me, 0)
            if not before then before = plan end
            -- the rifle first puts up its scope and then needs a second press
            if plan.c.weapon == "sniper" and not scoped then scoped = true; state, t0 = "scope", GameTime
            else scoped = false; state, t0 = shots < (GUN[plan.c.weapon] or 1) and "second" or "fly", GameTime end
        end
    elseif state == "scope" and t > 300 then state, t0 = "aim", GameTime
    elseif state == "second" and t > 1200 then  -- the shotgun has two shots: aim again, everybody may have moved
        local x, y = GetGearPosition(me)
        local here = {x = x, y = y, g = me, hp = GetHealth(me)}
        if plan.c.weapon == "shotgun" then
            local good = search(here, look(), GetWind(), true, true)
            if #good > 0 and good[1].s > 0 then plan = good[1] end
        end
        shots = shots + 1; HogTurnLeft(me, plan.c.side < 0); state, t0 = "aim", GameTime
    elseif state == "skip" and t > 200 then
        SetGearMessage(me, gmAttack); if t > 260 then SetGearMessage(me, 0); state = "fly" end
    end
end

function onGearAdd(g)
    if GetGearType(g) == gtAirAttack and plan and plan.c and plan.c.tx and GetHogLevel(CurrentHedgehog) == 0 then SetGearTarget(g, plan.c.tx, plan.c.ty) end
end

local SHELL = {[gtShell] = true, [gtGrenade] = true, [gtMortar] = true, [gtShotgunShot] = true, [gtDEagleShot] = true, [gtSniperRifleShot] = true, [gtAirBomb] = true}
function onGearDelete(g)
    if before and SHELL[GetGearType(g)] and not before.bx then before.bx, before.by = GetGearPosition(g) end
    for _, h in ipairs(hogs) do if h.g == g then h.g = nil end end
end

function onGameResult()
    report()
    local e, en = total(false)
    local o, on = total(true)
    say(string.format("result %s turns %d ours %d %d game %d %d thought %d", (on > 0 and en == 0) and "won" or (en > 0 and on == 0) and "lost" or "draw", turns, on, o, en, e, thought))
    EndLuaTest(TEST_SUCCESSFUL)
end
