"""Read-only bounded PremiereData inventory, not a native project importer.

Observed object graph references: catastrofia/prproj-parser MIT docs at
22bdecd3894b8051850ece45805e15a197bf36a5 (see QA provenance).
No external reference is dereferenced, and no untrusted value is returned.
"""
import re
import uuid
import xml.etree.ElementTree as ET
import zlib

MAX_SOURCE = 2 * 1024**2
MAX_XML = 8 * 1024**2
MAX_ELEMENTS = 100_000
MAX_DEPTH = 64
MAX_OBJECTS = 10_000
PROJECT_VERSIONS = frozenset((38, 40, 42, 43, 45))
ERROR = 'Invalid or unsupported PremiereData inventory.'
PROJECT_CLASS = '62ad66dd-0dcd-42da-a660-6d8fbde94876'
GROUPS = {'VideoTrackGroup': ('VideoClipTrack', 'VideoClipTrackItem'),
          'AudioTrackGroup': ('AudioClipTrack', 'AudioClipTrackItem')}
IDENT = re.compile(r'[1-9][0-9]{0,11}\Z')


def need(condition):
    if not condition:
        raise ValueError(ERROR)


def _xml(raw):
    need(type(raw) is bytes and 0 < len(raw) <= MAX_SOURCE)
    packed = raw.startswith(b'\x1f\x8b')
    if packed:
        try:
            d = zlib.decompressobj(wbits=31)
            data = d.decompress(raw, MAX_XML + 1)
        except zlib.error:
            raise ValueError(ERROR) from None
        need(d.eof and not d.unconsumed_tail and not d.unused_data)
    else:
        data = raw
    need(0 < len(data) <= MAX_XML)
    try:
        source = data.decode('utf-8-sig', errors='strict')
    except UnicodeError:
        raise ValueError(ERROR) from None
    # Never permit entity declarations, DTDs, CDATA, processing instructions,
    # or alternate encodings. The one UTF-8 XML declaration is inert.
    source = re.sub(r'\A<\?xml\s+version=(["\'])1\.0\1\s+encoding=(["\'])UTF-8\2\s*\?>',
                    '', source, count=1, flags=re.I)
    need('<?' not in source and '<!' not in source)
    parser = ET.XMLPullParser(('start', 'end'))
    root = None
    depth = count = 0
    try:
        for off in range(0, len(source), 4096):
            parser.feed(source[off:off + 4096])
            for event, node in parser.read_events():
                if event == 'start':
                    depth += 1
                    count += 1
                    need(depth <= MAX_DEPTH and count <= MAX_ELEMENTS
                         and len(node.attrib) <= 32 and ':' not in node.tag and '{' not in node.tag)
                    if depth == 1:
                        need(root is None)
                        root = node
                else:
                    depth -= 1
        parser.close()
    except ET.ParseError:
        raise ValueError(ERROR) from None
    need(root is not None and depth == 0 and root.tag == 'PremiereData'
         and root.attrib == {'Version': '3'} and len(root) <= MAX_OBJECTS)
    return root, packed


def _numeric(value):
    need(isinstance(value, str) and IDENT.fullmatch(value) is not None)
    return value


def _uid(value):
    need(isinstance(value, str) and len(value) == 36)
    try:
        need(str(uuid.UUID(value)) == value.lower())
    except ValueError:
        raise ValueError(ERROR) from None
    return value.lower()


def _single(parent, tag, optional=False):
    matches = parent.findall(tag)
    need(len(matches) <= 1 if optional else len(matches) == 1)
    return matches[0] if matches else None


def _children(container, tag):
    if container is None:
        return []
    children = list(container)
    need(all(child.tag == tag for child in children))
    return children


def _reference(node, attr, index):
    forbidden = ('ObjectID', 'ObjectUID', 'ObjectRef', 'ObjectURef')
    need(node is not None and attr in node.attrib
         and all(k not in node.attrib for k in forbidden if k != attr)
         and len(node) == 0 and not (node.text or '').strip())
    key = _numeric(node.get(attr)) if attr == 'ObjectRef' else _uid(node.get(attr))
    need(key in index)
    return index[key]


def inspect(raw):
    root, packed = _xml(raw)
    byid, byuid = {}, {}
    for obj in root:
        # Nested UI objects can legitimately share IDs with real definitions;
        # only top-level objects are indexed.
        for attr, target, normalize in (('ObjectID', byid, _numeric), ('ObjectUID', byuid, _uid)):
            if attr in obj.attrib:
                key = normalize(obj.get(attr))
                need(key not in target)
                target[key] = obj
    projects = root.findall('Project')
    need(len(projects) == 2)
    ref, definition = projects
    need(_reference(ref, 'ObjectRef', byid) is definition
         and definition.get('ClassID') == PROJECT_CLASS)
    version_text = definition.get('Version')
    need(version_text in {str(i) for i in PROJECT_VERSIONS})
    sequences = root.findall('Sequence')
    # Inventory only declared ordinary A/V track graph; data/caption tracks,
    # unsupported references, missing/duplicated ownership are refused.
    tracks, items, groups = set(), set(), set()
    counts = {'videoTracks': 0, 'audioTracks': 0, 'videoItems': 0, 'audioItems': 0}
    for seq in sequences:
        need(byuid.get(_uid(seq.get('ObjectUID'))) is seq)
        seen_types = set()
        for pair in _children(_single(seq, 'TrackGroups'), 'TrackGroup'):
            group = _reference(_single(pair, 'Second'), 'ObjectRef', byid)
            need(group.tag in (*GROUPS, 'DataTrackGroup') and group.tag not in seen_types and group not in groups)
            seen_types.add(group.tag)
            groups.add(group)
            members = _children(_single(_single(group, 'TrackGroup'), 'Tracks', optional=True), 'Track')
            if group.tag == 'DataTrackGroup':
                need(not members)
                continue
            track_tag, item_tag = GROUPS[group.tag]
            prefix = 'video' if group.tag == 'VideoTrackGroup' else 'audio'
            for entry in members:
                track = _reference(entry, 'ObjectURef', byuid)
                need(track.tag == track_tag and track not in tracks)
                tracks.add(track)
                counts[prefix + 'Tracks'] += 1
                tc = _single(track, 'ClipTrack')
                ci = _single(tc, 'ClipItems', optional=True)
                entries = _children(_single(ci, 'TrackItems', optional=True), 'TrackItem') if ci is not None else []
                for entry in entries:
                    item = _reference(entry, 'ObjectRef', byid)
                    need(item.tag == item_tag and item not in items)
                    items.add(item)
                    counts[prefix + 'Items'] += 1
    # No orphan ordinary A/V definitions: otherwise counts are incomplete or
    # could understate ambiguous graph ownership.
    need(groups == {e for e in root if e.tag in (*GROUPS, 'DataTrackGroup')})
    need(tracks == {e for e in root if e.tag in {v[0] for v in GROUPS.values()}})
    need(items == {e for e in root if e.tag in {v[1] for v in GROUPS.values()}})
    return {
        'kind': 'approved_premiere_native_inventory',
        'scope': 'documented_ordinary_av_membership_only',
        'compression': 'gzip' if packed else 'plain',
        'premiereDataVersion': 3, 'projectRevision': int(version_text),
        'sequenceCount': len(sequences), **counts,
        'topLevelMediaObjects': len(root.findall('Media')),
        'timelineTimingVerified': False, 'sourceAssignmentsVerified': False,
        'effectsVerified': False, 'nativeImportSupported': False,
        'hostRunVerified': False, 'mediaOpened': False,
        'pathsReturned': False, 'projectModified': False,
    }
