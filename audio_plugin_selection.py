"""Read-only, bounded selected AU/VST3 package pin and stale-choice check.

No plug-in load, signature decision, installation, activation, or execution.
The receipt describes regular-file bytes, relative topology and permission
bits at inspection time; it is neither an authorization nor a runtime trust
decision. Only an explicit machine-wide basename is accepted.
"""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
import plistlib
import re
import stat
import sys
from xml.parsers.expat import ExpatError

import audio_plugin_preflight as preflight

MAX_ENTRIES = 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_DEPTH = 12
SHA = re.compile(r"[0-9a-f]{64}\Z")
SCHEMA = "cut-studio.local-audio-bundle-selection.v1"
ERROR = "Selected bundle has an unsupported or changed inventory."


def need(ok):
    if not ok:
        raise ValueError(ERROR)


def stamp(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def digest_bytes(fd, info):
    digest = hashlib.sha256()
    count = 0
    while count < info.st_size:
        raw = os.read(fd, min(256 * 1024, info.st_size - count))
        need(bool(raw))
        count += len(raw)
        digest.update(raw)
    need(os.read(fd, 1) == b"" and stamp(os.fstat(fd)) == stamp(info))
    return digest.hexdigest()


def inventory(bundlefd, expected=None, *, private=False):
    """Walk descriptor-relative entries, rejecting links, special files and races.

    The optional second pass checks stat identities without rereading large
    bodies, after the static metadata inspection. This is not a cryptographic
    guarantee against a concurrent adversary or an atomic snapshot.
    """
    records, stamps = [], {}
    total = files = 0

    def ownership(info):
        if private:
            need(info.st_uid == os.geteuid() and not stat.S_IMODE(info.st_mode) & 0o022)

    def walk(folderfd, relative, depth):
        nonlocal total, files
        need(depth <= MAX_DEPTH)
        folder_before = os.fstat(folderfd)
        ownership(folder_before)
        need(stat.S_ISDIR(folder_before.st_mode))
        stamps[relative] = stamp(folder_before)
        records.append({"path": relative, "kind": "dir", "mode": stat.S_IMODE(folder_before.st_mode)})
        with os.scandir(folderfd) as entries:
            names = []
            for entry in entries:
                need(len(names) + len(stamps) < MAX_ENTRIES)
                names.append(preflight._component(entry.name))
        for name in sorted(names):
            need(len(stamps) < MAX_ENTRIES)
            key = relative + "/" + name if relative else name
            leaf_before = os.stat(name, dir_fd=folderfd, follow_symlinks=False)
            ownership(leaf_before)
            if stat.S_ISDIR(leaf_before.st_mode):
                fd = os.open(name, preflight.DIR_FLAGS, dir_fd=folderfd)
                try:
                    need(stamp(os.fstat(fd)) == stamp(leaf_before))
                    walk(fd, key, depth + 1)
                finally:
                    os.close(fd)
            else:
                need(stat.S_ISREG(leaf_before.st_mode) and leaf_before.st_nlink == 1)
                total += leaf_before.st_size
                files += 1
                need(total <= MAX_TOTAL_BYTES)
                fd = os.open(name, preflight.FILE_FLAGS, dir_fd=folderfd)
                try:
                    need(stamp(os.fstat(fd)) == stamp(leaf_before))
                    stamps[key] = stamp(leaf_before)
                    if expected is None:
                        records.append({"path": key, "kind": "file", "mode": stat.S_IMODE(leaf_before.st_mode),
                                        "bytes": leaf_before.st_size, "sha256": digest_bytes(fd, leaf_before)})
                    else:
                        need(stamps[key] == expected.get(key))
                    need(stamp(os.fstat(fd)) == stamp(leaf_before))
                finally:
                    os.close(fd)
            need(stamp(os.stat(name, dir_fd=folderfd, follow_symlinks=False)) == stamp(leaf_before))
        need(stamp(os.fstat(folderfd)) == stamp(folder_before))

    walk(bundlefd, "", 0)
    if expected is not None:
        need(stamps == expected)
    return records, stamps, files, total


def prepare_at(rootfd, kind, name, expected=None, *, private=False, static_loader=False):
    need(type(kind) is str and kind in preflight.FORMATS and (expected is None or type(expected) is str and SHA.fullmatch(expected)))
    need(type(static_loader) is bool and (not static_loader or private is True and expected is not None and kind == "vst3"))
    folder, suffix = preflight.FORMATS[kind]
    name = preflight._component(name)
    need(name.lower().endswith(suffix))
    parent = os.open(folder, preflight.DIR_FLAGS, dir_fd=rootfd)
    try:
        bundle = os.open(name, preflight.DIR_FLAGS, dir_fd=parent)
        try:
            before = stamp(os.fstat(bundle))
            records, stamps, files, total = inventory(bundle, private=private)
            # Reuse the bounded native metadata/architecture parser. Confirm its
            # lookup remained on the same selected package and that no inventory
            # entry changed during the two inspections.
            metadata = preflight._inspect_at(rootfd, kind, name)
            need(stamp(os.stat(name, dir_fd=parent, follow_symlinks=False)) == before)
            need(stamp(os.stat(folder, dir_fd=rootfd, follow_symlinks=False)) == stamp(os.fstat(parent)))
            contents = hashlib.sha256(canonical({"schema": SCHEMA, "format": kind,
                                                "bundle": name, "entries": records})).hexdigest()
            loader_report = None
            if static_loader:
                # Never dispatch additional loader reads before the exact
                # prior operator-approved private package inventory matches.
                need(expected == contents)
                from audio_plugin_static_loader import audit_selected
                loader_report = audit_selected(bundle, records, stamps, kind)
            inventory(bundle, stamps, private=private)
            need(stamp(os.stat(name, dir_fd=parent, follow_symlinks=False)) == before)
            need(stamp(os.stat(folder, dir_fd=rootfd, follow_symlinks=False)) == stamp(os.fstat(parent)))
        finally:
            os.close(bundle)
    finally:
        os.close(parent)
    return {
        "schema": SCHEMA, "mode": "static-selection-only", "format": kind,
        "bundle": name, "bundleLocation": metadata["bundleLocation"],
        "inventorySHA256": contents, "fileCount": files, "totalFileBytes": total,
        "shortVersion": metadata["shortVersion"], "buildVersion": metadata["buildVersion"],
        "architectures": metadata["architectures"],
        "arm64HeaderPresent": "arm64" in metadata["architectures"],
        "state": "prepared" if expected is None else "matched" if expected == contents else "changed",
        "hosting": "not-tested-or-enabled", "workerExecuted": False, "signatureVerified": False,
        "runtimeDependenciesVerified": False, "extendedAttributesIncluded": False,
        **({"staticLoader": loader_report} if static_loader else {}),
    }


def prepare(kind, name, expected=None):
    need(sys.platform == "darwin")
    with ExitStack() as stack:
        fd = os.open("/", preflight.DIR_FLAGS)
        stack.callback(os.close, fd)
        for leaf in ("Library", "Audio", "Plug-Ins"):
            fd = os.open(leaf, preflight.DIR_FLAGS, dir_fd=fd)
            stack.callback(os.close, fd)
        return prepare_at(fd, kind, name, expected)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("format", choices=preflight.FORMATS)
    cli.add_argument("installed_bundle_name", help="exact basename in machine-wide macOS audio bundle directory")
    cli.add_argument("--expect", help="previous inventory SHA-256, report changed if different")
    args = cli.parse_args(argv)
    try:
        result = prepare(args.format, args.installed_bundle_name, args.expect)
    except (OSError, ValueError, OverflowError, RecursionError, plistlib.InvalidFileException, ExpatError):
        print(json.dumps({"schema": SCHEMA, "state": "refused", "hosting": "not-tested-or-enabled",
                          "workerExecuted": False}))
        return 2
    print(json.dumps(result, indent=2))
    return 1 if result["state"] == "changed" else 0


if __name__ == "__main__":
    sys.exit(main())
