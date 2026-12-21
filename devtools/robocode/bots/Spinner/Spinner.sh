#!/bin/sh
cd "$(dirname "$0")"
exec java -cp "${BOTAPI_JAR:-../../lib/robocode-tankroyale-bot-api.jar}:." Spinner
