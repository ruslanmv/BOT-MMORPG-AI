# Batch helpers for the test worlds (development only)

| Script | What it does |
|---|---|
| `stk_record_tracks.sh` | Records SuperTuxKart track by track (each in its own process, 3 at a time) so a crashing track loses only itself |
| `stk_record_karts.sh` | Records the "kart close ahead" data: 10 training tracks and the 6 held-out test tracks |
| `md_ai_labels.py` | Measures how well a free OllaBridge vision route labels MetaDrive pictures against the simulator's truth |
| `flare_ai_labels.py` | The same for Flare screens |
| `factory_mcp.py` | Calls the connector's `factory_start` over the real MCP protocol (live check) |
| `factory_live.py` | Live run of `sim_frames` → `sim_train` → `sim_eval` → `store_search` through the connector |

Shell scripts write logs to `$OUT` (default `/tmp/ui-checks`). OllaBridge scripts use the
paired device in `~/.config/botmmo/pair.json` and free routes only.
