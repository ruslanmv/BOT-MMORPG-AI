"""Verify the plugin layout and the isolated read-only ChatGPT surface."""

import asyncio
import json
import sys
from pathlib import Path

import pytest

from devtools import chatgpt_connector as review

ROOT = Path(__file__).resolve().parents[1]


def test_shared_review_plugin():
    catalog = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text())
    entry = next(p for p in catalog["plugins"] if p["name"] == "autoteach")
    plugin = ROOT / entry["source"]["path"]
    assert plugin.resolve() == ROOT / "plugins/autoteach"
    manifests = [
        json.loads((plugin / folder / "plugin.json").read_text())
        for folder in (".claude-plugin", ".codex-plugin")
    ]
    assert {m["name"] for m in manifests} == {entry["name"]}
    assert len({m["version"] for m in manifests}) == 1
    skill = plugin / manifests[1]["skills"] / "review-autoteach/SKILL.md"
    assert "name: review-autoteach" in skill.read_text(encoding="utf-8")
    assert not (plugin / ".mcp.json").exists()


def test_only_committed_guides_and_selected_sources_are_loaded():
    docs = review.snapshot()
    assert set(docs) == {
        "autoteach-lite",
        "ai-assistants",
        "factory-and-lab",
        "genre-base-models",
        "lessons-learned",
        "dataset",
        "runner",
        "evaluation",
        "models",
        "replay",
        "references",
    }
    for key, doc in docs.items():
        assert doc["url"].endswith("/" + review.FILES[key])
        assert doc["text"].strip()
        assert str(ROOT) not in doc["text"]
    assert "class AutoTeachManager" in docs["runner"]["text"]


def test_review_connector_over_stdio():
    mcp = pytest.importorskip("mcp")
    from mcp.client.stdio import stdio_client

    async def verify():
        params = mcp.StdioServerParameters(
            command=sys.executable, args=[str(ROOT / "devtools/chatgpt_connector.py")]
        )
        async with stdio_client(params) as (read, write):
            async with mcp.ClientSession(read, write) as client:
                await client.initialize()
                tools = (await client.list_tools()).tools
                assert {t.name for t in tools} == {
                    "search",
                    "fetch",
                    "autoteach_estimate",
                }
                assert all(
                    t.annotations.readOnlyHint and not t.annotations.openWorldHint
                    for t in tools
                )
                found = await client.call_tool(
                    "search", {"query": "EfficientNetWindow"}
                )
                hit = found.structuredContent["results"][0]
                assert hit["id"] == "autoteach-lite"
                doc = await client.call_tool("fetch", {"id": hit["id"]})
                assert doc.structuredContent["url"] == hit["url"]
                assert "EfficientNetWindow" in doc.structuredContent["text"]
                estimate = await client.call_tool(
                    "autoteach_estimate", {"frames": 10, "batch_size": 4}
                )
                assert (
                    estimate.structuredContent["compact_float32_batch_bytes"]
                    == 4 * 480 * 270 * 3 * 4
                )
                for tool, args in [
                    ("fetch", {"id": "../../.env"}),
                    ("run_tests", {}),
                    ("model_publish", {}),
                    ("autoteach_estimate", {"frames": -1, "batch_size": 0}),
                ]:
                    assert (await client.call_tool(tool, args)).isError

    asyncio.run(asyncio.wait_for(verify(), timeout=45))
