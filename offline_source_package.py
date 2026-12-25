"""Local source-only offline deployment. This does not bundle/install any runtime."""
from __future__ import annotations

import argparse
import hashlib
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import unicodedata
import zipfile
from urllib.parse import urlsplit

LEGACY_FORMAT='cut-studio-offline-source-v1'
FORMAT='cut-studio-offline-source-v2'
MANIFEST='OFFLINE_SOURCE_MANIFEST.json'
LAUNCHER='컷 스튜디오 열기.command'
README='OFFLINE_START.md'
MAX_FILE=2*1024**2
MAX_TOTAL=24*1024**2
MAX_ENTRIES=600
CORE={'VERSION',LAUNCHER,'server.py','media_toolchain.py','parallel_launcher.py','static/index.html',README}
# Only known app-owned helper sources; never an installed worker, receipt,
# external plug-in bundle, compiler, or Adobe extension. Keep future data-only
# MCP adapters paired with their Python entry points.
NATIVE_SOURCES={
    'native/tone_copy.c','native/apple_offline_eq_worker.swift',
    'native/apple_offline_highpass_worker.swift',
    'native/apple_offline_dynamics_worker.swift','native/frei0r_invert_worker.py',
}
NATIVE_ENTRYPOINTS={'native_tone.py','apple_eq_local.py','apple_au_seatbelt.py',
                    'frei0r_local.py','frei0r_seatbelt.py'}
NATIVE_ADAPTERS={
    'mcp_approved_abr_layout.py':'native/abr-layout.cjs',
    'mcp_approved_atn_posterize.py':'native/atn-posterize-inspect.cjs',
    'mcp_approved_premiere_preset.py':'native/premiere-preset-diagnostic.cjs',
    'mcp_command_catalog.py':'native/command-catalog.cjs',
    'mcp_brush_pressure.py':'native/brush-pressure.cjs',
    'mcp_shortcut_route.py':'native/shortcut-route.cjs',
    'mcp_dirty_guard.py':'native/dirty-guard.cjs',
    'mcp_shortcut_profile.py':'native/shortcut-profile.cjs',
    'mcp_locale_catalog.py':'native/locale-catalog.cjs',
    'mcp_effect_browser.py':'native/effect-browser-search.cjs',
    'mcp_workspace_plan.py':'native/workspace-plan.cjs',
    'mcp_workspace_panel.py':'native/workspace-panel.cjs',
}
ADAPTER_BROWSER_SOURCES={
    'mcp_approved_abr_layout.py':{'static/abr-brush.js'},
    'mcp_approved_atn_posterize.py':{'static/atn-inspect.js'},
    'mcp_approved_premiere_preset.py':{'static/premiere-preset-inspect.js'},
    'mcp_command_catalog.py':{'static/fx-stack.js','static/command-search.js'},
    'mcp_brush_pressure.py':{'static/brush-tip.js'},
    'mcp_shortcut_route.py':{'static/keyboard-shortcuts.js'},
    'mcp_dirty_guard.py':{'static/dirty-guard.js'},
    'mcp_shortcut_profile.py':{'static/keyboard-shortcuts.js'},
    'mcp_locale_catalog.py':{'static/locale.js'},
    'mcp_effect_browser.py':{'static/fx-stack.js'},
    'mcp_workspace_plan.py':{'static/workspace-plan.js'},
    'mcp_workspace_panel.py':{'static/panel-sizing.js','static/workspace-plan.js'},
}
# Explicit direct source closure for the optional local staged VST3 diagnostic.
# Existing archives with the metadata-only MCP selection adapter but no new
# CLI remain readable; that existing adapter's loader import is opt-in only.
AUDIO_STATIC_LOADER_ENTRY='audio_plugin_static_loader.py'
AUDIO_STATIC_LOADER_SOURCES={
    AUDIO_STATIC_LOADER_ENTRY, 'audio_plugin_preflight.py', 'audio_plugin_selection.py',
    'offline_runtime_manifest.py', 'offline_dependency_audit.py', 'media_toolchain.py',
    'mcp_approved_audio_plugin_selection.py', 'mcp_read_store.py',
    'mcp_approved_render.py', 'mcp_approved_video_import.py',
}
GUARD=b'OFFLINE_SOURCE_MANIFEST.json'
TEXT=r'''# Cut Studio local offline source deployment

Keep this source folder private. It does not contain an installer/runtime,
media, user data, or a browser. The optional fixed synthetic VST3 sample remains unavailable in this source archive: its certified build requires the separate full trusted checkout and operator-supplied pinned official C ABI header; no registered binaries or builder are bundled here. Supply local Python 3.10+ and a directory
containing your already prepared FFmpeg and FFprobe. Their licenses and
redistribution conditions are separate; nothing is downloaded or installed
by Cut Studio. The source manifest verifies content consistency but is not
a publisher signature; install only a package from a source you trust.

From this folder:
  ./컷\ 스튜디오\ 열기.command --offline-toolchain-check /absolute/python3 /absolute/media-tools
  ./컷\ 스튜디오\ 열기.command --offline-workspace 18879 /absolute/python3 /absolute/media-tools

Use an unused private port. This package refuses ordinary launcher mode and
normal editor/preview ports. Open the printed loopback URL yourself. The
app's existing local-platform, data-store and available-media-tool limits
still apply. This source bundle is not a dependency-free fresh-Mac installer.
With existing Apple developer inspection tools, an optional direct
dependency diagnostic can identify known architecture, linkage and build
flag blockers in the trusted local executables:
  /absolute/python3 -B offline_dependency_audit.py /absolute/media-tools
It does not verify transitive dependencies, redistribution rights, or an
independent fresh-Mac installation.

The fixed app-owned helper sources are included, not prebuilt workers.
If the already installed Apple Silicon macOS command-line developer tools
are ready, explicitly build the optional native image worker from this
folder: /absolute/python3 -B native_tone.py --build
The launcher does not build it automatically. The optional Apple audio
helpers, external plug-ins, and any data-only adapters still require their
own existing local prerequisites. No compiler, binary or external plug-in
is installed or redistributed by this source bundle.
'''.encode('utf-8')


