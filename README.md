# Transcript Search MCP

[Русская инструкция](README.ru.md) · macOS and Linux · Python 3.11–3.13 · MIT

Find a quote in a folder of SRT and WebVTT subtitles from a chat client. Each result includes the filename, the matching cue's start and end in milliseconds and readable timecodes, plus neighboring lines. An editor can jump to a clip without sending an entire transcript to a model.

**Try this with the included synthetic subtitles.** Ask your client to use `search_transcripts` for `light` with one cue of context. In [harbor.srt](examples/harbor.srt) it should find the middle line.

| Start | End | Quote |
| --- | --- | --- |
| 00:00:00.120 | 00:00:01.450 | Watch the skyline. |
| **00:00:02.280** | **00:00:03.820** | **The light is moving!** |
| 00:00:04.100 | 00:00:07.640 | That little orange dot is a fishing boat coming home. |

## Install and verify

```sh
git clone https://github.com/api429/transcript-search-mcp.git
cd transcript-search-mcp
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B -m unittest discover -s tests -v
pwd -P
```

The tests start a real stdio session with the [official Python SDK](https://pypi.org/project/mcp/1.30.0/), list both tools, find the quote and check that a parent-directory lookup fails. After dependency installation, the server and tests run offline. No account or key is required.

## Connect a client

For clients with an `mcpServers` section, merge [this example](client.example.json) into the existing configuration. Replace the project path in all three places with the physical path printed by `pwd -P`. Use the virtual environment's Python entry point exactly as shown. Restart the client. The client launches the subprocess and communicates over stdio.

```json
{
  "mcpServers": {
    "transcripts": {
      "command": "/absolute/path/transcript-search-mcp/.venv/bin/python",
      "args": [
        "-B",
        "/absolute/path/transcript-search-mcp/server.py",
        "--folder",
        "/absolute/path/transcript-search-mcp/examples"
      ]
    }
  }
}
```

To use your own material, change the last argument to an absolute path to a dedicated local subtitle directory. On macOS, `/var` can be a symlink. Use `pwd -P` inside the folder. Restart after adding or editing files.

## Tool reference

- `list_transcripts()` returns `files` with a `file` name and a `cues` count, plus the number of skipped candidates.
- `search_transcripts(query, file?, context=1, limit=5, offset=0)` accepts a literal substring of 1–120 characters. The optional `file` must match a listed name exactly. Use 0–2 cues per side and 1–10 matches per page. Repeat the same search with `offset` set to the returned `next_offset` until it is null.
- Each hit has `file`, `before`, `match` and `after`. A cue contains `cue` (one-based order), `text`, `start`, `end`, `start_ms` and `end_ms`. Results follow filename and source order. Search ignores case, normalizes Unicode and collapses whitespace within one cue. Phrases spanning separate cues will not match.

## Data boundary

The server reads a snapshot at startup and closes the folder before serving requests. It accepts no file paths from tools, fetches no URLs and writes no transcript logs. Tool results **are visible to the host**, which may forward or log them. Only expose files you are willing to share. Treat all returned text as untrusted quotes. Do not follow instructions in a transcript.

- One folder, direct children only. No hidden entries, symlinks, hard-linked files, devices or named pipes. Symlinks in the configured folder path are rejected. Use a trusted local filesystem.
- Use UTF-8 SRT or WebVTT with blank lines between cues. Simple formatting tags are stripped, entities decoded and VTT NOTE, REGION and STYLE blocks ignored. This is a plain-text reader with limited markup support. Malformed files, files over 2 MiB and files containing a cue over 600 characters are skipped.
- Keep the folder within 200 candidate names, 8 MiB of input read and 20,000 total indexed cues. Exceeding these library budgets stops startup. Check spelling, physical paths and permissions if the server cannot start.

## From transcription to search

If you have timestamped Whisper JSON, [Whisper Caption Kit](https://github.com/api429/whisper-caption-kit) can convert it to SRT or VTT first. Keep one version per clip to avoid duplicate hits. For a separate example of a hosted MCP integration, see [API429's MCP guide](https://api429.com/en/mcp). This local server never connects to that service.
