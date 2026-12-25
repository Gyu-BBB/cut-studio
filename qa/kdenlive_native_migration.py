"""Pure bounded Cut Studio OTIO -> fixed empty Kdenlive project QA bridge.

This is a fixture compiler, not a general native Kdenlive importer/exporter,
nor a Kdenlive application's OTIO adapter. It never launches commands or
opens media. Only a separately approved real host test can establish
application acceptance or output parity.
"""
import hashlib
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import otio_export
import otio_import

TEMPLATE_SHA256 = '380b03ab6e76698b63ba08f9fae279fc1860a0437d5f2b1cde2d25fb1605753d'
FPS, W, H = 30, 1280, 720
SOURCE_FRAMES = 12
SOURCE_NAMES = {'red': 'red.mp4', 'blue': 'blue.mp4'}
# Independent authored fixture: half-open timeline / source intervals.
CUTS = (('red', 3, 2, 4), ('blue', 10, 1, 3), ('red', 13, 7, 2))
TOTAL = 15
SEQUENCE = '{00000000-0000-4000-8000-000000000001}'
ROOT = re.compile(r'/private/tmp/cut-kden-migration-[A-Za-z0-9_-]{1,48}\Z')
CLOCK = re.compile(r'00:00:([0-9]{2})\.([0-9]{3})\Z')


def need(ok, msg='bounded Kdenlive migration fixture required'):
    if not ok:
        raise ValueError(msg)


