"""Bounded static ARM64 loader declarations of one approved private VST3 package.

No plug-in load, binary invocation, installed-library scan or host approval.
Only the staged inventory from audio_plugin_selection is eligible. Reuse the
existing conservative Mach-O slice and offline loader path rules, without
invoking lipo/otool on operator content or resolving any external filesystem
path. A matched declaration graph is not runtime/signature verification.
"""
import argparse
from contextlib import contextmanager, ExitStack
import hashlib
import json
import os
from pathlib import Path
import plistlib
import struct
import sys

import audio_plugin_preflight as preflight
import audio_plugin_selection as selection
from offline_runtime_manifest import MAGICS, SYSTEM_PREFIXES, local_path

ARM64 = 0x0100000c
MAX_COMMAND_BYTES = 1024 * 1024
MAX_COMMANDS = 1024
# Mach-O constants and sizes from Apple SDK mach-o/loader.h. Unknown commands
# fail closed; do not assume they have no effect on a loader.
LC_DYLIB = {0xc, 0x80000018, 0x8000001f, 0x20, 0x80000023}
LC_ID_DYLIB = 0xd
LC_RPATH = 0x8000001c
LC_DYLD_ENVIRONMENT = 0x27
LC_LOAD_DYLINKER = 0xe
# These supported non-path declarations are framed, not interpreted as
# executable/segment/signature correctness or proof of dyld behavior.
FIXED_SIZES = {0x2: 24, 0xb: 80, 0x1b: 24, 0x22: 48,
               0x80000022: 48, 0x24: 16, 0x2a: 16}
LINKEDIT = {0x1d, 0x1e, 0x26, 0x29, 0x2b, 0x80000033, 0x80000034}
INVALID = 'AUDIO_STATIC_LOADER_INVALID'
BLOCKERS = frozenset((INVALID, 'AUDIO_STATIC_LOADER_ARM64_REQUIRED',
    'AUDIO_STATIC_LOADER_UNSUPPORTED_COMMAND', 'AUDIO_STATIC_LOADER_HOST_CONTEXT_REQUIRED',
    'AUDIO_STATIC_LOADER_EXTERNAL_DEPENDENCY', 'AUDIO_STATIC_LOADER_UNMATCHED_DEPENDENCY',
    'AUDIO_STATIC_LOADER_UNREACHED_BINARY', 'AUDIO_STATIC_LOADER_CHANGED'))
SCHEMA = 'cut-studio.approved-vst3-static-loader.v1'
# Lexical-only synthetic root; never query it or any declared path.
ROOT = Path('/__cut_studio_bound_plugin__')


class StaticLoaderFault(ValueError):
    """Only fixed redacted refusal codes."""
    def __init__(self, code=INVALID):
        super().__init__(code if code in BLOCKERS else INVALID)


def need(ok, code=INVALID):
    if not ok:
        raise StaticLoaderFault(code)


def _str(raw, offset, minimum):
    need(offset == minimum and offset < len(raw))
    i = raw.find(b'\0', offset)
    need(i > offset and not any(raw[i + 1:]))
    value = raw[offset:i]
    # Narrow ASCII paths avoid ambiguous filesystem normalization.
    need(len(value) <= 1024 and all(32 <= x < 127 for x in value))
    return value.decode('ascii')


