"""Add the pilot (picture out, keys and mouse in) to a Veloren source checkout. Dev only; GPL-3.0 like Veloren.
usage: patch_client.py <veloren source> [--lesson-mesh-threads]     (running it twice changes nothing)"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ON = "crate::pilot::get()"
EDITS = {
    "lib.rs": [("pub mod profile;\n", "pub mod pilot;\npub mod profile;\n")],
    "window.rs": [
        # the PC's real mouse is never captured, and the window stays out of the way
        ("    pub fn grab_cursor(&mut self, grab: bool) {\n",
         "    pub fn grab_cursor(&mut self, grab: bool) {\n"
         f"        if {ON}.is_some() {{\n            return;\n        }}\n"),
        ("            .with_maximized(window.maximised);\n",
         f"            .with_active({ON}.is_none())\n            .with_visible({ON}.is_none_or(|p| p.show))\n"
         f"            .with_maximized(window.maximised && {ON}.is_none());\n"),
    ],
    "run.rs": [
        ("        let max_fps = get_fps(global_state.settings.graphics.max_fps);\n",
         "        let max_fps = get_fps(global_state.settings.graphics.max_fps);\n"
         f"        let pilot = {ON}.is_some();\n"
         "        let max_fps = if pilot { crate::pilot::fps() } else { max_fps };\n"),
        ("= if global_state.window.focused {", "= if global_state.window.focused || pilot {"),
    ],
    "session/mod.rs": [
        ("            let input_vec = self.key_state.dir_vec();\n",
         f"            if let Some(pilot) = {ON} {{\n"
         "                pilot.drive(\n                    &mut self.key_state,\n                    &mut self.scene,\n"
         "                    &mut self.client.borrow_mut(),\n                    &mut global_state.window,\n                );\n"
         "            }\n            let input_vec = self.key_state.dir_vec();\n"),
    ],
    "menu/main/mod.rs": [
        ("        // Poll client creation.\n",
         f"        if let Some(pilot) = {ON}\n            && matches!(self.init, InitState::None)\n        {{\n"
         "            attempt_login(\n                ConnectionArgs::Tcp {\n                    hostname: pilot.server.clone(),\n"
         "                    prefer_ipv6: false,\n                },\n                &mut self.init,\n"
         "                &global_state.tokio_runtime,\n                None,\n                &global_state.config_dir,\n"
         "                global_state.args.client_type.0,\n            );\n        }\n\n        // Poll client creation.\n"),
        ("                Some(InitOutMsg::RequestCredentials(auth_server)) => {\n",
         f"                Some(InitOutMsg::RequestCredentials(auth_server)) if {ON}.is_some() => {{\n"
         f"                    let name = {ON}.map(|p| p.name.clone()).unwrap_or_default();\n"
         "                    // our offline server has no accounts and no passwords\n"
         "                    clientinit.provide_credentials(\n                        auth_server,\n"
         "                        Ok(client::Credentials::Username(name)),\n                    );\n                },\n"
         "                Some(InitOutMsg::RequestCredentials(auth_server)) => {\n"),
    ],
    "menu/char_selection/mod.rs": [
        ("        if client_registered {\n            // Handle window events\n",
         "        if client_registered {\n"
         f"            if let Some(pilot) = {ON} {{\n"
         "                pilot.join(&mut self.client.borrow_mut());\n            }\n            // Handle window events\n"),
    ],
}  # fmt: skip


def mesh_dispatch(text: str, enabled: bool) -> str:
    """Optional dedicated lesson build for a one-worker Veloren slow job pool.

    Keep the upstream active-mesh limit, job body, result channel and terrain.
    Switching back restores only our own replacement.
    """
    before = (
        "scene_data\n                .state\n                .slow_job_pool()\n"
        '                .spawn("TERRAIN_MESHING", move || {'
    )
    after = "std::thread::spawn(move || { // BOTMMO lesson mesh"
    if enabled:
        if after in text:
            return text
        if text.count(before) != 1:
            raise SystemExit("Cannot identify the Veloren terrain mesh job")
        return text.replace(before, after)
    return text.replace(after, before)


def main(src: Path, mesh_threads: bool = False) -> None:
    vox = src / "voxygen"
    shutil.copy(HERE / "pilot.rs", vox / "src" / "pilot.rs")
    toml = vox / "Cargo.toml"
    t = toml.read_text(encoding="utf-8")
    if "\nserde_json" not in t:
        toml.write_text(t.replace("\nserde = {", '\nserde_json = "1"\nserde = {', 1), encoding="utf-8", newline="\n")  # fmt: skip
    for name, edits in EDITS.items():
        p = vox / "src" / name
        # always start from the untouched file, so a changed patch replaces an older one
        s = subprocess.run(["git", "-C", str(src), "show", f"HEAD:voxygen/src/{name}"], capture_output=True, check=True).stdout.decode("utf-8")  # fmt: skip
        s = s.replace("\r\n", "\n")
        for old, new in edits:
            if s.count(old) != 1:
                raise SystemExit(
                    f"{name}: found {s.count(old)} times, expected once: {old[:70]!r}"
                )
            s = s.replace(old, new)
        if p.read_text(encoding="utf-8") != s:
            p.write_text(s, encoding="utf-8", newline="\n")
    terrain = vox / "src" / "scene" / "terrain" / "mod.rs"
    if mesh_threads or terrain.is_file():
        source = terrain.read_text(encoding="utf-8")
        patched = mesh_dispatch(source, mesh_threads)
        if source != patched:
            terrain.write_text(patched, encoding="utf-8", newline="\n")
    # big files are placeholders in a light checkout: take the window icon from the installed game
    icon = src / "assets" / "voxygen" / "logo.ico"
    game = os.environ.get("BOTMMO_VELOREN", "E:/Veloren/weekly-2026-12-18")
    if icon.read_bytes()[:4] != b"\x00\x00\x01\x00":
        shutil.copy(Path(game) / "assets" / "voxygen" / "logo.ico", icon)
    print("patched")


if __name__ == "__main__":
    main(Path(sys.argv[1]), "--lesson-mesh-threads" in sys.argv[2:])
