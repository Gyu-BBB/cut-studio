"""Explicit static normal picture opacity in a closed FCPXML 1.14 profile."""
from decimal import Decimal
from fractions import Fraction
import math,re
from xml.etree import ElementTree as ET
from urllib.parse import urlsplit

import fcpxml_import as reader
import fcpxml_export as writer

PROFILE='fcpxml-static-normal-opacity-v1'
ERROR='Unsupported or lossy FCPXML static normal opacity profile.'
VALUE=re.compile(r'(?:0(?:\.[0-9]{1,3})?|1(?:\.0{1,3})?)\Z')

def need(ok):
    if not ok:raise ValueError(ERROR)

def fraction_value(value):
    need(type(value) in (int,float) and 0<=value<=1 and math.isfinite(value))
    d=Decimal(str(value));need(not d.is_signed() and 0<=d<=1 and d*1000==(d*1000).to_integral_value())
    return d

def opacity_node(node):
    need(node.tag=='adjust-blend' and node.attrib.keys()=={'amount','mode'}
         and not len(node) and not (node.text or '').strip() and not (node.tail or '').strip()
         and node.get('mode') in ('0','0 (Normal)') and VALUE.fullmatch(node.get('amount','')) is not None)
    return float(Decimal(node.get('amount')))

def equivalent(value,expected):
    if type(value) in (int,float) and type(expected) in (int,float):
        return value==expected and (type(value)is int or math.isfinite(value)) and (type(expected)is int or math.isfinite(expected))
    if type(value) is not type(expected):return False
    if type(value)is dict:return value.keys()==expected.keys() and all(equivalent(v,expected[k]) for k,v in value.items())
    if type(value)is list:return len(value)==len(expected) and all(equivalent(a,b) for a,b in zip(value,expected,strict=True))
    return value==expected

def subset(raw,expected):
    need(type(raw)is dict and all(k in expected and equivalent(v,expected[k]) for k,v in raw.items()))

def neutral_project(raw,validate):
    """Raw loss refusal plus exact native validation (no silent normalization)."""
    required={'version','id','name','width','height','fps','tracks','assets','clips'}
    extra={'markers','exportRange','aafTimecode'}
    need(type(raw)is dict and required<=raw.keys()<=required|extra and type(raw['version'])is int and raw['version']==1
         and type(raw['id'])is str and reader.ID.fullmatch(raw['id']) and type(raw['name'])is str and 1<=len(raw['name'])<=150
         and type(raw['fps'])is int and raw['fps'] in reader.RATES and all(type(raw[k])is int for k in ('width','height'))
         and (raw['width'],raw['height']) in reader.PROFILES and raw.get('markers',[])==[] and raw.get('exportRange',{})=={})
    tracks=raw['tracks'];clips=raw['clips'];assets=raw['assets']
    need(type(tracks)is list and len(tracks)==1 and type(tracks[0])is dict and tracks[0].get('type')=='visual'
         and type(tracks[0].get('id'))is str and reader.ID.fullmatch(tracks[0]['id'])
         and type(tracks[0].get('name'))is str and 1<=len(tracks[0]['name'])<=150)
    tid=tracks[0]['id']
    need(type(clips)is list and 1<=len(clips)<=reader.MAX_CUTS and type(assets)is list and 1<=len(assets)<=reader.MAX_CUTS)
    ids=[]
    for a in assets:
        need(type(a)is dict and type(a.get('id'))is str and reader.ID.fullmatch(a['id']) and a['id'] not in ids);ids.append(a['id'])
    minimal=[];used=set();seen=set()
    for c in clips:
        keys={'id','trackId','kind','assetId','start','duration','sourceIn'}
        need(type(c)is dict and keys<=c.keys() and type(c['id'])is str and reader.ID.fullmatch(c['id']) and c['id'] not in seen
             and c['trackId']==tid and c['kind']=='video' and c['assetId'] in ids)
        seen.add(c['id']);used.add(c['assetId'])
        for k in ('start','duration','sourceIn'):
            need(type(c[k]) in (int,float) and 0<=c[k]<=1800 and math.isfinite(c[k]))
            n=writer._frames(c[k],raw['fps'],k);need(c[k]==n/raw['fps'])
        need(c['duration']>0 and type(c.get('volume',1)) in (int,float) and c.get('volume',1)==1)
        fraction_value(c.get('opacity',1))
        minimal.append({**{k:c[k] for k in keys},'opacity':c.get('opacity',1),'volume':1})
    need(used==set(ids))
    base={k:raw[k] for k in required-{'tracks','clips','assets'}}
    base.update(tracks=[{'id':tid,'type':'visual','name':tracks[0]['name']}],clips=minimal,assets=[{'id':aid} for aid in ids])
    if 'aafTimecode' in raw:base['aafTimecode']=raw['aafTimecode']
    expected=validate(base);actual=validate(raw)
    need(equivalent(actual,expected))
    for key in required-{'tracks','clips','assets'}:need(equivalent(raw[key],expected[key]))
    for key in extra&raw.keys():need(key in expected and equivalent(raw[key],expected[key]))
    need(len(expected['tracks'])==1 and len(expected['clips'])==len(clips) and len(expected['assets'])==len(assets))
    subset(tracks[0],expected['tracks'][0])
    for c,n in zip(clips,expected['clips'],strict=True):subset(c,n)
    for a,n in zip(assets,expected['assets'],strict=True):subset(a,n)
    need(all(a.get('type')=='video' and a.get('hasAudio') is False and (a.get('width'),a.get('height'))==(actual['width'],actual['height']) for a in actual['assets']))
    return actual