def declarations(fd, size):
    """Read only a bounded ARM64 slice header and load-command table."""
    try:
        slices = preflight._slices(fd, size, match_subtype=True)
    except (ValueError, OSError, struct.error):
        raise StaticLoaderFault() from None
    arm = [(offset, length) for cpu, offset, length in slices if cpu == ARM64]
    need(len(arm) == 1, 'AUDIO_STATIC_LOADER_ARM64_REQUIRED')
    offset, length = arm[0]
    head = os.pread(fd, 32, offset)
    need(len(head) == 32)
    _, _, subtype, kind, count, size_commands, _, _ = struct.unpack('<IIIIIIII', head)
    # Exactly generic arm64, not arm64e or other capability variants.
    need(subtype == 0, 'AUDIO_STATIC_LOADER_ARM64_REQUIRED')
    need(1 <= count <= MAX_COMMANDS and count * 8 <= size_commands <= min(MAX_COMMAND_BYTES, length - 32))
    table = os.pread(fd, size_commands, offset + 32)
    need(len(table) == size_commands)
    at = 0; deps = []; ids = []
    for _ in range(count):
        need(at + 8 <= len(table))
        cmd, n = struct.unpack_from('<II', table, at)
        need(n >= 8 and n % 8 == 0 and n <= len(table) - at)
        raw = table[at:at+n]
        at += n
        if cmd in LC_DYLIB or cmd == LC_ID_DYLIB:
            need(n >= 24)
            nameoff, marker = struct.unpack_from('<II', raw, 8)
            # Do not interpret macOS 15 alternate dylib_use_command flags.
            need(marker != 0x1a741800 and nameoff == 24, 'AUDIO_STATIC_LOADER_UNSUPPORTED_COMMAND')
            name = _str(raw, nameoff, 24)
            need('\\' not in name)
            (ids if cmd == LC_ID_DYLIB else deps).append(name)
        elif cmd in (LC_RPATH, LC_LOAD_DYLINKER):
            raise StaticLoaderFault('AUDIO_STATIC_LOADER_HOST_CONTEXT_REQUIRED')
        elif cmd == LC_DYLD_ENVIRONMENT:
            raise StaticLoaderFault('AUDIO_STATIC_LOADER_UNSUPPORTED_COMMAND')
        elif cmd == 0x19:  # LC_SEGMENT_64, section_64
            need(n >= 72 and n == 72 + 80 * struct.unpack_from('<I', raw, 64)[0])
            fileoff, filesize = struct.unpack_from('<QQ', raw, 40)
            need(fileoff <= length and filesize <= length - fileoff)
        elif cmd == 0x32:  # LC_BUILD_VERSION, build_tool_version
            need(n >= 24 and n == 24 + 8 * struct.unpack_from('<I', raw, 20)[0])
            need(struct.unpack_from('<I', raw, 8)[0] == 1, 'AUDIO_STATIC_LOADER_ARM64_REQUIRED')
        elif cmd in FIXED_SIZES:
            need(n == FIXED_SIZES[cmd])
        elif cmd in LINKEDIT:
            need(n == 16)
            dataoffset, datalen = struct.unpack_from('<II', raw, 8)
            need(dataoffset <= length and datalen <= length - dataoffset)
        else:
            raise StaticLoaderFault('AUDIO_STATIC_LOADER_UNSUPPORTED_COMMAND')
    need(at == len(table) and len(ids) <= 1 and len(set(deps)) == len(deps))
    # Retain the offline verifier's rule: no unsupported absolute install ID.
    if ids:
        need(ids[0].startswith(('@loader_path/', '@rpath/')),
             'AUDIO_STATIC_LOADER_HOST_CONTEXT_REQUIRED')
    need(kind == 6 and len(ids) == 1 or kind == 8 and not ids)
    return kind, tuple(deps)


def _resolve(loader, dependency, known, directories):
    """Reuse the offline verifier's lexical @loader_path and system-root rules."""
    if dependency.startswith('/'):
        need(dependency == os.path.normpath(dependency)
             and any(dependency.startswith(p) for p in SYSTEM_PREFIXES),
             'AUDIO_STATIC_LOADER_EXTERNAL_DEPENDENCY')
        return None  # declaration to an allowed system root, not inspected
    if not dependency.startswith('@loader_path/'):
        raise StaticLoaderFault('AUDIO_STATIC_LOADER_HOST_CONTEXT_REQUIRED')
    try:
        path = local_path(dependency, ROOT / loader, ROOT / 'unused-host')
    except ValueError:
        raise StaticLoaderFault('AUDIO_STATIC_LOADER_EXTERNAL_DEPENDENCY') from None
    # A normalized endpoint alone is insufficient: the real loader must
    # traverse every raw intermediate component, and cannot leave the
    # selected package then reenter it. All directory evidence comes from the
    # same approved inventory, never a filesystem lookup of the dependency.
    parts = loader.split('/')[:-1]
    need(all('/'.join(parts[:i]) in directories for i in range(len(parts) + 1)),
         'AUDIO_STATIC_LOADER_UNMATCHED_DEPENDENCY')
    raw = dependency[len('@loader_path/'):].split('/')
    for i, part in enumerate(raw):
        need(bool(part), 'AUDIO_STATIC_LOADER_EXTERNAL_DEPENDENCY')
        if part == '..':
            need(bool(parts), 'AUDIO_STATIC_LOADER_EXTERNAL_DEPENDENCY')
            parts.pop()
        elif part != '.':
            parts.append(part)
        if i < len(raw) - 1:
            need('/'.join(parts) in directories, 'AUDIO_STATIC_LOADER_UNMATCHED_DEPENDENCY')
    dest = '/'.join(parts)
    need(path.is_relative_to(ROOT) and path == ROOT / dest,
         'AUDIO_STATIC_LOADER_EXTERNAL_DEPENDENCY')
    need(dest in known, 'AUDIO_STATIC_LOADER_UNMATCHED_DEPENDENCY')
    return dest


