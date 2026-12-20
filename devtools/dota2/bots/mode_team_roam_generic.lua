-- BOT-MMORPG-AI team-fight mode for Dota 2 bot scripting (local lobbies vs Valve bots only).
-- Overrides only the "team roam" mode; Valve's default logic keeps laning, farming, pushing.
-- Copy this bots folder to: ...\steamapps\common\dota 2 beta\game\dota\scripts\vscripts\bots\
-- Lobby: Local Host server, Radiant bots = "Local Dev Script", Dire = default bots (Hard).
-- Official bot API only. Untested until the first run on the PC (2026-12-20).
local NEAR = 1200

local function hpFrac(u) return u:GetHealth() / math.max(1, u:GetMaxHealth()) end

local function weakest(list)
  local best, bestHp = nil, 2
  for _, e in pairs(list) do
    if e:IsAlive() and hpFrac(e) < bestHp then best, bestHp = e, hpFrac(e) end
  end
  return best
end

-- Join a fight only with at least 2 allies near and while healthy.
function GetDesire()
  local bot = GetBot()
  if hpFrac(bot) < 0.45 then return BOT_MODE_DESIRE_NONE end
  local enemies = bot:GetNearbyHeroes(NEAR, true, BOT_MODE_NONE)
  local allies = bot:GetNearbyHeroes(NEAR, false, BOT_MODE_NONE)
  if #enemies > 0 and #allies >= 2 then return BOT_MODE_DESIRE_HIGH end
  return BOT_MODE_DESIRE_NONE
end

-- Focus the weakest enemy hero in range.
function Think()
  local bot = GetBot()
  local target = weakest(bot:GetNearbyHeroes(NEAR, true, BOT_MODE_NONE))
  if target ~= nil then bot:Action_AttackUnit(target, true) end
end
