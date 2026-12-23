"""Explicit local Apple Silicon dependency audit; never installs or redistributes."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

import media_toolchain

LINK = re.compile(r'^\s+(.+) \(compatibility version [^)]+\)$')
SYSTEM_PREFIXES = ('/System/Library/', '/usr/lib/')


def run(args):
    env = {k:v for k,v in os.environ.items() if not k.startswith(('DYLD_', 'PYTHON'))}
    env.update(PATH='/usr/bin:/bin', LC_ALL='C')
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, timeout=10, env=env, check=False)
    if result.returncode:
        raise ValueError('Dependency inspection command failed.')
    return result.stdout


def direct_link_counts(listing):
    """Classify declarations only; do not resolve or claim transitive closure."""
    lines = listing.splitlines()
    if not lines or not lines[0].endswith(':'):
        raise ValueError('Unrecognized Mach-O dependency listing.')
    counts = dict(system=0, absolute_external=0, relative_loader=0, other=0)
    for line in lines[1:]:
        match = LINK.fullmatch(line)
        if not match:
            raise ValueError('Unrecognized Mach-O load declaration.')
        path = match.group(1)
        if path.startswith(SYSTEM_PREFIXES):
            counts['system'] += 1
        elif path.startswith('/'):
            counts['absolute_external'] += 1
        elif path.startswith(('@loader_path/', '@executable_path/', '@rpath/')):
            counts['relative_loader'] += 1
        else:
            counts['other'] += 1
    return counts


def inspect(path, name, runner=run):
    archs = runner(['/usr/bin/lipo','-archs',path]).strip().split()
    if not archs or any(a not in {'arm64','arm64e','x86_64'} for a in archs):
        raise ValueError('Unrecognized binary architecture.')
    result = {'architectures':sorted(set(archs)), 'arm64': 'arm64' in archs}
    if not result['arm64']:
        return result
    result['direct_links'] = direct_link_counts(runner(['/usr/bin/otool','-arch','arm64','-L',path]))
    if name in {'ffmpeg','ffprobe'}:
        lines = runner([path,'-version']).splitlines()
        if not lines or not lines[0].startswith(name+' version '):
            raise ValueError('Unexpected media tool version response.')
        result['version'] = lines[0].split()[2]
        configs = [line.removeprefix('configuration: ') for line in lines if line.startswith('configuration: ')]
        if len(configs) != 1:
            raise ValueError('Media tool build configuration missing.')
        flags = shlex.split(configs[0])
        result['build_flags'] = {key: '--enable-'+key in flags for key in ('gpl','version3','nonfree','shared')}
    return result


def audit(directory, runner=run, python=None):
    pair = media_toolchain.pair(directory)
    # Avoid triggering the macOS CLT installer stub. The owner needs existing
    # developer inspection tools; these are not part of the source package.
    if not runner(['/usr/bin/xcode-select','-p']).strip():
        raise ValueError('Existing Apple developer inspection tools required.')
    tools = {}
    blockers = []
    for name, path in [('python',str(Path(python or sys.executable).resolve(strict=True))),
                       ('ffmpeg',pair[0]),('ffprobe',pair[1])]:
        info = inspect(path,name,runner)
        tools[name] = info
        if not info['arm64']:
            blockers.append(name+':arm64_missing')
            continue
        links = info['direct_links']
        for key in ('absolute_external','relative_loader','other'):
            if links[key]:
                blockers.append(name+':'+key)
        if info.get('build_flags',{}).get('nonfree'):
            blockers.append(name+':nonfree_build')
    if all('version' in tools[name] for name in ('ffmpeg','ffprobe')) and tools['ffmpeg']['version'] != tools['ffprobe']['version']:
        blockers.append('media_pair:version_mismatch')
    return {'format':'cut-studio-offline-dependency-audit-v1','tools':tools,
            'direct_distribution_blockers':blockers,
            'independent_runtime_verified':False,
            'redistribution_rights_verified':False,
            'transitive_closure_verified':False,
            'status':'known_blockers' if blockers else 'requires_independent_validation'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('media_directory',help='Existing trusted absolute directory containing ffmpeg and ffprobe')
    args=parser.parse_args()
    try:
        report = audit(args.media_directory)
    except (OSError,ValueError,subprocess.SubprocessError):
        print(json.dumps({'status':'inspection_failed','independent_runtime_verified':False,
                          'redistribution_rights_verified':False,'transitive_closure_verified':False}))
        return 2
    print(json.dumps(report,indent=2))
    return 1 if report['direct_distribution_blockers'] else 0


if __name__=='__main__':
    sys.exit(main())