def graph(main, binaries, directories):
    """Pure declared closure of all pinned binary inventory members."""
    need(main in binaries and len(binaries) > 0 and '' in directories)
    visited = set(); active = set(); edges = set(); system = set()
    def visit(name):
        if name in active:
            raise StaticLoaderFault('AUDIO_STATIC_LOADER_HOST_CONTEXT_REQUIRED')
        if name in visited:
            return
        active.add(name)
        kind, deps = binaries[name]
        need(name == main or kind == 6, 'AUDIO_STATIC_LOADER_UNMATCHED_DEPENDENCY')
        for dep in deps:
            dest = _resolve(name, dep, binaries, directories)
            if dest is None:
                system.add((name, dep))
            else:
                edges.add((name, dest)); visit(dest)
        active.remove(name); visited.add(name)
    visit(main)
    need(visited == set(binaries), 'AUDIO_STATIC_LOADER_UNREACHED_BINARY')
    return {'declaredMachOBinaries': len(visited), 'bundleLocalLoadEdges': len(edges),
            'allowedSystemLoadDeclarations': len(system)}


@contextmanager
def checked_file(bundlefd, name, stamps):
    # Descriptor-relative same package only. Every directory and file stamp
    # must reproduce the exact first selected inventory, with no symlinks.
    parts = name.split('/')
    with ExitStack() as stack:
        fd = bundlefd
        need(selection.stamp(os.fstat(fd)) == stamps[''], 'AUDIO_STATIC_LOADER_CHANGED')
        for i, part in enumerate(parts):
            preflight._component(part)
            flags = preflight.FILE_FLAGS if i == len(parts) - 1 else preflight.DIR_FLAGS
            fd = os.open(part, flags, dir_fd=fd); stack.callback(os.close, fd)
            key = '/'.join(parts[:i+1])
            need(selection.stamp(os.fstat(fd)) == stamps[key], 'AUDIO_STATIC_LOADER_CHANGED')
        yield fd
        need(selection.stamp(os.fstat(fd)) == stamps[name], 'AUDIO_STATIC_LOADER_CHANGED')


def audit_selected(bundlefd, records, stamps, kind):
    """Internal only: called after matching exact private inventory SHA."""
    need(kind == 'vst3')
    files = {r['path']: r for r in records if r['kind'] == 'file'}
    name = 'Contents/Info.plist'
    need(name in files)
    with checked_file(bundlefd, name, stamps) as fd:
        size = files[name]['bytes']
        need(0 < size <= preflight.MAX_PLIST)
        raw = os.pread(fd, size, 0)
        need(len(raw) == size and hashlib.sha256(raw).hexdigest() == files[name]['sha256'],
             'AUDIO_STATIC_LOADER_CHANGED')
        meta = plistlib.loads(raw)
        need(type(meta) is dict)
        main = 'Contents/MacOS/' + preflight._component(meta.get('CFBundleExecutable'))
    need(main in files)
    binaries = {}
    for path, record in files.items():
        with checked_file(bundlefd, path, stamps) as fd:
            if os.pread(fd, 4, 0) not in MAGICS:
                continue
            # Recheck complete bytes for each binary parsed, not just its
            # headers. Existing inventory caps still bound total package I/O.
            need(selection.digest_bytes(fd, os.fstat(fd)) == record['sha256'],
                 'AUDIO_STATIC_LOADER_CHANGED')
            binaries[path] = declarations(fd, record['bytes'])
    directories = {r['path'] for r in records if r['kind'] == 'dir'}
    stats = graph(main, binaries, directories)
    return {'schema': SCHEMA, **stats, 'declaredArm64DependencyClosureMatched': True,
            'runtimeDependenciesVerified': False, 'dynamicLoadingVerified': False,
            'hostContextVerified': False, 'signatureVerified': False, 'workerExecuted': False,
            'hostingEnabled': False, 'projectWritten': False}


def main(argv=None):
    """Local opt-in command over the existing explicitly staged VST3 selection."""
    from mcp_approved_audio_plugin_selection import ApprovedAudioPluginSelectionStore
    from mcp_read_store import ReadFault
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('data_root')
    cli.add_argument('approval_id')
    cli.add_argument('bundle_name')
    cli.add_argument('expected_inventory_sha256')
    a = cli.parse_args(argv)
    store = None
    try:
        store = ApprovedAudioPluginSelectionStore(a.data_root,
            (a.approval_id, 'vst3', a.bundle_name, a.expected_inventory_sha256))
        result = store.assess_static_loader(a.approval_id)
    except (ReadFault, StaticLoaderFault, OSError, ValueError, TypeError, UnicodeError, OverflowError, RecursionError) as e:
        safe = BLOCKERS | {'INVALID_AUDIO_PLUGIN_SELECTION_APPROVAL', 'AUDIO_PLUGIN_SELECTION_NOT_APPROVED',
            'AUDIO_PLUGIN_SELECTION_INVALID_OR_CHANGED', 'AUDIO_PLUGIN_SELECTION_ROOT_NOT_PRIVATE',
            'PROJECT_ROOT_UNAVAILABLE'}
        print(json.dumps({'schema': SCHEMA, 'status': 'refused',
              'reasonCode': str(e) if str(e) in safe else INVALID,
              'runtimeDependenciesVerified': False, 'workerExecuted': False,
              'hostingEnabled': False, 'projectWritten': False}))
        return 2
    finally:
        if store is not None: store.close()
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
