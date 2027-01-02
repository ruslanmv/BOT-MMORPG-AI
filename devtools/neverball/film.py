"""Make a film version of Neverball 1.6.0: fixed 1/60 s per picture, raw pictures to the file in FILM, no window timing.

python film.py SOURCE_COPY   (then: make neverball CFLAGS="-O2 -fcommon" ENABLE_FS=stdio ENABLE_NLS=0)
"""

import sys
from pathlib import Path

root = Path(sys.argv[1])


def edit(name, *pairs):
    p = root / name
    s = p.read_text()
    for a, b in pairs:
        assert s.count(a) == 1, (name, a, s.count(a))
        s = s.replace(a, b)
    p.write_text(s)


edit(
    "ball/main.c",
    (
        "        if ((t1 = SDL_GetTicks()) > t0)",
        '        if ((t1 = getenv("FILM") ? t0 + 1 : SDL_GetTicks()) > t0)',
    ),
    (
        "            st_timer(0.001f * (t1 - t0));",
        '            st_timer(getenv("FILM") ? 1.0f / 60.0f : 0.001f * (t1 - t0));',
    ),
)
edit(
    "share/video.c",
    (
        "    snapshot_take();\n",
        """    snapshot_take();
    if (getenv("FILM")) {   /* the whole picture, bottom line first (ffmpeg: vflip) */
        static FILE *f; static char *b; int w = video.device_w, h = video.device_h;
        if (!f) { f = fopen(getenv("FILM"), "wb"); b = malloc(w * h * 3); glPixelStorei(GL_PACK_ALIGNMENT, 1); fprintf(stderr, "FILM %d %d\\n", w, h); }
        glReadPixels(0, 0, w, h, GL_RGB, GL_UNSIGNED_BYTE, b); if (fwrite(b, 3, w * h, f) != (size_t) (w * h)) exit(0);
    }
""",
    ),
)
# the replay ends: close the film instead of showing a menu; no word "Replay" over the picture
edit(
    "ball/st_demo.c",
    (
        "        demo_paused = 0;\n        goto_state(&st_demo_end);",
        '        demo_paused = 0;\n        if (getenv("FILM")) exit(0);\n        goto_state(&st_demo_end);',
    ),
    (
        "    if (time_state() < prelude)\n        gui_paint(id);",
        '    if (time_state() < prelude && !getenv("FILM"))\n        gui_paint(id);',
    ),
)
# gentle on the eyes: the floor's tilt is drawn smaller (the ball's path is not changed)
edit(
    "ball/game_draw.c",
    ("    const float *ball_p = gd->vary.uv[0].p;\n\n    /* Rotate the environment about the position of the ball. */\n\n    glTranslatef", "    const float *ball_p = gd->vary.uv[0].p;\n    float s = getenv(\"TILTSHOW\") ? atof(getenv(\"TILTSHOW\")) : 1;\n\n    /* Rotate the environment about the position of the ball. */\n\n    glTranslatef"),
    ("glRotatef(-tilt->rz * d,", "glRotatef(-tilt->rz * s * d,"),
    ("glRotatef(-tilt->rx * d,", "glRotatef(-tilt->rx * s * d,"),
)
p = root / "ball/game_draw.c"
p.write_text("#include <stdlib.h>\n" + p.read_text())
