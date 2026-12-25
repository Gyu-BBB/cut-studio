"""Read one explicitly selected machine-wide audio bundle without loading it."""

import argparse
from contextlib import ExitStack
import json
import os
import plistlib
import re
import stat
import struct
import sys
from xml.parsers.expat import ExpatError

FORMATS = {"au": ("Components", ".component"), "vst3": ("VST3", ".vst3")}
MAX_PLIST = 256 * 1024
MAX_ARCHES = 16
ARCHITECTURES = {0x01000007: "x86_64", 0x0100000C: "arm64"}
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
ERROR = "Selected bundle does not have a supported local metadata layout."


def _component(text):
    if (type(text) is not str or text in ("", ".", "..") or "/" in text or "\\" in text
            or len(os.fsencode(text)) > 255 or any(ord(c) < 32 or ord(c) == 127 for c in text)):
        raise ValueError(ERROR)
    return text


def _header(fd, offset, length):
    raw = os.pread(fd, 32, offset)
    if length < 32 or len(raw) != 32 or raw[:4] != b"\xcf\xfa\xed\xfe":
        raise ValueError(ERROR)
    cpu, _, kind, commands, command_bytes = struct.unpack_from("<IIIII", raw, 4)
    if cpu not in ARCHITECTURES or kind not in (6, 8) or not 0 < commands <= command_bytes // 8:
        raise ValueError(ERROR)
    if command_bytes > length - 32:
        raise ValueError(ERROR)
    return cpu


def _slices(fd, size, *, match_subtype=False):
    prefix = os.pread(fd, 8, 0)
    if prefix[:4] == b"\xcf\xfa\xed\xfe":
        return [(_header(fd, 0, size), 0, size)]
    if len(prefix) != 8 or prefix[:4] not in (b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf"):
        raise ValueError(ERROR)
    count = struct.unpack_from(">I", prefix, 4)[0]
    entry = struct.Struct(">IIQQII" if prefix[3] == 0xbf else ">IIIII")
    table_end = 8 + entry.size * count
    if not 1 <= count <= MAX_ARCHES or table_end > size:
        raise ValueError(ERROR)
    records = os.pread(fd, table_end - 8, 8)
    if len(records) != table_end - 8:
        raise ValueError(ERROR)
    found, spans, slices = set(), [], []
    for cpu, subtype, offset, length, align, *reserved in entry.iter_unpack(records):
        if (cpu in found or align > 30 or offset % (1 << align)
                or offset < table_end or length < 32 or length > size - offset
                or any(offset < last and offset + length > first for first, last in spans)
                or _header(fd, offset, length) != cpu):
            raise ValueError(ERROR)
        if match_subtype:
            inner = os.pread(fd, 12, offset)
            if len(inner) != 12 or struct.unpack_from("<I", inner, 8)[0] != subtype or any(reserved):
                raise ValueError(ERROR)
        found.add(cpu)
        spans.append((offset, offset + length))
        slices.append((cpu, offset, length))
    return slices


def _architectures(fd, size):
    return sorted(ARCHITECTURES[cpu] for cpu, _, _ in _slices(fd, size))


def _inspect_at(rootfd, kind, name):
    folder, suffix = FORMATS[kind]
    name = _component(name)
    if not name.lower().endswith(suffix):
        raise ValueError(ERROR)
    with ExitStack() as stack:
        def open_at(parent, leaf, flags):
            fd = os.open(leaf, flags, dir_fd=parent)
            stack.callback(os.close, fd)
            return fd

        parent = open_at(rootfd, folder, DIR_FLAGS)
        bundle = open_at(parent, name, DIR_FLAGS)
        content = open_at(bundle, "Contents", DIR_FLAGS)
        manifest = open_at(content, "Info.plist", FILE_FLAGS)
        meta = os.fstat(manifest)
        if not stat.S_ISREG(meta.st_mode) or not 0 < meta.st_size <= MAX_PLIST:
            raise ValueError(ERROR)
        raw = os.pread(manifest, MAX_PLIST + 1, 0)
        if len(raw) != meta.st_size or len(raw) > MAX_PLIST:
            raise ValueError(ERROR)
        # Apple persists both XML and binary property lists; no bundle API invoked.
        data = plistlib.loads(raw)
        if not isinstance(data, dict):
            raise ValueError(ERROR)
        executable = _component(data.get("CFBundleExecutable"))
        def version(key):
            text = data.get(key)
            return text if isinstance(text, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.+_-]{0,63}", text) else None
        directory = open_at(content, "MacOS", DIR_FLAGS)
        binary = open_at(directory, executable, FILE_FLAGS)
        info = os.fstat(binary)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(ERROR)
        return {
            "schema": "cut-studio.local-audio-bundle-metadata.v1",
            "mode": "static-metadata-only", "format": kind, "hosting": "not-tested-or-enabled",
            "bundle": name, "bundleLocation": folder + "/" + name,
            "shortVersion": version("CFBundleShortVersionString"), "buildVersion": version("CFBundleVersion"),
            "mainBinaryBytes": info.st_size, "architectures": _architectures(binary, info.st_size),
        }


def inspect(kind, name):
    if sys.platform != "darwin" or kind not in FORMATS:
        raise ValueError(ERROR)
    with ExitStack() as stack:
        fd = os.open("/", DIR_FLAGS)
        stack.callback(os.close, fd)
        for leaf in ("Library", "Audio", "Plug-Ins"):
            fd = os.open(leaf, DIR_FLAGS, dir_fd=fd)
            stack.callback(os.close, fd)
        return _inspect_at(fd, kind, name)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("format", choices=FORMATS)
    cli.add_argument("installed_bundle_name", help="exact basename in the machine-wide macOS audio bundle directory")
    args = cli.parse_args()
    try:
        result = inspect(args.format, args.installed_bundle_name)
    except (OSError, ValueError, OverflowError, RecursionError, plistlib.InvalidFileException, ExpatError):
        cli.exit(1, ERROR + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
