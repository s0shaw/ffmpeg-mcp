import asyncio

import pytest

from ffmpeg_mcp import guides
from ffmpeg_mcp.server import mcp


def test_guides_load():
    assert {"workflow", "screencast", "gaming", "vertical", "montage"} <= set(guides.names())
    assert guides.read("workflow").startswith("# Editing workflow")
    with pytest.raises(ValueError):
        guides.read("../server")


def test_prompts_registered():
    prompts = {p.name for p in asyncio.run(mcp.list_prompts())}
    assert prompts == {f"edit_{n}" for n in guides.names() if n != "workflow"}
    result = asyncio.run(mcp.get_prompt("edit_gaming", {"workspace_name": "ws", "goal": "30s reel"}))
    text = result.messages[0].content.text
    assert "Gaming highlights" in text and "Goal: 30s reel" in text
