"""Add synchronous time-trial controls to a local, pinned Dust Racing 2D build."""

import hashlib
import tarfile
from pathlib import Path

SOURCE = "e028a49ad427fb0527b2bf05dad72404cc2d20883da1d330cb1319246bdc423a"

# Only record frames explicitly requested after both physics ticks. Qt also
# renders on exposure and resize, which would otherwise duplicate frames.
RENDER = """
        static unsigned tick = 0;
        if (++tick % 2 == 0 && (qEnvironmentVariableIsSet("DUST_VIDEO") ||
                                qEnvironmentVariableIsSet("DUST_SHOW"))) {
            qputenv("DUST_FRAME", "1");
            m_renderer->renderNow();
            qunsetenv("DUST_FRAME");
        }"""
CAPTURE = """
        if (qEnvironmentVariableIsSet("DUST_FRAME") && qEnvironmentVariableIsSet("DUST_VIDEO")) {
            static FILE * pipe = fdopen(qgetenv("DUST_VIDEO").toInt(), "wb");
            static unsigned char rgb[720 * 1280 * 3];
            glReadPixels(0, 0, 1280, 720, GL_RGB, GL_UNSIGNED_BYTE, rgb);
            if (!pipe || fwrite(rgb, sizeof(rgb), 1, pipe) != 1 || fflush(pipe)) std::_Exit(1);
        }
        m_context->swapBuffers(this);"""


def apply(work: Path):
    """Regenerate only local build inputs. Leave unchanged sources untouched."""
    archive = work / "src.tar.gz"
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SOURCE:
        raise ValueError("unexpected upstream archive")
    hook = "void Scene::updateFrame(InputHandler & handler, int step)"
    changes = {
        "trackloader.cpp": [
            (
                "trackPath = path +",
                'if (trackPath != qEnvironmentVariable("DUST_TRACK") + ".trk") continue;\n            trackPath = path +',
            ),
        ],
        "game.cpp": [
            (
                "m_settings.loadResolution(hRes, vRes, fullScreen);",
                "hRes = 1280; vRes = 720; fullScreen = false;",
            ),
            (
                "adjustSceneSize(m_screen->geometry().width(), m_screen->geometry().height());",
                "adjustSceneSize(hRes, vRes);",
            ),
            (
                "m_trackLoader->loadAssets();",
                "m_trackLoader->loadAssets(); m_mode = Mode::TimeTrial; m_lapCount = 1;",
            ),
            (
                "initScene();",
                """initScene();
        m_scene->setActiveTrack(m_trackLoader->track(0));
        m_stateMachine->endStartlightAnimation();
        m_renderer->setFadeValue(1.0f);
        m_renderer->setEnabled(true);""",
            ),
            (
                "m_updateTimer.setInterval(m_updateDelay);",
                "m_updateTimer.setInterval(0);",
            ),
            ("m_renderer->renderNow();", RENDER),
        ],
        "scene.cpp": [
            (hook, Path(__file__).with_name("control.inc").read_text() + "\n" + hook),
            (
                "processUserInput(handler);",
                "drive(*m_cars.at(0), *m_race, *m_activeTrack);",
            ),
            (
                "m_race->init(m_activeTrack, static_cast<size_t>(m_game.lapCount()));",
                "m_race->init(m_activeTrack, static_cast<size_t>(m_game.lapCount())); m_race->start();",
            ),
        ],
        "renderer.cpp": [("m_context->swapBuffers(this);", CAPTURE)],
    }
    with tarfile.open(archive) as src:
        for name, edits in changes.items():
            path = "src/game/" + name
            data = src.extractfile("DustRacing2D-2.1.1/" + path).read().decode()
            for before, after in edits:
                if data.count(before) != 1:
                    raise ValueError(f"{name}: ambiguous patch at {before}")
                data = data.replace(before, after)
            local = work / "engine" / path
            if data != local.read_text():
                local.write_text(data)
