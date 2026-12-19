/* BotRoute: dev-only OpenTTD AI for G09 (docs/g09-openttd-route.md). GPL-2.0-compatible. */
class BotRoute extends AIInfo {
  function GetAuthor() { return "BOT-MMORPG-AI dev"; }
  function GetName() { return "BotRoute"; }
  function GetShortName() { return "BTRT"; }
  function GetDescription() { return "Dev test: one bounded bus route between two towns"; }
  function GetVersion() { return 1; }
  function GetDate() { return "2026-12-19"; }
  function CreateInstance() { return "BotRoute"; }
  function GetAPIVersion() { return "13"; }
  function GetSettings() {
    AddSetting({name = "mode", description = "0 idle, 1 planner, 2 random",
      min_value = 0, max_value = 2, easy_value = 1, medium_value = 1, hard_value = 1,
      custom_value = 1, flags = CONFIG_NONE});
    AddSetting({name = "max_buses", description = "bus limit",
      min_value = 1, max_value = 5, easy_value = 5, medium_value = 5, hard_value = 5,
      custom_value = 5, flags = CONFIG_NONE});
  }
}
RegisterAI(BotRoute());
