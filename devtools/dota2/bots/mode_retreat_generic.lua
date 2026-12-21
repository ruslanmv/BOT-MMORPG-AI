-- BOT-MMORPG-AI retreat mode: go home under 30% health (local lobbies only; untested until first PC run).
function GetDesire()
  local bot = GetBot()
  if bot:GetHealth() / math.max(1, bot:GetMaxHealth()) < 0.30 then return BOT_MODE_DESIRE_VERYHIGH end
  return BOT_MODE_DESIRE_NONE
end

function Think()
  local bot = GetBot()
  bot:Action_MoveToLocation(GetAncient(bot:GetTeam()):GetLocation())
end