def safe_name(name):
    return (name in NATIVE_SOURCES or name in NATIVE_ADAPTERS.values()
            or name in {LAUNCHER,'VERSION',README,'LICENSE','COPYING'}
            or re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]*\.py',name) is not None
            or re.fullmatch(r'static/[a-zA-Z0-9_][a-zA-Z0-9_.-]*\.(?:js|css|html|svg)',name) is not None)


def required_sources(format_id,names):
    # v1 archives remain readable but are not presented as helper-ready.
    if format_id==LEGACY_FORMAT:return CORE
    required=CORE|NATIVE_SOURCES|NATIVE_ENTRYPOINTS
    for entry,helper in NATIVE_ADAPTERS.items():
        if entry in names or helper in names:
            required=required|{entry,helper}|ADAPTER_BROWSER_SOURCES[entry]
    if AUDIO_STATIC_LOADER_ENTRY in names:
        required=required|AUDIO_STATIC_LOADER_SOURCES
    if "mcp_workspace_topology.py" in names:
        required=required|{"static/styles.css","mcp_workspace_plan.py","native/workspace-plan.cjs","static/workspace-plan.js",
                           "mcp_locale_catalog.py","native/locale-catalog.cjs","static/locale.js"}
    return required


def portable_name(name):
    # The source ZIP installs on common case- and normalization-insensitive
    # macOS volumes, independent of the build host's filesystem semantics.
    return unicodedata.normalize('NFD',name).casefold()


def portable_inventory(names):
    seen=set()
    for name in names:
        key=portable_name(name)
        if key in seen:raise ValueError('Source archive contains colliding portable names.')
        seen.add(key)


