"""Bounded, metadata-only comparison of two picture-cut FCP 7 XML documents.

This is independent of both the native serializer/importer and the Adobe host.
Never resolves, opens, or returns a referenced media path.
"""
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from urllib.parse import unquote_to_bytes, urlsplit

MAX_XML = 64 * 1024
MAX_PAIR = 256 * 1024
MAX_TRACKS = 4
MAX_CLIPS = 32
MAX_MARKERS = 32
FPS = (24, 25, 30, 50, 60)
PROFILES = {(1920,1080),(1080,1920),(1080,1080),(1280,720),(720,1280),(720,720),(3840,2160),(2160,3840)}
IDENT = re.compile(r'[A-Za-z0-9_.-]{1,96}\Z')
ERROR = 'Unsupported or invalid picture-only FCP 7 XML.'


def _require(condition):
    if not condition:
        raise ValueError(ERROR)


def _parse(text):
    _require(type(text) is str and 0 < len(text.encode('utf-8')) <= MAX_XML)
    text = text.removeprefix('\ufeff')
    # Permit only a literal, inert xmeml DOCTYPE. No external DTD, declarations,
    # comments, processing instructions, CDATA or entity definitions.
    text = re.sub(r'\A<\?xml\s+version=(["\'])1\.0\1\s+encoding=(["\'])UTF-8\2\s*\?>', '', text,
                  count=1, flags=re.I)
    text = re.sub(r'\A\s*<!DOCTYPE\s+xmeml\s*>', '', text, count=1)
    _require('<?' not in text and '<!' not in text)
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        raise ValueError(ERROR) from None
    pending = [(root, 1)]
    count = 0
    while pending:
        node, depth = pending.pop()
        count += 1
        _require(count <= 4096 and depth <= 20 and len(node.attrib) <= 1)
        _require(not (node.tail or '').strip())
        if len(node):
            _require(not (node.text or '').strip())
        pending.extend((c, depth+1) for c in node)
    _require(root.tag == 'xmeml' and set(root.attrib) == {'version'} and root.get('version') in ('4', '5'))
    return root


def _shape(node, required, optional=(), repeated=(), attrs=()):
    _require(node is not None and set(node.attrib) <= set(attrs))
    counts = {}
    allowed = set(required) | set(optional) | set(repeated)
    for c in node:
        _require(c.tag in allowed)
        counts[c.tag] = counts.get(c.tag, 0) + 1
        _require(c.tag in repeated or counts[c.tag] == 1)
    _require(set(required) <= set(counts))


def _value(node):
    _require(node is not None and not len(node) and not node.attrib)
    return node.text or ''


def _integer(node, lo=0, hi=1_000_000):
    value = _value(node)
    _require(re.fullmatch(r'-?[0-9]{1,9}',value) is not None)
    number = int(value)
    _require(lo <= number <= hi)
    return number


def _label(node, maximum=160):
    value = _value(node)
    _require(0 < len(value) <= maximum and bool(value.strip()) and
             not any(unicodedata.category(ch)[0] == 'C' for ch in value))
    return value


def _boolean(node):
    value = _value(node).upper()
    _require(value in ('TRUE','FALSE'))
    return value == 'TRUE'


def _rate(node):
    _shape(node, ('timebase','ntsc'))
    fps = _integer(node.find('timebase'))
    _require(fps in FPS and not _boolean(node.find('ntsc')))
    return fps


def _settings(node):
    _shape(node, ('rate','width','height','anamorphic','pixelaspectratio','fielddominance'))
    _require(not _boolean(node.find('anamorphic')) and _value(node.find('pixelaspectratio')) == 'square'
             and _value(node.find('fielddominance')) == 'none')
    return (_integer(node.find('width'),1,8192),_integer(node.find('height'),1,8192),_rate(node.find('rate')))