def export(payload,read_asset,inspect,validate):
    need(type(payload)is dict and payload.keys()=={'profile','project'} and payload['profile']==PROFILE)
    p=neutral_project(payload['project'],validate)
    ordered=sorted(p['clips'],key=lambda c:c['start'])
    neutral={**p,'clips':[dict(c,opacity=1) for c in p['clips']]}
    sources={}
    def verified_asset(aid):
        a,path=read_asset(aid)
        need(a.get('type')=='video' and a.get('id')==aid and a.get('hasAudio') is False and (a.get('width'),a.get('height'))==(p['width'],p['height']))
        need(path not in sources or sources[path]['id']==aid);sources[path]=a
        return a,path
    def verified_probe(path):
        data=inspect(path);streams=data.get('streams')
        need(type(streams)is list and len(streams)==1 and streams[0].get('codec_type')=='video'
             and streams[0].get('field_order')=='progressive' and streams[0].get('sample_aspect_ratio')=='1:1'
             and writer._as_fraction(streams[0].get('duration')) is not None)
        v=streams[0];a=sources[path];tb=writer._as_fraction(v.get('time_base'));ts=v.get('duration_ts')
        need(tb is not None and tb>0 and type(ts)is int and ts>0)
        duration=tb*ts;frames=duration*p['fps'];stored=a.get('duration')
        need(frames.denominator==1 and type(stored) in (int,float) and 0<stored<=86400 and math.isfinite(stored)
             and abs(duration-Fraction(str(stored)))<=Fraction(1,1_000_000)
             and abs(duration-writer._as_fraction(v['duration']))<=Fraction(1,1_000_000))
        return data
    result=writer.export_fcpxml(neutral,verified_asset,verified_probe,preserve_ndf_origin='aafTimecode' in p)
    need(all(not result[k] for k in ('omittedClips','omittedEffects','omittedMarkers','omittedAudioCuts','ignoredRange','omittedAudioEdits')))
    root=reader._parse(result['xml']);spine=root.find('./library/event/project/sequence/spine')
    spine.set('name',p['tracks'][0]['name'])
    nodes=spine.findall('asset-clip');need(len(nodes)==len(ordered))
    for node,clip in zip(nodes,ordered,strict=True):
        d=fraction_value(clip['opacity'])
        if d!=1:ET.SubElement(node,'adjust-blend',amount=format(d,'f'),mode='0')
    ET.indent(root)
    xml='<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n'+ET.tostring(root,encoding='unicode')+'\n'
    shape,track,ops,_=strict_xml(xml)
    need(shape.find('./library/event/project').get('name')==p['name'] and track==p['tracks'][0]['name'] and ops==[c['opacity'] for c in ordered])
    resource_map(shape,{a['id']:(a,path) for path,a in sources.items()},(p['width'],p['height']))
    return {**result,'xml':xml,'profile':PROFILE,'opacityCuts':sum(o!=1 for o in ops),'hostVerified':False}

def shell(node,attrs,children=None):
    need(node is not None and set(node.attrib)==set(attrs) and not (node.text or '').strip() and not (node.tail or '').strip())
    if children is not None:need([c.tag for c in node]==children)

