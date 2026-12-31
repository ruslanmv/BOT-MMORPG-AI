"""ModelHub's local preview uses the same sidecar as Play, without a store visit."""

import shutil
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parents[1] / "tauri-ui"
HTML = (UI / "index.html").read_text(encoding="utf-8")
CARD = HTML[
    HTML.index('id="mh-local-player"') : HTML.index('id="mh-just-trained-banner"')
]


def test_local_card_is_hidden_until_the_sidecar_lists_it():
    assert CARD.startswith(
        'id="mh-local-player" aria-labelledby="mh-local-title" hidden>'
    )
    assert 'id="mh-local-toggle"' in CARD and "disabled>▶ Play" in CARD
    assert "Learned from 24 practice worlds" in CARD
    assert 'id="mh-local-status" role="status"' in CARD
    assert "https://" not in CARD


@pytest.mark.skipif(not shutil.which("chromium"), reason="needs Chromium")
def test_modelhub_uses_only_the_verified_local_player_and_its_demo_world():
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as runtime:
        browser = runtime.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(10000)
        page.set_content(
            HTML[
                HTML.index('<div id="tab-models"') : HTML.index('<div id="tab-wizard"')
            ]
        )
        page.add_style_tag(path=UI / "styles/premium.css")
        page.evaluate(
            """() => {
              const policy = {policy_id: 'mine:crafter-student', game_id: 'crafter', source: 'policy'};
              window.policies = [{...policy, source: 'teacher'}];
              window.calls = [];
              window.state = {state: 'idle'};
              window.__TAURI__ = {invoke: async (method, {path, payload}) => {
                if (method !== 'premium_api') throw Error('Unexpected command');
                calls.push([path, payload]);
                if (path.endsWith('/policies')) return {policies};
                if (path.endsWith('/start')) {
                  if (window.fail) throw Error('Could not open the game');
                  state = {...payload, state:'running'};
                }
                if (path.endsWith('/stop')) state = {...state, state:'stopped'};
                return state;
              }};
              window.showModels = on => document.getElementById('tab-models').classList.toggle('active', on);
            }"""
        )
        page.add_script_tag(path=UI / "js/modelstore.js")
        button = page.locator("#mh-local-toggle")
        page.evaluate("showModels(true)")
        page.wait_for_function("calls.length === 1")
        assert button.is_hidden()
        page.evaluate("policies[0].source = 'policy'")
        page.locator("#mh-refresh").click()
        button.click()
        page.wait_for_selector('#mh-local-toggle:text("Stop")')
        assert page.evaluate("calls.filter(([p]) => p.endsWith('/start'))") == [
            [
                "/premium/play/start",
                {"policy_id": "mine:crafter-student", "seed": 18501},
            ]
        ]
        page.evaluate("showModels(false)")
        page.evaluate("showModels(true)")
        button.click()
        page.wait_for_selector('#mh-local-status:text("Stopped")')
        page.evaluate("window.fail = true")
        button.click()
        page.wait_for_selector('#mh-local-status:text("Could not open the game")')
        page.evaluate("window.fail = false")
        button.click()
        page.wait_for_selector('#mh-local-toggle:text("Stop")')
        page.evaluate(
            "state = {...state, state:'finished', game:{success:true}, steps:17}"
        )
        page.wait_for_selector('#mh-local-status:text("17 moves")')
        assert button.is_enabled() and button.inner_text() == "▶ Play"
        # No model selector until two verified local players are available.
        picker = page.locator("#mh-local-choice")
        assert picker.is_hidden()
        page.evaluate(
            """policies.push(
              {policy_id:'mine:minigrid-neural', game_id:'crafter', source:'policy'},
              {policy_id:'mine:crafter-neural', game_id:'crafter', source:'teacher'},
              {policy_id:'store:other', game_id:'crafter', source:'policy'}
            )"""
        )
        page.locator("#mh-refresh").click()
        assert picker.is_hidden()
        page.evaluate(
            """policies.push(
              {policy_id:'mine:minigrid-neural', game_id:'minigrid', source:'policy'},
              {policy_id:'mine:crafter-neural', game_id:'crafter', source:'policy'}
            )"""
        )
        page.locator("#mh-refresh").click()
        picker.wait_for(state="visible")
        assert picker.input_value() == "mine:crafter-student"
        assert picker.locator("option").count() == 3
        assert (
            picker.locator("option:checked").inner_text()
            == "Crafter · Original student"
        )
        for game, seed in (("crafter", 19581), ("minigrid", 881)):
            policy_id = f"mine:{game}-neural"
            picker.select_option(policy_id)
            assert page.locator("#mh-local-player img").is_hidden() == (
                game == "minigrid"
            )
            assert "Neural network" in picker.locator("option:checked").inner_text()
            button.click()
            page.wait_for_selector('#mh-local-toggle:text("Stop")')
            assert picker.is_disabled()
            assert page.evaluate(
                "calls.filter(([p]) => p.endsWith('/start')).pop()[1]"
            ) == {
                "policy_id": policy_id,
                "seed": seed,
            }
            if game == "crafter":
                button.click()
                page.wait_for_selector('#mh-local-status:text("Stopped")')
            else:
                page.evaluate(
                    "state = {...state, state:'finished', game:{success:true}, steps:24}"
                )
                page.wait_for_selector('#mh-local-status:text("Green square reached")')
            assert picker.is_enabled()
        page.evaluate("state = {policy_id:'other', state:'running'}")
        page.locator("#mh-refresh").click()
        page.wait_for_selector('#mh-local-status:text("other game")')
        assert button.is_disabled()
        assert page.evaluate("calls.every(([p]) => p.startsWith('/premium/play/'))")
        browser.close()