def _timecode(node, fps):
    _shape(node, ('rate','string','frame','displayformat'))
    _require(_rate(node.find('rate')) == fps and _value(node.find('displayformat')) == 'NDF')
    value = _value(node.find('string'))
    _require(re.fullmatch(r'[0-9]{2}:[0-9]{2}:[0-9]{2}:[0-9]{2}',value) is not None)
    h,m,s,f = map(int,value.split(':'))
    frame = _integer(node.find('frame'),hi=24*3600*fps-1)
    _require(h < 24 and m < 60 and s < 60 and f < fps and (h*3600+m*60+s)*fps+f == frame)
    return frame


def _local_uri(node):
    value = _value(node)
    _require(0 < len(value) <= 2048 and value == value.strip() and not any(unicodedata.category(ch)[0] == 'C' for ch in value))
    url = urlsplit(value)
    _require(url.scheme.lower() == 'file' and url.netloc.lower() in ('','localhost')
             and not url.query and not url.fragment and not re.search(r'%(?![0-9a-fA-F]{2})',url.path))
    path = unquote_to_bytes(url.path).decode('utf-8')
    _require(path.startswith('/') and not path.startswith('//') and not path.endswith('/') and
             '\\' not in path and not any(unicodedata.category(ch)[0] == 'C' for ch in path)
             and all(part not in ('','.','..') for part in path.split('/')[1:]))
    # An exact case-sensitive decoded URI label, not an OS path resolution.
    return path


def _identity(node):
    value = node.get('id')
    _require(type(value) is str and IDENT.fullmatch(value) is not None)
    return value


def _file(node, fps):
    _shape(node, ('name','pathurl','rate','duration','media'), attrs=('id',))
    _require(_rate(node.find('rate')) == fps)
    media = node.find('media')
    _shape(media, ('video',))
    video = media.find('video')
    _shape(video, ('samplecharacteristics',))
    w,h,own_fps = _settings(video.find('samplecharacteristics'))
    _require(own_fps == fps)
    return (_local_uri(node.find('pathurl')),_label(node.find('name')),
            _integer(node.find('duration'),1),w,h)


def _sequence(root):
    if root.find('sequence') is not None:
        _shape(root, ('sequence',), attrs=('version',))
        return root.find('sequence')
    _shape(root, ('project',), attrs=('version',))
    project = root.find('project')
    _shape(project, ('children',), optional=('name',), attrs=('id',))
    if 'id' in project.attrib: _identity(project)
    if project.find('name') is not None: _label(project.find('name'))
    children = project.find('children')
    _shape(children, ('sequence',))
    return children.find('sequence')


