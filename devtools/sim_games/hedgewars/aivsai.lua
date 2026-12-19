HedgewarsScriptLoad("/Scripts/Locale.lua")
function onGameInit()
    Seed = "botmmo1"
    Map = "Bamboo"
    Theme = "Bamboo"
    TurnTime = 20000
    GameFlags = 0
    MinesNum = 0
    AddMissionTeam = nil
    AddTeam("Red", -1, "Simple", "Island", "Default")
    for i = 1, 4 do AddHog("r" .. i, 1, 100, "NoHat") end
    AddTeam("Blue", -2, "Simple", "Island", "Default")
    for i = 1, 4 do AddHog("b" .. i, 5, 100, "NoHat") end
end
function onGameResult(winner)
    WriteLnToConsole("BOTMMO_RESULT winner_clan=" .. tostring(winner))
    EndLuaTest(TEST_SUCCESSFUL)
end
function onGameTick()
    if GameTime > 1200000 then
        WriteLnToConsole("BOTMMO_RESULT timeout")
        EndLuaTest(TEST_SUCCESSFUL)
    end
end
