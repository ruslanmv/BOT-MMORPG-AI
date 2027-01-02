"""Put the AI driver and a fixed clock into the Stunt Rally 3 source: python3 patch_game.py SRC (dev only)."""

import shutil
import sys
from pathlib import Path

here = Path(__file__).parent
src = Path(sys.argv[1]) / "src"


def put(name, old, new):
    p = src / name
    s = p.read_text()
    if new in s:
        return
    assert s.count(old) == 1, (name, old, s.count(old))
    p.write_text(s.replace(old, new))


for f in ("sr_ai.cpp", "sr_ai.h"):
    shutil.copy(here / f, src / "vdrift" / f)
put(
    "vdrift/game.cpp",
    "	car.HandleInputs(carinputs, TickPeriod());",
    "	if (srAiOn())  srAiInputs(app, car, carinputs, TickPeriod(), forceBrake);\n	car.HandleInputs(carinputs, TickPeriod());",
)
put("vdrift/game.cpp", "void GAME::UpdateCarInputs(CAR & car)\n", '#include "sr_ai.h"\nvoid GAME::UpdateCarInputs(CAR & car)\n')
put(
    "game/Update_Thread.cpp",
    "		gtim.reset();\n		\n",
    '		gtim.reset();\n		static const char* fixdt = getenv("SR_FIXDT");  // same steps every time\n		if (fixdt)  dt = atof(fixdt);\n		\n',
)
put("game/Update_Thread.cpp", "		if (!bLoading && !mGraphicsSystem->getQuit() && pGame)", "		if (!srFilmOn() && !bLoading && !mGraphicsSystem->getQuit() && pGame)")
put("game/Update_Thread.cpp", "#include <thread>\n", '#include <thread>\n#include "sr_ai.h"\n')
loop = "OgreCommon/System/Desktop/MainLoopSingleThreaded.cpp"
put(loop, "#include <memory>\n", '#include <memory>\n#ifndef SR_EDITOR\n#include "../vdrift/sr_ai.h"\n#endif\n')
put(
    loop,
    "			if( unitTest.getParams().isRecording() )\n				unitTest.notify",
    "#ifndef SR_EDITOR\n			if( srFilmOn() )  srFilmStep( app.get() );\n#endif\n			if( unitTest.getParams().isRecording() )\n				unitTest.notify",
)
put(loop, "			accumulator += timeSinceLast;\n", "#ifndef SR_EDITOR\n			if( srFilmOn() )  timeSinceLast = srFilmDt();\n#endif\n			accumulator += timeSinceLast;\n")
print("patched")
