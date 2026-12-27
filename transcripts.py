"""Bounded, startup-only snapshot of plain UTF-8 subtitles on a POSIX filesystem."""
import html
import os
import re
import stat
import unicodedata
from pathlib import Path

MAX_FILE = 2 * 1024 * 1024
MAX_TOTAL = 8 * 1024 * 1024
MAX_CUES = 20000
STAMP = r"(?:[0-9]{2,4}:)?[0-5][0-9]:[0-5][0-9][.,][0-9]{3}"
TIMING = re.compile(rf"({STAMP})[ \t]+-->[ \t]+({STAMP})(?:[ \t]+.*)?")
TAGS = re.compile(r"</?(?:b|i|u|ruby|rt|c|v|lang)(?:[ .][^<>]*)?>|<" + STAMP + ">")


def key(text):
    return unicodedata.normalize("NFC", " ".join(text.split())).casefold()


def stamp(value):
    value = value.replace(",", ".")
    if value.count(":") == 1:
        value = "00:" + value
    hours, minutes, seconds = value.split(":")
    ms = (int(hours) * 3600 + int(minutes) * 60) * 1000 + int(seconds.replace(".", ""))
    return value, ms


def parse(data, vtt):
    text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    if "\0" in text:
        raise ValueError
    blocks = re.split(r"\n(?:[ \t]*\n)+", text.strip())
    if vtt:
        header = blocks.pop(0)
        if not re.match(r"^WEBVTT(?:[ \t\n]|$)", header) or "-->" in header:
            raise ValueError
    cues = []
    for block in blocks:
        lines = block.split("\n")
        if vtt and (lines[0] in ("STYLE", "REGION") or re.match(r"^NOTE(?:[ \t]|$)", lines[0])):
            continue
        i = 0 if "-->" in lines[0] else 1
        match = TIMING.fullmatch(lines[i].strip()) if i < len(lines) else None
        if not match:
            raise ValueError
        start, start_ms = stamp(match[1])
        end, end_ms = stamp(match[2])
        raw = " ".join(lines[i + 1:])
        plain = " ".join(html.unescape(TAGS.sub("", raw)).split())
        if start_ms >= end_ms or not plain or len(plain) > 600 or "-->" in raw:
            raise ValueError
        cues.append(dict(cue=len(cues) + 1, start=start, end=end, start_ms=start_ms,
                         end_ms=end_ms, text=plain))
        if len(cues) > MAX_CUES:
            raise ValueError
    if not cues:
        raise ValueError
    return cues


def open_folder(folder):
    root = Path(folder)
    if os.name != "posix" or root.anchor != "/" or ".." in root.parts:
        raise ValueError
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        for part in root.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def read_file(fd, name):
    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_FILE:
        raise ValueError
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags, dir_fd=fd), "rb") as stream:
        current = os.fstat(stream.fileno())
        if not os.path.samestat(info, current) or current.st_nlink != 1:
            raise ValueError
        data = stream.read(MAX_FILE + 1)
        if len(data) > MAX_FILE:
            raise ValueError
        return data


class Library:
    def __init__(self, folder):
        self.files = {}
        self.skipped = 0
        total = count = 0
        fd = open_folder(folder)
        try:
            names = []
            with os.scandir(fd) as entries:
                for entry in entries:
                    if not entry.name.startswith(".") and entry.name.lower().endswith((".srt", ".vtt")):
                        names.append(entry.name)
                        if len(names) > 200:
                            raise ValueError
            for name in sorted(names):
                try:
                    if not name.isprintable() or "\\" in name:
                        raise ValueError
                    data = read_file(fd, name)
                except (ValueError, OSError):
                    self.skipped += 1
                    continue
                total += len(data)
                if total > MAX_TOTAL:
                    raise ValueError
                try:
                    cues = parse(data, name.lower().endswith(".vtt"))
                except ValueError:
                    self.skipped += 1
                    continue
                count += len(cues)
                if count > MAX_CUES:
                    raise ValueError
                self.files[name] = cues
        finally:
            os.close(fd)

    def listing(self):
        return dict(files=[dict(file=name, cues=len(cues)) for name, cues in self.files.items()],
                    skipped=self.skipped)

    def search(self, query, file=None, context=1, limit=5, offset=0):
        if not 1 <= len(query) <= 120 or not key(query):
            raise ValueError("Enter a phrase up to 120 characters.")
        if not 0 <= context <= 2 or not 1 <= limit <= 10 or not 0 <= offset <= MAX_CUES:
            raise ValueError("Use context 0–2, limit 1–10 and offset 0–20000.")
        if file is not None and file not in self.files:
            raise ValueError("Choose an exact file from list_transcripts.")
        hits = []
        needle = key(query)
        seen = 0
        for name, cues in self.files.items():
            if file is not None and file != name:
                continue
            for i, cue in enumerate(cues):
                if needle not in key(cue["text"]):
                    continue
                if seen >= offset:
                    if len(hits) == limit:
                        return dict(hits=hits, next_offset=seen)
                    hits.append(dict(file=name, match=cue, before=cues[max(0, i-context):i],
                                     after=cues[i+1:i+1+context]))
                seen += 1
        return dict(hits=hits, next_offset=None)
