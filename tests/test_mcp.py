import json
import sys
import tempfile
import unittest
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


class Interop(unittest.IsolatedAsyncioTestCase):
    async def test_stdio(self):
        template = (ROOT / "client.example.json").read_text()
        self.assertIn(template, (ROOT / "README.md").read_text())
        entry = json.loads(template)["mcpServers"]["transcripts"]
        args = [s.replace("/absolute/path/transcript-search-mcp", str(ROOT)) for s in entry["args"]]
        config = StdioServerParameters(command=sys.executable, args=args)
        with tempfile.TemporaryFile("w+") as logs:
            async with stdio_client(config, errlog=logs) as pipes:
                async with ClientSession(*pipes) as client:
                    await client.initialize()
                    tools = (await client.list_tools()).tools
                    self.assertEqual({t.name for t in tools}, {"list_transcripts", "search_transcripts"})
                    self.assertTrue(all(t.annotations.readOnlyHint for t in tools))
                    listing = await client.call_tool("list_transcripts", {})
                    self.assertEqual(len(listing.structuredContent["files"]), 2)
                    found = await client.call_tool("search_transcripts", {"query": "light"})
                    hit = found.structuredContent["hits"][0]
                    self.assertEqual(hit["match"]["start_ms"], 2280)
                    self.assertEqual(hit["before"][0]["text"], "Watch the skyline.")
                    bad = await client.call_tool("search_transcripts", {"query": "light", "file": "../secret"})
                    self.assertTrue(bad.isError)
            logs.seek(0)
            self.assertEqual(logs.read(), "")