def project(text):
    """Strict private projection. Do not return this object to a remote caller."""
    root = _parse(text)
    seq = _sequence(root)
    _shape(seq, ('name','duration','rate','timecode','media'), repeated=('marker',), attrs=('id',))
    if 'id' in seq.attrib: _identity(seq)
    seq_name = _label(seq.find('name'))
    fps = _rate(seq.find('rate'))
    duration = _integer(seq.find('duration'),1,1800*fps)
    origin = _timecode(seq.find('timecode'),fps)
    media = seq.find('media')
    _shape(media, ('video',), optional=('audio',))
    audio = media.find('audio')
    audio_config = None
    if audio is not None:
        # Native export emits an empty audio format even for silent sources.
        # No audio tracks, clips, links, or audio source metadata enter scope.
        _shape(audio, ('format','numOutputChannels'))
        fmt = audio.find('format')
        _shape(fmt, ('samplecharacteristics',))
        sc = fmt.find('samplecharacteristics')
        _shape(sc, ('depth','samplerate'))
        audio_config = (_integer(sc.find('depth'),1,64),_integer(sc.find('samplerate'),1,192000),
                        _integer(audio.find('numOutputChannels'),1,16))
    video = media.find('video')
    _shape(video, ('format',), repeated=('track',))
    fmt = video.find('format')
    _shape(fmt, ('samplecharacteristics',))
    w,h,own_fps = _settings(fmt.find('samplecharacteristics'))
    _require((w,h) in PROFILES and fps == own_fps)
    tracks = video.findall('track')
    _require(1 <= len(tracks) <= MAX_TRACKS)
    nodes = [c for tr in tracks for c in tr.findall('clipitem')]
    _require(1 <= len(nodes) <= MAX_CLIPS)
    files, paths = {}, {}
    for c in nodes:
        file = c.find('file')
        _require(file is not None)
        ident = _identity(file)
        if len(file):
            value = _file(file,fps)
            _require(files.get(ident,value) == value and paths.get(value[0],value) == value)
            files[ident] = paths[value[0]] = value
        else:
            _shape(file, (), attrs=('id',))
            _require(not (file.text or '').strip())
    rows, timing, assignments, clip_ids, used_files = [], [], [], set(), set()
    for ti,tr in enumerate(tracks):
        _shape(tr, ('name','enabled','locked'), repeated=('clipitem',))
        rows.append((_label(tr.find('name')),_boolean(tr.find('enabled')),_boolean(tr.find('locked'))))
        own=[]
        for c in tr.findall('clipitem'):
            _shape(c, ('name','enabled','duration','rate','start','end','in','out','file','sourcetrack'), attrs=('id',))
            ident = _identity(c)
            _require(ident not in clip_ids and _boolean(c.find('enabled')) and _rate(c.find('rate')) == fps)
            clip_ids.add(ident)
            start,end,sin,sout = (_integer(c.find(key)) for key in ('start','end','in','out'))
            source = files.get(_identity(c.find('file')))
            _require(source is not None and 0 <= start < end <= duration and 0 <= sin < sout <= source[2]
                     and end-start == sout-sin and _integer(c.find('duration'),1) == source[2])
            st = c.find('sourcetrack')
            _shape(st, ('mediatype','trackindex'))
            _require(_value(st.find('mediatype')) == 'video' and _integer(st.find('trackindex')) == 1)
            clip_name = _label(c.find('name'))
            used_files.add(source[0])
            own.append((start,end,sin,sout,source[0],clip_name))
        own.sort(key=lambda row:row[0])
        _require(all(left[1] <= right[0] for left,right in zip(own,own[1:])))
        for start,end,sin,sout,path,name in own:
            timing.append((ti,start,end,sin,sout))
            assignments.append((ti,path,name))
    markers = seq.findall('marker')
    _require(len(markers) <= MAX_MARKERS)
    points=[]
    for m in markers:
        _shape(m, ('name','in','out'))
        _require(_integer(m.find('out'),-1,-1) == -1)
        points.append((_integer(m.find('in'),0,duration),_label(m.find('name'),80)))
    return {'format':(seq_name,w,h,fps,origin,audio_config),'duration':duration,
            'tracks':tuple(rows),'timing':tuple(timing),'assignments':tuple(assignments),
            'sources':tuple(paths[p] for p in sorted(used_files)),'points':tuple(sorted(points))}


def compare(before, after):
    a,b = project(before),project(after)
    fields = {'sequenceFormatMatches':'format','sequenceDurationMatches':'duration','trackLayoutMatches':'tracks',
              'cutTimingMatches':'timing','sourceAssignmentsMatch':'assignments',
              'sourceMetadataMatches':'sources','pointMarkersMatch':'points'}
    checks = {key:a[field] == b[field] for key,field in fields.items()}
    return {'kind':'approved_premiere_xml_metadata_comparison','scope':'picture_only_integer_fps_ndf',
            'beforeCutCount':len(a['timing']),'afterCutCount':len(b['timing']),
            'beforeTrackCount':len(a['tracks']),'afterTrackCount':len(b['tracks']),
            'beforeMarkerCount':len(a['points']),'afterMarkerCount':len(b['points']),
            **checks,'allComparedMetadataMatches':all(checks.values()),'hostRunVerified':False,
            'actualRenderParityVerified':False,'mediaOpened':False,'pathsReturned':False,'projectModified':False}


def compare_pair(raw):
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_PAIR)
    def unique(pairs):
        result = {}
        for k,v in pairs:
            _require(k not in result)
            result[k] = v
        return result
    data = json.loads(raw.decode('utf8'),object_pairs_hook=unique)
    _require(type(data) is dict and set(data) == {'schema','beforeXml','afterXml'}
             and data['schema'] == 'cut-studio-premiere-xml-comparison-v1')
    return compare(data['beforeXml'],data['afterXml'])