def clock(frames):
    need(type(frames) is int and 0 <= frames <= 120)
    # Exact nearest integer millisecond. 30 fps is the sole supported clock.
    ms = (frames * 1000 + FPS // 2) // FPS
    return f'00:00:{ms // 1000:02}.{ms % 1000:03}'


def frame(value):
    need(type(value) is str and CLOCK.fullmatch(value))
    s, m = map(int, CLOCK.fullmatch(value).groups())
    n = ((s * 1000 + m) * FPS + 500) // 1000
    need(clock(n) == value, 'noncanonical frame clock')
    return n


def fixture_sources(root):
    """Lexical synthetic names only; no IO and no decoding of input URLs."""
    root = Path(root)
    need(ROOT.fullmatch(str(root)) and root.is_absolute())
    return {k: root / v for k, v in SOURCE_NAMES.items()}


def raw_fixture(root):
    sources = fixture_sources(root)
    return dict(version=1, id='kden-migration', name='Kdenlive migration fixture',
                width=W, height=H, fps=FPS,
                tracks=[dict(id='v', name='V1', type='visual')],
                assets=[dict(id=k) for k in sources],
                clips=[dict(id=f'c{i}', trackId='v', kind='video', assetId=aid,
                            start=record/FPS, sourceIn=trim/FPS, duration=length/FPS)
                       for i, (aid, record, trim, length) in enumerate(CUTS)])


def authored_rows(project):
    need((project['width'], project['height'], project['fps']) == (W, H, FPS))
    rows = tuple((c['assetId'], otio_export._frame(c['start'], FPS),
                  otio_export._frame(c['sourceIn'], FPS),
                  otio_export._frame(c['duration'], FPS)) for c in project['clips'])
    need(rows == CUTS, 'fixture cut projection differs')
    return rows


def export_and_preview(root, read_asset, probe, validate):
    """Call the actual Cut Studio OTIO writer and guarded importer.

    Caller must independently verify real synthetic sources before actual host
    test. Pure unit tests deliberately supply only metadata witnesses.
    """
    sources = fixture_sources(root)
    def approved_read(aid):
        need(aid in sources, 'unknown fixture source')
        asset, path = read_asset(aid)
        need(Path(path) == sources[aid], 'fixture source path differs')
        need(asset.get('name') == SOURCE_NAMES[aid], 'fixture source name differs')
        return asset, path
    def approved_probe(path):
        need(Path(path) in sources.values())
        result = probe(path)
        need(type(result) is dict and len(result.get('streams', [])) == 1
             and result['streams'][0].get('nb_frames') == str(SOURCE_FRAMES))
        return result
    original = validate(raw_fixture(root))
    authored_rows(original)
    otio = otio_export.export_otio(original, approved_read, approved_probe)
    need(otio['cuts'] == len(CUTS) and otio['localPaths'] is True)
    imported = otio_import.preview(dict(otio=otio['otio'], assetIds=list(sources),
                                        width=W, height=H, fps=FPS),
                                   approved_read, approved_probe, validate)
    need((imported['cuts'], imported['gaps'], imported['frames']) == (3, 2, TOTAL))
    authored_rows(imported['project'])
    return otio['otio'], imported['project']


def prop(node, name, value):
    rows = [n for n in node.findall('property') if n.get('name') == name]
    need(len(rows) <= 1)
    row = rows[0] if rows else ET.Element('property', name=name)
    if not rows:
        node.insert(len(node.findall('property')), row)
    row.text = str(value)


def pinned_template(raw):
    need(type(raw) is bytes and len(raw) < 32 * 1024)
    need(hashlib.sha256(raw).hexdigest() == TEMPLATE_SHA256,
         'exact existing empty application template required')
    need(b'<!ENTITY' not in raw and b'<!DOCTYPE' not in raw)
    try:
        result = ET.fromstring(raw)
    except ET.ParseError:
        raise ValueError('invalid native template') from None
    need(result.tag == 'mlt')
    return result


def build_native(template_bytes, root, project):
    """Build a fixed native candidate from *imported* OTIO plan."""
    # The fixed Kdenlive zero-origin bridge does not represent this native
    # clock. It must never silently discard a newly imported OTIO origin.
    need('aafTimecode' not in project, 'fixed Kdenlive bridge requires zero sequence origin')
    sources = fixture_sources(root)
    rows = authored_rows(project)
    # Recognize native edit semantics again. A modified plan cannot quietly
    # discard effects; use the same guarded export rules against witnesses
    # would involve IO, so accept only exact canonical raw clip keys/defaults.
    for c in project['clips']:
        need(set(c) <= otio_export.PLAIN_KEYS | otio_export.DEFAULTS.keys())
        need(all(c.get(k, v) == v for k,v in otio_export.DEFAULTS.items()))
    need(len(project['tracks']) == 1)
    track=project['tracks'][0]
    need(track.get('type')=='visual' and track.get('role') is None
         and set(track)<={'id','name','type','muted','locked','syncRipple','audioGainDb','audioSolo'}
         and not any(track.get(k) for k in ('muted','locked','syncRipple','audioGainDb','audioSolo'))
         and not project.get('markers') and not project.get('exportRange')
         and not project.get('trackAdjustment') and not project.get('trackColorAdjustment'))
    need(all(c['trackId']==track['id'] and c['kind']=='video' for c in project['clips']))
    need(len(project['assets'])==2 and {a['id'] for a in project['assets']}==set(sources)
         and all(a.get('name')==SOURCE_NAMES[a['id']] and a.get('type')=='video'
                 and a.get('hasAudio') is False and a.get('width')==W and a.get('height')==H
                 and otio_export._frame(a.get('duration'),FPS)==SOURCE_FRAMES
                 for a in project['assets']))
    tree = pinned_template(template_bytes)
    tree.set('root', str(Path(root)))
    def obj(ident):
        values = [n for n in tree if n.get('id') == ident]
        need(len(values) == 1)
        return values[0]
    profile = tree.find('profile')
    profile.attrib.update(description='HD 720p 30 fps', width=str(W), height=str(H),
                          frame_rate_num=str(FPS), frame_rate_den='1')
    sequence, studio, bin_ = obj(SEQUENCE), obj('studio_project'), obj('main_bin')
    need([x.get('producer') for x in bin_.findall('entry')] == [SEQUENCE])
    for i in range(8):
        playlist = obj(f'playlist{i}')
        need(not playlist.findall('entry') and not playlist.findall('blank'))
    sequence.set('out', clock(TOTAL-1))
    studio.set('out', clock(TOTAL-1))
    studio.find('track').set('out', clock(TOTAL-1))
    bin_.find('entry').set('out', clock(TOTAL-1))
    for k, v in [('duration', clock(TOTAL)), ('maxduration', TOTAL),
                 ('sequenceproperties.zoneout', TOTAL), ('sequenceproperties.position', 0)]:
        prop(sequence, 'kdenlive:'+k, v)
    prop(bin_, 'kdenlive:docproperties.profile', 'atsc_720p_30')
    prop(bin_, 'kdenlive:docproperties.documentid', 1761761761762)
    obj('tractor2').set('out', clock(TOTAL-1))
    for i, (aid, source) in enumerate(sources.items(), 4):
        for stream in ('bin', 'video'):
            pid = aid if stream == 'bin' else aid+'_video'
            node = ET.Element('chain', id=pid, **{'in':clock(0),'out':clock(SOURCE_FRAMES-1)})
            tree.insert(2, node)
            for key, val in {'resource':str(source),'mlt_service':'avformat','seekable':1,
                             'length':SOURCE_FRAMES,'eof':'pause','audio_index':-1,'video_index':0,
                             'set.test_audio':1,'set.test_image':0,'kdenlive:id':i,
                             'kdenlive:duration':clock(SOURCE_FRAMES),'kdenlive:clipname':SOURCE_NAMES[aid],
                             'kdenlive:folderid':-1,'kdenlive:clip_type':2}.items():
                prop(node, key, val)
            if stream == 'bin':
                ET.SubElement(bin_, 'entry', producer=pid, **{'in':clock(0),'out':clock(SOURCE_FRAMES-1)})
    playlist = obj('playlist4')
    cursor = 0
    for aid, record, trim, length in rows:
        if record > cursor:
            ET.SubElement(playlist, 'blank', length=clock(record-cursor))
        entry = ET.SubElement(playlist, 'entry', producer=aid+'_video',
                              **{'in':clock(trim),'out':clock(trim+length-1)})
        prop(entry, 'kdenlive:id', tuple(sources).index(aid)+4)
        cursor = record+length
    need(cursor == TOTAL)
    data = ET.tostring(tree, encoding='utf-8', xml_declaration=True)
    # Independent structural readback below consumes only the generated bytes.
    need(readback(data, root) == CUTS)
    return data


def readback(data, root):
    """Check the generated fixed native sequence, not an arbitrary host file."""
    need(type(data) is bytes and len(data) < 64 * 1024)
    need(b'<!ENTITY' not in data and b'<!DOCTYPE' not in data)
    try:
        tree = ET.fromstring(data)
    except ET.ParseError:
        raise ValueError('invalid native output') from None
    sources = fixture_sources(root)
    need(tree.tag == 'mlt' and tree.get('root') == str(Path(root)))
    ids = {}
    for n in tree:
        if n.get('id'):
            need(n.get('id') not in ids)
            ids[n.get('id')] = n
    p = tree.find('profile')
    need((p.get('width'), p.get('height'),p.get('frame_rate_num'),p.get('frame_rate_den')) ==
         (str(W), str(H), str(FPS),'1'))
    expected_top={'producer1','tractor0','tractor1','tractor2','tractor3',SEQUENCE,'main_bin','studio_project'}
    expected_top|={f'playlist{i}' for i in range(8)}
    expected_top|=set(sources)|{a+'_video' for a in sources}
    need(set(ids)==expected_top and len(tree)==len(expected_top)+1)
    need(frame(ids[SEQUENCE].get('out')) == frame(ids['studio_project'].get('out')) == TOTAL-1)
    studio_tracks=ids['studio_project'].findall('track')
    need(len(studio_tracks)==1 and studio_tracks[0].get('producer')==SEQUENCE
         and frame(studio_tracks[0].get('out'))==TOTAL-1)
    need([n.get('producer') for n in ids[SEQUENCE].findall('track')]==
         ['producer1','tractor0','tractor1','tractor2','tractor3'])
    for i in range(4):
        need([n.get('producer') for n in ids[f'tractor{i}'].findall('track')]==
             [f'playlist{i*2}',f'playlist{i*2+1}'])
    bin_entries=ids['main_bin'].findall('entry')
    need([n.get('producer') for n in bin_entries]==[SEQUENCE,*sources]
         and frame(bin_entries[0].get('out'))==TOTAL-1
         and all(frame(n.get('in'))==0 and frame(n.get('out'))==SOURCE_FRAMES-1 for n in bin_entries[1:]))
    for i in range(8):
        if i != 4:
            need(not ids[f'playlist{i}'].findall('entry') and not ids[f'playlist{i}'].findall('blank'))
    expected_ids = set(sources) | {a+'_video' for a in sources}
    need({n.get('id') for n in tree.findall('chain')} == expected_ids)
    for aid, source in sources.items():
        for pid in (aid, aid+'_video'):
            chain = ids[pid]
            properties = {n.get('name'): n.text for n in chain.findall('property')}
            need(len(properties) == len(chain) and properties['resource'] == str(source)
                 and properties['mlt_service'] == 'avformat' and properties['audio_index'] == '-1'
                 and properties['video_index'] == '0' and properties['length'] == str(SOURCE_FRAMES)
                 and frame(chain.get('in')) == 0 and frame(chain.get('out')) == SOURCE_FRAMES-1)
    cursor = 0
    rows = []
    for child in ids['playlist4']:
        if child.tag == 'blank':
            need(set(child.attrib)=={'length'} and len(child)==0)
            length = frame(child.get('length'))
            need(length>0)
            cursor += length
        else:
            need(child.tag=='entry' and set(child.attrib)=={'producer','in','out'})
            pid=child.get('producer')
            need(pid.endswith('_video') and pid[:-6] in sources)
            start,end = frame(child.get('in')), frame(child.get('out'))
            need(0<=start<=end<SOURCE_FRAMES)
            aid=pid[:-6]
            length=end-start+1
            need(len(child)==1 and child[0].tag=='property'
                 and child[0].attrib=={'name':'kdenlive:id'}
                 and child[0].text==str(tuple(sources).index(aid)+4))
            rows.append((aid,cursor,start,length))
            cursor+=length
    need(cursor == TOTAL and tuple(rows)==CUTS)
    return tuple(rows)
