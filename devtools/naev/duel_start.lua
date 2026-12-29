--[[
<?xml version='1.0' encoding='utf8'?>
<event name="start_event">
 <trigger>none</trigger>
</event>
--]]
-- Our duel arena (dev only): two ships of the same kind and outfits, one flown by our pilot, one by the game's own.
-- Replaces the "new game" event in a private copy of the data folder; the installed game is not changed.
local C = require("duel_config")
local A, B, n, t = {}, {}, 0, 0  -- the two teams

function create()
   hook.timer(500, "begin")
end

function begin()
   pilot.clear()
   pilot.toggleSpawn(false)
   player.pilot():setInvincible(true)
   player.pilot():setInvisible(true)
   player.cinematics(true, {gui = true, no2x = false})
   next_duel()
   hook.timer(C.tick, "watch")
end

local function ship(ai, fac, pos, dir)
   local p = pilot.addRaw(C.ship, ai, pos, fac)
   if type(p) == "table" then p = p[1] end
   p:rmOutfit("all")
   p:rmOutfit("cores")  -- each faction brings its own engine and hull: not fair, take them off too
   for _, o in ipairs(C.outfits) do
      local got = p:addOutfit(o[1], o[2])
      if got ~= o[2] then print("OUTFIT MISSING " .. o[1] .. " " .. tostring(got)) end
   end
   if n == 1 then
      local names = {}
      for _, o in ipairs(p:outfits()) do names[#names + 1] = tostring(o) end
      table.sort(names)
      local st = p:stats()
      print("SHIP " .. fac .. ": " .. table.concat(names, ", ") .. string.format(" | mass %.0f armour %.0f shield %.0f speed %.0f thrust %.0f turn %.0f", st.mass, st.armour, st.shield, st.speed, st.thrust, st.turn))
   end
   p:setHealth(100, 100)
   for _, c in ipairs(p:cargoList() or {}) do p:cargoRm(c.name, c.q) end  -- random cargo makes one ship heavier
   p:setEnergy(100)
   p:setDir(dir)
   p:rename("DUEL " .. n)  -- tells our pilot which duel this is (practice gives every duel its own numbers)
   p:setVisplayer(true)
   return p
end

function next_duel()
   for _, team in ipairs({A, B}) do
      for _, p in ipairs(team) do if p:exists() then p:rm() end end
   end
   n = n + 1
   local d = C.duels[n]
   if d == nil then
      print("DUELS DONE")
      return
   end
   local c, r = vec2.new(0, 0), vec2.new()
   r:setP(d.dist / 2, d.angle)
   A, B = {}, {}
   for i = 1, d.na do A[i] = ship(d.a, "Empire", c + r + vec2.new(0, 150 * (i - 1)), d.dir_a) end
   for i = 1, d.nb do B[i] = ship(d.b, "Pirate", c - r + vec2.new(0, 150 * (i - 1)), d.dir_b) end
   camera.set(d.cam_b and B[1] or A[1])
   t = 0
   print("DUEL START " .. n)
end

local function left(team)  -- ships alive, and the armour and shield of the healthiest one
   local k, arm, sh = 0, 0, 0
   for _, p in ipairs(team) do
      if p:exists() then
         local x, y = p:health()
         if x > 0 then
            k = k + 1
            if x > arm then arm, sh = x, y end
         end
      end
   end
   return k, arm, sh
end

function watch()
   if C.duels[n] == nil then return end
   t = t + C.tick / 1000
   local ka, aa, as = left(A)
   local kb, ba, bs = left(B)
   if C.trace then print(string.format("T %.1f %d %.0f %.0f %d %.0f %.0f", t, ka, aa, as, kb, ba, bs)) end
   if ka == 0 or kb == 0 or t >= C.limit then
      print(string.format("DUEL END %d t=%.1f a=%d/%.1f b=%d/%.1f", n, t, ka, aa, kb, ba))
      next_duel()
   end
   hook.timer(C.tick, "watch")
end
