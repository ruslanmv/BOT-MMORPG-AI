-- BOT-MMORPG-AI: fast, unattended AI-vs-AI test matches (offline skirmish only).
-- Active ONLY when the start script sets the mod option botmmo=1 (our match scripts); normal games are untouched.
-- Raises the game speed at start, logs progress, logs the winning ally teams at game over and quits.
-- Installed by devtools/bar/bar_match.py into <BAR data>/LuaUI/Widgets/ (BAR allows local user widgets).

function widget:GetInfo()
	return {
		name = "BOTMMO fast AI match",
		desc = "Speeds up and ends BOT-MMORPG-AI test matches (only in matches started with botmmo=1)",
		author = "BOT-MMORPG-AI",
		date = "2026-12-24",
		license = "GPL-2.0",
		layer = 0,
		enabled = true,
	}
end

local active = false
local speed = 10

function widget:Initialize()
	local mo = Spring.GetModOptions() or {}
	active = tostring(mo.botmmo or "") == "1"
	speed = tonumber(mo.botmmo_speed or "") or speed
	if not active then
		widgetHandler:RemoveWidget(self)
		return
	end
	Spring.Echo("BOTMMO active speed=" .. speed)
end

function widget:GameStart()
	Spring.SendCommands("setmaxspeed " .. speed)
	Spring.SendCommands("setminspeed " .. speed)
	Spring.Echo("BOTMMO gamestart")
end

function widget:GameFrame(f)
	if f % 900 == 0 then
		local userSpeed, realSpeed = Spring.GetGameSpeed()
		Spring.Echo(string.format("BOTMMO frame=%d speed=%s real=%.2f", f, tostring(userSpeed), realSpeed or -1))
	end
end

function widget:GameOver(winners)
	local w = {}
	for _, a in ipairs(winners or {}) do
		w[#w + 1] = tostring(a)
	end
	Spring.Echo("BOTMMO gameover frame=" .. Spring.GetGameFrame() .. " winners=" .. table.concat(w, ","))
	Spring.SendCommands("quitforce")
end