def unique_manifest_fields(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Source manifest contains duplicate fields.')
        result[key]=value
    return result


class LocalPageReferences(HTMLParser):
    """Static dependency floor, not browser execution or JS import discovery."""
    def __init__(self):
        super().__init__(convert_charrefs=True);self.required=set()

    def handle_starttag(self,tag,attrs):
        # A browser uses the document's authored base URL to resolve even
        # apparently local script/stylesheet references. This bounded static
        # closure assumes the actual page URL, never an alternate base.
        if tag=='base':
            if any(key=='href' for key,_ in attrs):raise ValueError('Source HTML must not override its asset base URL.')
            return  # target-only base does not alter URL resolution
        if tag not in ('script','link'):return
        values={}
        relevant={'src'} if tag=='script' else {'rel','href'}
        for key,value in attrs:
            if key not in relevant:continue
            if key in values:raise ValueError('Ambiguous source HTML asset reference.')
            values[key]=value
        if tag=='script':
            if 'src' not in values:return  # inline script, not a separate asset
            url=values['src'];extension='.js'
        else:
            if 'stylesheet' not in (values.get('rel') or '').lower().split():return
            url=values.get('href');extension='.css'
        if not isinstance(url,str) or not url or url!=url.strip() or any(ord(ch)<32 or ord(ch)==127 for ch in url):
            raise ValueError('Invalid source HTML asset reference.')
        parsed=urlsplit(url)
        if parsed.scheme or parsed.netloc:raise ValueError('Source HTML requires a nonlocal asset.')
        name=parsed.path
        if name.startswith('./'):name=name[2:]
        elif name.startswith('/'):name=name[1:]
        member='static/'+name
        if not safe_name(member) or not name.endswith(extension):raise ValueError('Unsupported source HTML asset reference.')
        self.required.add(member)


def check_page_references(files,format_id):
    # Keep legacy v1 readable. v2 closure covers actual script/stylesheet
    # references, not every optional server route or dynamically loaded asset.
    if format_id!=FORMAT:return
    for name,body in files.items():
        if not name.startswith('static/') or not name.endswith('.html'):continue
        parser=LocalPageReferences();parser.feed(body.decode('utf-8'));parser.close()
        if not parser.required<=files.keys():raise ValueError('Source HTML references a missing local script or stylesheet.')


def run_git(root,*args):
    return subprocess.run(['git','-C',str(root),*args],capture_output=True,check=True,timeout=10).stdout


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tracked_sources(root):
    revision=run_git(root,'rev-parse','--verify','HEAD^{commit}').decode('ascii').strip()
    rows=run_git(root,'ls-tree','-rz',revision).split(b'\0')
    yield revision
    for row in rows:
        if not row:continue
        meta,filename=row.split(b'\t',1)
        name=filename.decode('utf-8')
        if not safe_name(name) or name==README:continue
        mode,kind,ident=meta.decode('ascii').split()
        if kind!='blob' or mode not in ('100644','100755'):
            raise ValueError(f'Unsupported tracked source type: {name}')
        size=int(run_git(root,'cat-file','-s',ident))
        if not 0<size<=MAX_FILE:raise ValueError(f'Source file exceeds archive limits: {name}')
        yield name,run_git(root,'cat-file','blob',ident)


def build(root,target):
    source=tracked_sources(root)
    revision=next(source)
    files={}
    total=len(TEXT)
    for name,data in source:
        total+=len(data)
        if total>MAX_TOTAL or len(files)>=MAX_ENTRIES-2:
            raise ValueError('Source tree exceeds deployment limits.')
        files[name]=data
    files[README]=TEXT
    portable_inventory((*files,MANIFEST))
    check_page_references(files,FORMAT)
    if not required_sources(FORMAT,files)<=files.keys() or GUARD not in files[LAUNCHER]:
        raise ValueError('This committed tree lacks a required portable source, native helper or offline-only launcher guard.')
    manifest={'format':FORMAT,'revision':revision,'files':{k:sha(v) for k,v in files.items()}}
    files[MANIFEST]=(json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode('utf-8')
    with target.open('xb') as handle:
        try:
            with zipfile.ZipFile(handle,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as container:
                for name,data in sorted(files.items()):
                    entry=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
                    entry.create_system=3
                    entry.external_attr=(stat.S_IFREG | (0o755 if name==LAUNCHER else 0o644))<<16
                    entry.compress_type=zipfile.ZIP_DEFLATED
                    container.writestr(entry,data)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
    return manifest


def checked(source):
    if not source.is_file() or source.is_symlink() or not 0<source.stat().st_size<=MAX_TOTAL:
        raise ValueError('Supply a bounded, ordinary source deployment file.')
    # Preserve existing archive validation while permitting a caller to
    # validate a single already pinned, immutable bytes snapshot.
    return _checked_zip(source)


def checked_bytes(body):
    if type(body) is not bytes or not 0<len(body)<=MAX_TOTAL:
        raise ValueError('Supply a bounded, ordinary source deployment file.')
    return _checked_zip(io.BytesIO(body))


def _checked_zip(source):
    with zipfile.ZipFile(source,'r') as z:
        infos=z.infolist()
        if not 1<=len(infos)<=MAX_ENTRIES or sum(i.file_size for i in infos)>MAX_TOTAL:
            raise ValueError('Archive exceeds deployment limits.')
        files={}
        portable_inventory(entry.filename for entry in infos)
        for entry in infos:
            name=entry.filename
            if ((name!=MANIFEST and not safe_name(name)) or entry.orig_filename!=name or name in files or entry.is_dir()
                    or stat.S_IFMT(entry.external_attr>>16)!=stat.S_IFREG
                    or not 0<entry.file_size<=MAX_FILE or entry.flag_bits&1
                    or entry.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)):
                raise ValueError('Unsupported files in the deployment archive.')
            files[name]=z.read(entry)
    if not CORE|{MANIFEST}<=files.keys() or GUARD not in files[LAUNCHER]:
        raise ValueError('Required portable source or offline guard is missing.')
    manifest=json.loads(files[MANIFEST].decode('utf-8'),object_pairs_hook=unique_manifest_fields)
    if (type(manifest) is not dict or set(manifest)!={'format','revision','files'}
            or manifest['format'] not in (LEGACY_FORMAT,FORMAT)
            or not required_sources(manifest['format'],files)<=files.keys()
            or manifest['format']==LEGACY_FORMAT and any(n.startswith('native/') for n in files)
            or type(manifest['revision']) is not str or not re.fullmatch(r'[a-f0-9]{40,64}',manifest['revision'])
            or manifest['files']!={name:sha(data) for name,data in files.items() if name!=MANIFEST}):
        raise ValueError('Source and deployment manifest do not match.')
    check_page_references(files,manifest['format'])
    return manifest,files


def install(source,dest):
    if not dest.is_absolute():raise ValueError('Choose an absolute path for a new destination folder.')
    manifest,files=checked(source)
    # mkdir is exclusive; an existing destination is never modified.
    dest.mkdir(mode=0o700)
    try:
        (dest/'static').mkdir(mode=0o700)
        if any(name.startswith('native/') for name in files):
            (dest/'native').mkdir(mode=0o700)
        for name,data in files.items():
            output=dest/name
            with output.open('xb') as f:f.write(data)
            output.chmod(0o700 if name==LAUNCHER else 0o600)
    except BaseException:
        shutil.rmtree(dest)
        raise
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    ops=parser.add_subparsers(dest='op',required=True)
    ops.add_parser('build').add_argument('path',type=Path)
    ops.add_parser('check').add_argument('path',type=Path)
    put=ops.add_parser('install')
    put.add_argument('path',type=Path);put.add_argument('destination',type=Path)
    args=parser.parse_args()
    try:
        if args.op=='build':
            summary=build(Path(__file__).resolve().parent,args.path)
        elif args.op=='check':
            summary,_=checked(args.path)
        else:
            summary=install(args.path,args.destination)
        print(json.dumps({'format':summary['format'],'revision':summary['revision'],'files':len(summary['files']),
                          'action':args.op,'bundledRuntime':False,
                          'nativeHelperSources':summary['format']==FORMAT},ensure_ascii=False))
        return 0
    except (ValueError,OSError,subprocess.SubprocessError,zipfile.BadZipFile,RuntimeError) as exc:
        print(str(exc),file=sys.stderr)
        return 1


if __name__=='__main__':sys.exit(main())
