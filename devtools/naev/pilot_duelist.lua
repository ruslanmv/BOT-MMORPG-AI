-- Our duel pilot. Every step it works out where the enemy will be when a shot arrives, turns there, keeps the
-- distance it likes and fires only when a shot can hit. The numbers in P are tuned by practice duels.
require("ai/include/basic.lua")
local C = require("duel_config")
local P = C.params or {}
local NI, NH, NO = 8, 8, 3

local function net(w, x)
   local h, o, k = {}, {}, 0
   for j = 1, NH do
      local s = 0
      for i = 1, NI do k = k + 1; s = s + w[k] * x[i] end
      k = k + 1
      local v = math.max(-20, math.min(20, s + w[k]))
      local p, q = math.exp(v), math.exp(-v)
      h[j] = (p - q) / (p + q)
   end
   for j = 1, NO do
      local s = 0
      for i = 1, NH do k = k + 1; s = s + w[k] * h[i] end
      k = k + 1
      local v = math.max(-20, math.min(20, s + w[k]))
      local p, q = math.exp(v), math.exp(-v)
      o[j] = (p - q) / (p + q)
   end
   return o
end

local function weights()
   local n = tonumber(string.match(ai.pilot():name(), "(%d+)"))
   local d = n and C.duels[n]
   return d and d.w and C.weights[d.w] or C.net
end

control_rate = 0.2
local function par(name, default) return P[name] or default end

function create()
end

function control()
   if ai.taskname() ~= "duel" then
      local e = ai.getenemy()
      if e ~= nil then ai.pushtask("duel", e) end
   end
end

function attacked(attacker)
   if ai.taskname() ~= "duel" then ai.pushtask("duel", attacker) end
end

function distress() end

local function wrap(d)
   d = d % 360
   if d > 180 then d = d - 360 end
   return d
end

function duel()
   local e = ai.target()
   if e == nil or not e:exists() then ai.poptask() return end
   ai.hostile(e)
   ai.settarget(e)
   ai.weapset(3)
   local me = ai.pilot()
   local speed, range = ai.getweapspeed(3, 0), ai.getweaprange(3, 0)
   if speed == nil or speed <= 0 then speed = 550 end
   local ex, ey = e:pos():get()
   local mx, my = me:pos():get()
   local evx, evy = e:vel():get()
   local mvx, mvy = me:vel():get()
   local rx, ry, vx, vy = ex - mx, ey - my, evx - mvx, evy - mvy
   local dist = math.max(1, math.sqrt(rx * rx + ry * ry))
   -- when does a shot meet the enemy? |r + v t| = speed t
   local a, b, c = vx * vx + vy * vy - speed * speed, 2 * (rx * vx + ry * vy), rx * rx + ry * ry
   local t = dist / speed
   local disc = b * b - 4 * a * c
   if math.abs(a) > 1 and disc > 0 then
      local q = math.sqrt(disc)
      local t1, t2 = (-b - q) / (2 * a), (-b + q) / (2 * a)
      if t1 > 0 and (t1 < t2 or t2 <= 0) then t = t1 elseif t2 > 0 then t = t2 end
   end
   t = math.min(t, 3)
   local lead = math.deg(math.atan2(ry + vy * t, rx + vx * t))
   local err = wrap(lead - me:dir())
   local closing = -(rx * vx + ry * vy) / dist
   local o = {0, 0, 0}
   local w = weights()
   if w then
      local side = (rx * vy - ry * vx) / dist
      local seen = wrap(math.deg(math.atan2(-ry, -rx)) - e:dir())  -- how well the enemy points at us
      local ma, ms = me:health()
      local ea, es = e:health()
      o = net(w, {err / 90, dist / range - 0.5, closing / 200, side / 200, seen / 90,
                  (ma + ms - ea - es) / 100, (ma + ms) / 200, (me:energy() or 100) / 100})
   end
   err = wrap(err + 20 * o[1])
   -- steer: the lead point; from far away correct the sideways drift too
   ai.turn(math.max(-1, math.min(1, err * par("gain", 0.12))))
   -- throttle: close in when far, keep a light push when the enemy leaves
   local want = par("near", 0.45) * range
   local push = math.abs(err) < par("push", 25) and (dist > want and closing < par("close", 120) or closing < par("chase", -20))
   if (push and 1 or 0) + 1.5 * o[2] > 0.5 then
      ai.accel(1)
   end
   local width = math.deg(math.atan2(par("size", 14), dist))
   if dist < range * par("reach", 0.95) and math.abs(wrap(lead - me:dir())) < math.max(width, par("cone", 1.5)) * math.exp(1.5 * o[3]) then
      ai.shoot()
      ai.shoot(true)
   end
end
