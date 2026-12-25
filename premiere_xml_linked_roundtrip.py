"""Strict separate FCP 7 linked A/V metadata comparison; never read media.

Known native xmeml v4/v5 plain linked-cut grammar only. No Premiere project
reader, host verification, media identity or rendered equivalence assertion.
"""
from premiere_xml_roundtrip import (_require,_parse,_sequence,_shape,_identity,_value,_label,
    _integer,_boolean,_rate,_timecode,_settings,_local_uri,MAX_CLIPS,MAX_MARKERS,PROFILES)


def _audio_settings(node,*,source=False):
    if source:_shape(node,('samplecharacteristics','channelcount'))
    else:_shape(node,('samplecharacteristics',))
    sc=node.find('samplecharacteristics')
    _shape(sc,('depth','samplerate'))
    _require(_integer(sc.find('depth'))==16 and _integer(sc.find('samplerate'))==48000)
    if source:return _integer(node.find('channelcount'),1,2)
    return (16,48000)


def _av_file(node,fps,dimensions):
    _shape(node,('name','pathurl','rate','duration','media'),attrs=('id',))
    _require(_rate(node.find('rate'))==fps)
    m=node.find('media');_shape(m,('video','audio'))
    v=m.find('video');_shape(v,('samplecharacteristics',))
    w,h,rate=_settings(v.find('samplecharacteristics'))
    _require((w,h)==dimensions and rate==fps)
    channels=_audio_settings(m.find('audio'),source=True)
    return (_local_uri(node.find('pathurl')),_label(node.find('name')),
            _integer(node.find('duration'),1),w,h,channels)