def strict_xml(text):
    """Closed wire shape; no inherited audio, metadata or unsupported edits."""
    need(type(text)is str and '<!--' not in text)
    body=re.sub(r"\A<\?xml\s+version=[\"']1\.0[\"']\s+encoding=[\"']UTF-8[\"']\s*\?>",'',text,count=1,flags=re.I)
    need('<?' not in body)
    root=reader._parse(text);shell(root,('version',),['resources','library']);need(root.get('version')=='1.14')
    resources,library=root;shell(resources,());shell(library,(),['event'])
    event=library[0];shell(event,('name',),['project']);need(event.get('name')=='Cut Studio')
    p=event[0];shell(p,('name',),['sequence']);need(0<len(p.get('name',''))<=150)
    seq=p[0];shell(seq,('format','duration','tcStart','tcFormat'),['spine']);need(seq.get('tcFormat')=='NDF')
    spine=seq[0];shell(spine,('name',));need(0<len(spine.get('name',''))<=150)
    formats={};assets={}
    for n in resources:
        ident=n.get('id','');need(reader.ID.fullmatch(ident) and ident not in formats and ident not in assets)
        if n.tag=='format':
            shell(n,('id','frameDuration','width','height'),[]);formats[ident]=n
        else:
            need(n.tag=='asset');shell(n,('id','name','start','duration','hasVideo','hasAudio','format'),['media-rep'])
            need(n.get('start')=='0s' and n.get('hasVideo')=='1' and n.get('hasAudio')=='0' and 0<len(n.get('name',''))<=150)
            media=n[0];shell(media,('kind','src'),[]);src=media.get('src','')
            need(media.get('kind')=='original-media' and src.startswith('file:///') and 0<len(src)<=4096)
            u=urlsplit(src);need(u.scheme=='file' and not u.netloc and not u.query and not u.fragment and reader._name(src,url=True))
            assets[ident]=n
    need(1<=len(assets)<=reader.MAX_CUTS and len(formats)==1 and seq.get('format') in formats)
    fmt=formats[seq.get('format')];fps=reader.frame_rate(fmt,'opacity sequence');dims=(fmt.get('width'),fmt.get('height'));need(all(type(v)is str and re.fullmatch('[0-9]{2,4}',v) for v in dims) and tuple(map(int,dims)) in reader.PROFILES)
    need(all(f.attrib.keys()==fmt.attrib.keys() and reader.frame_rate(f,'opacity source')==fps and (f.get('width'),f.get('height'))==dims for f in formats.values()))
    need(all(reader.frame_exact(reader.rational(a.get('duration'),'source duration'),fps,'source duration')>0 for a in assets.values()))
    need(all(a.get('format') in formats for a in assets.values()) and set(formats)=={seq.get('format'),*(a.get('format') for a in assets.values())})
    # Canonical sequence with explicit gaps; no missing intervals or tails.
    origin=reader.frame_exact(reader.rational(seq.get('tcStart'),'origin'),fps,'origin')
    end=origin;ops=[];used=set();previous_gap=False
    for n in spine:
        if n.tag=='gap':
            need(not previous_gap);previous_gap=True
            shell(n,('name','offset','start','duration'),[]);need(n.get('name')=='Gap' and n.get('start')=='0s')
        else:
            previous_gap=False
            need(n.tag=='asset-clip');shell(n,('ref','name','offset','start','duration','srcEnable'))
            a=assets.get(n.get('ref'));need(a is not None and n.get('name')==a.get('name') and n.get('srcEnable')=='video' and len(n)<=1)
            used.add(n.get('ref'));ops.append(opacity_node(n[0]) if len(n) else 1.)
            if len(n):n.remove(n[0])
        at=reader.frame_exact(reader.rational(n.get('offset'),'offset'),fps,'offset')
        length=reader.frame_exact(reader.rational(n.get('duration'),'duration'),fps,'duration')
        need(at==end and length>0);end+=length
    need(used==set(assets) and 1<=len(ops)<=reader.MAX_CUTS and spine[-1].tag=='asset-clip'
         and end-origin==reader.frame_exact(reader.rational(seq.get('duration'),'sequence duration'),fps,'sequence duration'))
    return root,spine.get('name'),ops,(int(dims[0]),int(dims[1]))

def resource_map(root,registered,dims):
    used=set()
    for resource in root.findall('./resources/asset'):
        key=reader._name(resource.find('media-rep').get('src'),url=True)
        matches=[a for a,path in registered.values() if key in (reader._name(a.get('name')),reader._name(path.name))]
        need(len(matches)==1 and (matches[0].get('width'),matches[0].get('height'))==dims
             and matches[0]['id'] not in used and resource.get('name')==writer._label(matches[0].get('name'),'영상'))
        used.add(matches[0]['id'])
        duration=matches[0].get('duration')
        need(type(duration) in (int,float) and 0<duration<=86400 and math.isfinite(duration)
             and abs(Fraction(str(duration))-reader.rational(resource.get('duration'),'source duration'))<=Fraction(1,1_000_000))

def import_project(payload,read_asset,validate):
    need(type(payload)is dict and payload.keys()=={'profile','xml','assetIds'} and payload['profile']==PROFILE)
    root,track,ops,dims=strict_xml(payload['xml'])
    ids=payload['assetIds'];need(type(ids)is list and 1<=len(ids)<=500 and all(type(i)is str and reader.ID.fullmatch(i) for i in ids) and len(ids)==len(set(ids)))
    registered={}
    def selected(aid):
        if aid not in registered:
            a,path=read_asset(aid)
            need(a.get('id')==aid and a.get('type')=='video' and a.get('hasAudio') is False)
            registered[aid]=(a,path)
        return registered[aid]
    for aid in ids:selected(aid)
    resource_map(root,registered,dims)
    def restore(p):
        need(len(p['tracks'])==1 and len(p['clips'])==len(ops) and p['name']==root.find('./library/event/project').get('name'))
        q={**p,'tracks':[dict(p['tracks'][0],name=track)],'clips':[dict(c,opacity=o,volume=1) for c,o in zip(p['clips'],ops,strict=True)]}
        return neutral_project(q,validate)
    result=reader.import_fcpxml({'xml':ET.tostring(root,encoding='unicode'),'assetIds':ids,'preserveNdfOrigin':True},selected,restore)
    need(result['audioCuts']==0 and all(v==0 for k,v in result['warnings'].items() if k!='explicitGaps'))
    need([c['opacity'] for c in result['project']['clips']]==ops)
    return {**result,'profile':PROFILE,'opacityCuts':sum(o!=1 for o in ops),'hostVerified':False,'projectSaved':False}
