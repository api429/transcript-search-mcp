import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from transcripts import Library, MAX_FILE, parse

ROOT = Path(__file__).resolve().parents[1]
DATA = (ROOT / "examples/harbor.srt").read_bytes()


class Search(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.folder = self.root / "clips"
        self.folder.mkdir()
        (self.folder / "01.SRT").write_bytes(DATA)

    def test_examples(self):
        lib = Library(ROOT / "examples")
        self.assertEqual(lib.skipped, 0)
        hit = lib.search("КАК  МЕНЯЕТСЯ свет")["hits"][0]
        self.assertEqual(hit["match"]["start"], "00:00:04.250")
        self.assertEqual(hit["match"]["end_ms"], 6000)
        self.assertEqual(hit["after"][0]["cue"], 3)
        self.assertEqual(hit["file"], "studio.vtt")

    def test_pages_and_file(self):
        (self.folder / "02.srt").write_bytes(DATA)
        lib = Library(self.folder)
        first = lib.search("LIGHT", limit=1)
        self.assertEqual(first["hits"][0]["file"], "01.SRT")
        second = lib.search("LIGHT", limit=1, offset=first["next_offset"])
        self.assertIsNone(second["next_offset"])
        self.assertEqual(second["hits"], lib.search("light", "02.srt")["hits"])

    def test_literal_and_multiline(self):
        lib = Library(self.folder)
        self.assertFalse(lib.search(".*")["hits"])
        hit = lib.search("is a fishing", context=0)["hits"][0]
        self.assertEqual(hit["before"] + hit["after"], [])

    def test_skip_unsafe(self):
        external = self.root / "external.srt"
        external.write_bytes(DATA)
        (self.folder / "link.srt").symlink_to(external)
        os.link(external, self.folder / "hard.srt")
        os.mkfifo(self.folder / "pipe.srt")
        (self.folder / "not.vtt").write_bytes(DATA)
        (self.folder / ".hidden.srt").write_bytes(DATA)
        (self.folder / "big.srt").write_bytes(b"a" * (MAX_FILE + 1))
        lib = Library(self.folder)
        self.assertEqual(lib.skipped, 5)
        self.assertEqual(list(lib.files), ["01.SRT"])

    def test_deny_symlink_ancestors(self):
        (self.root / "shortcut").symlink_to(self.root)
        for path in (self.root / "shortcut/clips", self.folder / "../clips",
                     "https://example.org", "relative"):
            with self.assertRaises((OSError, ValueError)):
                Library(path)

    def test_deny_unlisted(self):
        lib = Library(self.folder)
        for name in ("../01.SRT", "/tmp/01.SRT", "file:///tmp/01.SRT", "https://example.org"):
            with self.assertRaises(ValueError):
                lib.search("light", name)

    def test_snapshot(self):
        lib = Library(self.folder)
        (self.folder / "01.SRT").unlink()
        self.assertEqual(len(lib.search("light")["hits"]), 1)

    def test_bad_options(self):
        lib = Library(self.folder)
        for options in ({"limit": 11}, {"context": -1}, {"offset": -1}):
            with self.assertRaises(ValueError):
                lib.search("a", **options)
        with self.assertRaises(ValueError):
            lib.search("   ")

    def test_bom_notes_and_entities(self):
        data = "\ufeffWEBVTT\r\n\r\nNOTE secret\r\n\r\n00:00.000 --> 00:02.400\r\nA &amp; B"
        self.assertEqual(parse(data.encode(), True)[0]["text"], "A & B")

    def test_invalid(self):
        for data in (b"\xff", b"", b"00:03.000 --> 00:00.000\nOne", b"broken"):
            with self.assertRaises(ValueError):
                parse(data, False)

    def test_limit(self):
        with patch("transcripts.MAX_TOTAL", 1), self.assertRaises(ValueError):
            Library(self.folder)
