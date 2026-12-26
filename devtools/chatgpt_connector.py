# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp==1.30.0"]
# ///
"""Read-only AutoTeach review server. Never bridge the local developer server."""

import argparse
import re
import subprocess
from pathlib import Path
from typing import Annotated

REPO = Path(__file__).resolve().parents[1]
FILES = {
    "autoteach-lite": "docs/autoteach-lite.md",
    "ai-assistants": "docs/ai-assistants.md",
    "factory-and-lab": "docs/factory-and-lab.md",
    "genre-base-models": "docs/genre-base-models.md",
    "lessons-learned": "docs/lessons-learned.md",
    "dataset": "src/bot_mmorpg/plugins/ai_training/dataset.py",
    "runner": "src/bot_mmorpg/plugins/ai_training/runner.py",
    "evaluation": "src/bot_mmorpg/plugins/ai_training/evaluation.py",
    "models": "src/bot_mmorpg/scripts/models_pytorch.py",
    "replay": "devtools/benchmark_autoteach_lite.py",
    "references": "devtools/intelligence_lab/reference_check.py",
}


def snapshot():
    """Load a fixed set of committed files once, before accepting requests."""

    def git(*args):
        return subprocess.check_output(
            ["git", "--no-replace-objects", *args], cwd=REPO, timeout=15
        ).decode("utf-8")

    revision = git("rev-parse", "--verify", "HEAD").strip()
    docs = {}
    for key, path in FILES.items():
        body = git("cat-file", "blob", f"{revision}:{path}")
        docs[key] = {
            "id": key,
            "title": body.splitlines()[0].lstrip("# ")
            if path.endswith(".md")
            else path,
            "text": body,
            "url": f"https://github.com/ruslanmv/BOT-MMORPG-AI/blob/{revision}/{path}",
        }
    return docs


def create_server():
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations
    from pydantic import Field

    docs = snapshot()
    server = FastMCP(
        "bot-mmorpg-review",
        instructions="Read selected committed AutoTeach source and guides, or estimate tensor storage. No job access or execution.",
        host="127.0.0.1",
        port=8765,
        stateless_http=True,
        json_response=True,
    )
    readonly = ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    )

    @server.tool(annotations=readonly)
    def search(query: str) -> dict[str, list[dict[str, str]]]:
        """Search selected AutoTeach source files and guides by keyword."""
        terms = set(re.findall(r"\w+", query[:256].casefold()))
        hits = []
        for doc in docs.values():
            title, body = doc["title"].casefold(), doc["text"].casefold()
            score = sum(2 * (term in title) + (term in body) for term in terms)
            if score:
                hits.append((score, {k: doc[k] for k in ("id", "title", "url")}))
        hits.sort(key=lambda hit: -hit[0])
        return {"results": [hit for _, hit in hits]}

    @server.tool(annotations=readonly)
    def fetch(id: str) -> dict[str, str]:
        """Return the committed text and source URL of a file found by search."""
        if id not in docs:
            raise ValueError("Unknown document ID")
        return docs[id]

    @server.tool(annotations=readonly)
    def autoteach_estimate(
        frames: Annotated[int, Field(strict=True, ge=1, le=10_000_000)],
        batch_size: Annotated[int, Field(strict=True, ge=1, le=65536)],
        width: Annotated[int, Field(strict=True, ge=1, le=8192)] = 480,
        height: Annotated[int, Field(strict=True, ge=1, le=8192)] = 270,
    ) -> dict[str, object]:
        """Estimate RGB tensor bytes, excluding process overhead and other live batches."""
        rgb = width * height * 3
        return {
            "raw_uint8_bytes": frames * rgb,
            "eager_float32_bytes": frames * rgb * 4,
            "compact_float32_batch_bytes": min(frames, batch_size) * rgb * 4,
            "measured_peak_rss": False,
        }

    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--http", action="store_true", help="Serve only on 127.0.0.1:8765/mcp"
    )
    args = parser.parse_args()
    create_server().run(transport="streamable-http" if args.http else "stdio")
