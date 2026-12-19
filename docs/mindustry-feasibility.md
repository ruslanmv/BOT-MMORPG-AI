# Mindustry — feasibility (2026-12-19): blocked for now

Mindustry (GPL-3.0, https://github.com/Anuken/Mindustry, https://anuke.itch.io/mindustry) has a
headless dedicated server and official scripting/plugins: a good candidate for bots.

What was tried here:
- **GitHub release** (official server jar): this session's GitHub access only covers its attached
  repositories, so release downloads are refused (HTTP 403); the sandbox network itself is
  unrestricted.
- **itch.io** (official free download, `[Server]Mindustry.zip`, 17 MB): the page and its file
  list load, but the scripted download step answers "invalid key"; stopped rather than
  reverse-engineer the site's browser flow.
- **Build from source** (official repo cloned read-only, 142 MB, commit `19a0f40`;
  `./gradlew server:dist`, Gradle 9.3.1, Java 21): Maven Central answered **429 Too Many
  Requests** for the build's dependencies (Kotlin Gradle plugins, Arc), twice, 4 minutes apart.
  Not worked around (no other mirrors).

Ways forward (owner's choice): retry the build later when Maven Central is not rate-limiting;
or the owner downloads `[Server]Mindustry.zip` from itch.io and puts it in the repo's dev data
(it is never redistributed); or allow this session to fetch the official GitHub release.
