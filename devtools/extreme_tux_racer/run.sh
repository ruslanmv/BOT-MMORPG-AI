#!/bin/bash
# the practice program with its own little screen
export HOME=/dev/shm/etr/home XDG_CONFIG_HOME=/dev/shm/etr/home/.config ETR_AGENT=1 LIBGL_ALWAYS_SOFTWARE=1 SDL_AUDIODRIVER=dummy ALSOFT_DRIVERS=null
exec xvfb-run -a -s "-screen 0 1920x1080x24 -nolisten tcp" /dev/shm/etr/etr-0.8.3/etr-agent