def project(text):
    """Private exact projection with path labels, never returned publicly."""
    root=_parse(text);seq=_sequence(root)
    # A direct sequence and unnamed project wrapper are equivalent, but
    # an authored wrapper label is separate metadata and must compare.
    wrapper=root.find('project')
    wrapper_name=_label(wrapper.find('name')) if wrapper is not None and wrapper.find('name') is not None else None
    _shape(seq,('name','duration','rate','timecode','media'),repeated=('marker',),attrs=('id',))
    if 'id' in seq.attrib:_identity(seq)
    name=_label(seq.find('name'));fps=_rate(seq.find('rate'))
    duration=_integer(seq.find('duration'),1,1800*fps)
    origin=_timecode(seq.find('timecode'),fps)
    media=seq.find('media');_shape(media,('video','audio'))
    video,audio=media.find('video'),media.find('audio')
    _shape(video,('format','track'))
    _shape(audio,('format','numOutputChannels','track'))
    video_fmt=video.find('format');_shape(video_fmt,('samplecharacteristics',))
    w,h,media_rate=_settings(video_fmt.find('samplecharacteristics'))
    _require((w,h) in PROFILES and media_rate==fps)
    channels=_integer(audio.find('numOutputChannels'),2,2)
    audio_fmt=_audio_settings(audio.find('format'))
    tracks={'video':video.find('track'),'audio':audio.find('track')}
    nodes={};file_defs={};by_uri={};track_state={}
    for kind,track in tracks.items():
        _shape(track,('name','enabled','locked'),repeated=('clipitem',))
        track_state[kind]=(_label(track.find('name')),_boolean(track.find('enabled')),_boolean(track.find('locked')))
        items=track.findall('clipitem')
        _require(1<=len(items)<=MAX_CLIPS)
        for ordinal,c in enumerate(items,1):
            _shape(c,('name','enabled','duration','rate','start','end','in','out','file','sourcetrack'),
                   repeated=('link',),attrs=('id',))
            ident=_identity(c);_require(ident not in nodes)
            nodes[ident]=(kind,ordinal,c)
            f=c.find('file');key=_identity(f)
            if len(f):
                value=_av_file(f,fps,(w,h))
                _require(file_defs.get(key,value)==value and by_uri.get(value[0],value)==value)
                file_defs[key]=by_uri[value[0]]=value
            else:
                _shape(f,(),attrs=('id',));_require(not (f.text or '').strip())
    _require(len(nodes)<=MAX_CLIPS*2)
    records={};links={};used=set()
    for ident,(kind,ordinal,c) in nodes.items():
        _require(_boolean(c.find('enabled')) and _rate(c.find('rate'))==fps)
        at,end,src,out=(_integer(c.find(k)) for k in ('start','end','in','out'))
        source=file_defs.get(_identity(c.find('file')))
        _require(source is not None and 0<=at<end<=duration and 0<=src<out<=source[2]
                 and end-at==out-src and _integer(c.find('duration'),1)==source[2])
        st=c.find('sourcetrack');_shape(st,('mediatype','trackindex'))
        _require(_value(st.find('mediatype'))==kind and _integer(st.find('trackindex'),1,1)==1)
        records[ident]=(at,end,src,out,source,_label(c.find('name')))
        used.add(source[0])
        own={}
        for edge in c.findall('link'):
            _shape(edge,('linkclipref','mediatype','trackindex','clipindex'),optional=('groupindex',))
            target=_value(edge.find('linkclipref'))
            _require(target in nodes and target not in own)
            dst_kind,dst_ordinal,_=nodes[target]
            _require(_value(edge.find('mediatype'))==dst_kind and _integer(edge.find('trackindex'),1,1)==1
                     and _integer(edge.find('clipindex'),1,MAX_CLIPS)==dst_ordinal)
            group=edge.find('groupindex')
            if group is not None:_require(_integer(group,1,1)==1)
            own[target]=dst_kind
        # Exactly one self-link and one opposite-lane peer; no one-way link,
        # duplicate link, unrepresented audio channel or guessed pair.
        _require(len(own)==2 and own.get(ident)==kind and set(own.values())=={'video','audio'})
        links[ident]=frozenset(own)
    for ident,targets in links.items():
        peer=next(iter(targets-{ident}))
        _require(links[peer]==targets and records[peer][:5]==records[ident][:5])
    rows={kind:sorted((records[ident] for ident,(k,_,_) in nodes.items() if kind==k),
                      key=lambda row:row[0]) for kind in tracks}
    for lane in rows.values():
        _require(all(a[1]<=b[0] for a,b in zip(lane,lane[1:])) and lane[-1][1]==duration)
    _require(len(rows['video'])==len(rows['audio']))
    markers=[]
    for marker in seq.findall('marker'):
        _shape(marker,('name','in','out'))
        _require(_integer(marker.find('out'),-1,-1)==-1)
        markers.append((_integer(marker.find('in'),0,duration),_label(marker.find('name'),80)))
    _require(len(markers)<=MAX_MARKERS)
    # Compare canonical track/timing order, not incidental XML IDs or child
    # declaration order. The exact reciprocal graph was already validated.
    return {'format':(name,w,h,fps,origin,*audio_fmt,channels),'duration':duration,'wrapperLabel':wrapper_name,
            'tracks':tuple(track_state[k] for k in ('video','audio')),
            'videoTiming':tuple(row[:4] for row in rows['video']),
            'audioTiming':tuple(row[:4] for row in rows['audio']),
            'videoAssignments':tuple((row[4][0],row[5]) for row in rows['video']),
            'audioAssignments':tuple((row[4][0],row[5]) for row in rows['audio']),
            'pairGeometry':tuple(row[:4] for row in rows['video']),
            'sources':tuple(by_uri[k] for k in sorted(used)),
            'points':tuple(sorted(markers))}


def compare(before,after):
    a,b=project(before),project(after)
    fields={'sequenceFormatMatches':'format','sequenceDurationMatches':'duration',
            'projectWrapperLabelMatches':'wrapperLabel','trackLayoutMatches':'tracks','pictureCutTimingMatches':'videoTiming',
            'audioCutTimingMatches':'audioTiming','pictureSourceAssignmentsMatch':'videoAssignments',
            'audioSourceAssignmentsMatch':'audioAssignments','linkedPairTimingMatches':'pairGeometry',
            'sourceMetadataMatches':'sources','pointMarkersMatch':'points'}
    checks={key:a[field]==b[field] for key,field in fields.items()}
    return {'kind':'premiere_xml_linked_av_metadata_comparison','scope':'single_track_reciprocal_linked_av_integer_fps_ndf',
            'beforeLinkedPairs':len(a['pairGeometry']),'afterLinkedPairs':len(b['pairGeometry']),
            **checks,'reciprocalLinkGraphVerified':True,'allComparedMetadataMatches':all(checks.values()),
            'hostRunVerified':False,'actualRenderParityVerified':False,'mediaOpened':False,'pathsReturned':False,
            'projectModified':False}
