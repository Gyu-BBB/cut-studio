"""Strict elementary native picture-cut handoff. Never execute MLT or expose a source path."""
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path
import mlt_elementary_import as m
from otio_export import PLAIN_KEYS, DEFAULTS

MAX_REQUEST=256*1024
ERROR='Unsupported elementary MLT export or selected source.'
PROJECT_KEYS={'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange'}

def need(ok):
    if not ok:raise ValueError(ERROR)

def frame(value,fps):
    need(type(value) in (int,float) and math.isfinite(value) and 0<=value<=1800)
    v=value*fps;n=round(v);need(abs(v-n)<=1e-6);return n

def same_default(a,b):
    return ((type(a) in (int,float) and type(b) in (int,float) and a==b)
            or (type(a) is type(b) and a==b))

def plan(raw):
    need(type(raw)is bytes and 0<len(raw)<=MAX_REQUEST)
    obj=json.loads(raw.decode('utf-8'),object_pairs_hook=m.unique,parse_constant=lambda _:need(False))
    need(type(obj)is dict and obj.keys()=={'profile','project','mapping','acknowledged'}
         and type(obj['profile'])is str and obj['profile'] in (m.PROFILE,m.PROFILE_V2) and obj['acknowledged'] is True)
    p=obj['project'];need(type(p)is dict and not p.keys()-PROJECT_KEYS and p.get('version')==1 and type(p['version'])is int)
    w,h,fps=(p[k] for k in ('width','height','fps'))
    form=obj['profile'];dar_num,dar_den=m.profile_aspect(form,w,h,fps)
    need(type(p.get('markers',[]))is list and not p.get('markers') and type(p.get('exportRange',{}))is dict and not p.get('exportRange'))
    tracks=p['tracks'];need(type(tracks)is list and len(tracks)==1)
    t=tracks[0];need(type(t)is dict and not t.keys()-{'id','name','type','muted','locked','syncRipple','audioGainDb','audioSolo','editOff','insertTarget'} and t.get('type')=='visual')
    ident=t.get('id');need(type(ident)is str and m.ASSET.fullmatch(ident))
    need(all(same_default(t.get(k,v),v) for k,v in {'muted':False,'locked':False,'syncRipple':False,'audioGainDb':0,'audioSolo':False}.items()))
    clips=p['clips'];need(type(clips)is list and 1<=len(clips)<=m.MAX_CUTS)
    timed=[];clip_ids=set();source_ids=set()
    for c in clips:
        need(type(c)is dict and PLAIN_KEYS<=c.keys() and not c.keys()-PLAIN_KEYS-DEFAULTS.keys()
             and c['trackId']==ident and c['kind']=='video' and all(same_default(c.get(k,v),v) for k,v in DEFAULTS.items()))
        aid,cid=c['assetId'],c['id'];need(all(type(v)is str and m.ASSET.fullmatch(v) for v in (aid,cid)) and cid not in clip_ids)
        clip_ids.add(cid);source_ids.add(aid)
        a,b,d=(frame(c[k],fps) for k in ('start','sourceIn','duration'))
        need(d>0 and a+d<=1800*fps and b+d<=m.MAX_SOURCE_FRAMES)
        timed.append((a,b,d,aid))
    need(1<=len(source_ids)<=m.MAX_SOURCES)
    cursor=0
    for a,b,d,aid in sorted(timed):
        need(a>=cursor);cursor=a+d
    assets=p['assets'];need(type(assets)is list and len(assets)==len(source_ids))
    declared=set()
    for asset in assets:
        need(type(asset)is dict and type(asset.get('id'))is str and asset['id'] in source_ids and asset['id'] not in declared)
        declared.add(asset['id'])
    rows=obj['mapping'];need(type(rows)is list and len(rows)==len(source_ids))
    labels={};seen=set()
    for r in rows:
        need(type(r)is dict and r.keys()=={'assetId','resource'} and type(r['assetId'])is str and r['assetId'] in source_ids and r['assetId'] not in labels)
        label=r['resource'];need(type(label)is str and m.RESOURCE.fullmatch(label) and label.casefold() not in seen)
        labels[r['assetId']]=label;seen.add(label.casefold())
    return form,w,h,fps,dar_num,dar_den,sorted(timed),labels

def export(raw,read_asset,probe,packets):
    try:
        form,w,h,fps,dar_num,dar_den,timed,labels=plan(raw)
        sources={};need(m._SCAN.acquire(blocking=False))
        try:
            for _,_,_,aid in timed:
                if aid in sources:continue
                asset,path=read_asset(aid);path=Path(path)
                need(path.is_absolute() and asset.get('id')==aid and asset.get('type')=='video' and asset.get('hasAudio') is False
                     and path.suffix.lower()==Path(labels[aid]).suffix.lower())
                def silent(path):
                    result=probe(path)
                    need(type(result)is dict and type(result.get('streams'))is list and len(result['streams'])==1
                         and type(result['streams'][0])is dict and result['streams'][0].get('codec_type')=='video')
                    if form==m.PROFILE_V2:need(result['streams'][0].get('sample_aspect_ratio')=='1:1' and result['streams'][0].get('field_order')=='progressive')
                    return result
                extent=m.clock.media_capacity(asset,path,silent,packets,fps,w,h)
                need(0<extent<=m.MAX_SOURCE_FRAMES)
                sources[aid]=(f'source{len(sources)+1}',extent)
        finally:m._SCAN.release()
        root=ET.Element('mlt')
        ET.SubElement(root,'profile',{'width':str(w),'height':str(h),'progressive':'1','sample_aspect_num':'1','sample_aspect_den':'1',
            'display_aspect_num':dar_num,'display_aspect_den':dar_den,'frame_rate_num':str(fps),'frame_rate_den':'1','colorspace':'709'})
        for aid,(sid,extent) in sources.items():
            producer=ET.SubElement(root,'producer',{'id':sid})
            for key,value in (('resource',labels[aid]),('mlt_service','avformat'),('length',str(extent)),('audio_index','-1'),('video_index','0')):
                ET.SubElement(producer,'property',{'name':key}).text=value
        playlist=ET.SubElement(root,'playlist',{'id':'timeline'});cursor=0
        for a,b,d,aid in timed:
            sid,extent=sources[aid];need(b+d<=extent)
            if a>cursor:ET.SubElement(playlist,'blank',{'length':str(a-cursor)})
            ET.SubElement(playlist,'entry',{'producer':sid,'in':str(b),'out':str(b+d-1)})
            cursor=a+d
        data=ET.tostring(root,encoding='utf-8')
        report=m.parse(data,form)
        return {'profile':form,'xml':data.decode('utf-8'),'projectSha256':m.sha(data),'cuts':len(timed),
                'gapCount':report['gapCount'],'frames':cursor,'sourceCount':len(sources),'selectedSourceClockVerified':True,
                'sourceLabelsOperatorDeclared':True,'originalPathsUsed':False,'projectSaved':False,'hostVerified':False,'renderParityVerified':False}
    except (ValueError,OSError,UnicodeError,TypeError,KeyError,ArithmeticError,RecursionError):raise ValueError(ERROR) from None
