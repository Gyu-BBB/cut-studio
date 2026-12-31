"""Write Cut Studio timelines as one native Kdenlive project (document version 1.1).

Every timeline becomes a Kdenlive sequence.  A picture clip with sound is written the way
Kdenlive stores it: a video part and an audio part on a paired audio track, joined in a group.
"""
from __future__ import annotations
import json
import math
import re
import uuid
from xml.etree import ElementTree as ET

import kdenlive_effect_stack as stock
import title_typography
from kdenlive_format import INTERNAL,Curve,Losses,add,animate,clock,number,put,rough,title_document

OVERLAP='‘{}’ 트랙의 {:.2f}초에 전환 없이 겹친 클립이 있어요. 겹친 곳에 전환을 넣거나 클립을 옮긴 뒤 내보내세요.'
EMPTY='내보낼 클립이 없어요. 타임라인에 클립을 먼저 놓으세요.'
SILENT_DB=-100
CATEGORIES=('#9b59b6','#3daee9','#1abc9c','#1cdc9a','#c9ce3b','#fdbc4b','#f39c1f','#f47750','#da4453')

# Clip fields this writer turns into Kdenlive data.  Anything else that is set is reported.
CARRIED={'id','trackId','kind','assetId','start','duration','sourceIn','x','y','scale','opacity','rotation','volume','brightness',
    'endX','endY','fadeIn','fadeOut','audioFadeIn','audioFadeOut','motionKeys','transformKeys','transition','audioCrossfade','effects',
    'text','fontSize','fontFamily','textAlign','lineSpacing','color','ratePercent','reverseVideo','reverseAudio',
    'audioDetached','audioFromVideo','avOriginId','avPeerId','nested'}
NEUTRAL={'contrast':1,'saturation':1,'blendMode':'normal','cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0,'maskShape':'none'}
FIELD_LABELS={'contrast':('대비','Contrast'),'saturation':('채도','Saturation'),'blendMode':('혼합 모드','Blend mode'),
    'cropLeft':('자르기','Crop'),'cropRight':('자르기','Crop'),'cropTop':('자르기','Crop'),'cropBottom':('자르기','Crop'),
    'maskShape':('마스크','Mask'),'maskCompound':('마스크','Mask'),'lutId':('LUT','LUT'),'trackMatte':('트랙 매트','Track matte'),
    'stabilization':('흔들림 보정','Stabilisation'),'audioFX':('오디오 효과','Audio effects'),'speedCurve':('속도 곡선','Speed curve'),
    'freezeAt':('정지 프레임','Freeze frame'),'frameInterpolation':('프레임 보간','Frame interpolation'),
    'multicamGroup':('멀티캠 앵글','Multicam angles'),'layerShadow':('레이어 그림자','Layer shadow'),
    'layerOutline':('레이어 테두리','Layer outline'),'layerGloss':('레이어 광택','Layer gloss'),
    'volumeKeys':('볼륨 키프레임','Volume keyframes'),'captionStyle':('자막 스타일','Caption style'),'captionLayer':('자막 레이어','Caption layer')}
TRACK_LABELS={'audioSolo':('솔로','Solo'),'trackEffects':('트랙 효과','Track effects'),'editOff':('편집 대상 트랙 설정','Edit target setting'),
    'insertTarget':('편집 대상 트랙 설정','Edit target setting')}
# These only exist together with another field that is reported, or only help editing here.
DEPENDENT={'maskX','maskY','maskWidth','maskHeight','maskFeather','maskInvert','maskPath','maskKeys','maskSimilarity','maskFrameEdits',
    'maskSourceSpan','lutName','curveHold','curveAudio'}
ROOT={'version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange'}
ROOT_LABELS={'clipGroups':None,'mediaBin':('미디어 보관함 폴더','Media bin folders'),'projectNotes':('프로젝트 노트','Project notes'),
    'projectMetadata':('작성자·설명·저작권','Author, description and copyright'),'subclips':('서브클립','Subclips'),
    'trackAdjustment':('트랙 보정 레이어','Track adjustment layer'),'trackColorAdjustment':('트랙 색 보정','Track colour adjustment'),
    'stillWorkingColor':('정지 이미지 작업 색상','Still working colour'),'aafTimecode':('시작 타임코드','Start timecode'),
    'edlExchange':('EDL 원본 정보','EDL source data'),'aafReferenceBinding':('AAF 원본 정보','AAF source data'),
    'binEffects':('소스 효과','Source effects'),'masterEffects':('마스터 효과','Master effects'),
    'binMetadata':('미디어 태그·별점·설명','Media tags, ratings and descriptions'),'binSubclips':('미디어 빈 서브클립','Bin subclips'),
    'captionStyles':('자막 스타일','Caption styles'),'markerCategories':('마커 분류','Marker categories'),
    'sourceMarkers':('원본 마커','Source markers'),'trackPaths':('추적 경로','Tracking paths')}


def sequence_uuid(value):
    return '{'+str(uuid.uuid5(uuid.NAMESPACE_URL,'cut-studio:'+value))+'}'


def frame(seconds,fps):
    return math.floor(seconds*fps+.5+1e-8)


def decibels(volume):
    return SILENT_DB if volume<=0 else 20*math.log10(volume)


class Writer:
    def __init__(self,name,width,height,fps,sources,losses,root='',effect_names=()):
        self.name,self.width,self.height,self.fps,self.sources,self.losses=name,width,height,fps,sources,losses
        self.count={};self.bin={};self.titles=[];self.sequences={};self.effect_names=dict(effect_names)
        self.doc=ET.Element('mlt',{'LC_NUMERIC':'C','producer':'main_bin','version':'7.28.0','root':root})
        divisor=math.gcd(width,height)
        ET.SubElement(self.doc,'profile',{'description':f'{width}x{height} {fps} fps','width':str(width),'height':str(height),
            'progressive':'1','sample_aspect_num':'1','sample_aspect_den':'1','display_aspect_num':str(width//divisor),
            'display_aspect_den':str(height//divisor),'frame_rate_num':str(fps),'frame_rate_den':'1','colorspace':'709'})

    def clock(self,value):
        return clock(value,self.fps)

    def ident(self,kind):
        value=self.count.get(kind,0);self.count[kind]=value+1
        return f'{kind}{value}'

    def reserve(self,key):
        """Bin number shared by the bin entry and every timeline use of one source."""
        return self.bin.setdefault(key,len(self.bin)+3)     # 1 is the root, 2 the sequence folder.

    # -- Sources ----------------------------------------------------------------
    def length(self,asset_id):
        return max(1,math.floor(self.sources[asset_id]['duration']*self.fps+1e-6))

    def media(self,asset_id,length,rate=100):
        source=self.sources[asset_id];still=source['type']=='image'
        kind='producer' if still or rate!=100 else 'chain'
        node=ET.SubElement(self.doc,kind,{'id':self.ident(kind),'in':self.clock(0),'out':self.clock(length-1)})
        put(node,{'length':length,'eof':'pause'})
        if still:put(node,{'resource':source['path'],'ttl':25,'aspect_ratio':1,'progressive':1,'seekable':1,'mlt_service':'qimage'})
        elif rate==100:put(node,{'resource':source['path'],'mlt_service':'avformat-novalidate','seekable':1})
        else:
            speed=number(rate/100)
            put(node,{'resource':f'{speed}:{source["path"]}','mlt_service':'timewarp','warp_speed':speed,'warp_resource':source['path'],
                      'warp_pitch':0,'seekable':1})
        self.describe(node,asset_id,source['name'])
        return node

    def describe(self,node,key,name):
        put(node,{'kdenlive:id':self.reserve(key),'kdenlive:control_uuid':sequence_uuid('bin:'+str(key)),'kdenlive:clipname':name,'kdenlive:folderid':-1})
        source=self.sources.get(key)
        if source and source.get('hash'):put(node,{'kdenlive:file_hash':source['hash'],'kdenlive:file_size':source['size']})

    def title(self,clip,length):
        node=ET.SubElement(self.doc,'producer',{'id':self.ident('producer'),'in':self.clock(0),'out':self.clock(length-1)})
        put(node,{'length':length,'eof':'pause','resource':'','progressive':1,'aspect_ratio':1,'seekable':1,'mlt_service':'kdenlivetitle',
            'kdenlive:duration':length,'xmldata':title_document(clip,self.width,self.height,length),'force_reload':0,
            'meta.media.width':self.width,'meta.media.height':self.height})
        self.describe(node,'title:'+clip['id'],(clip['text'].strip().split('\n')[0] or '제목')[:60])
        return node

    # -- Filters ----------------------------------------------------------------
    def filter(self,parent,service,name,first,last,values):
        node=ET.SubElement(parent,'filter',{'id':self.ident('filter'),'in':self.clock(first),'out':self.clock(last)})
        put(node,{**values,'mlt_service':service,'kdenlive_id':name,'kdenlive:collapsed':0})

    def picture(self,entry,clip,first,length):
        w,h=self.width,self.height;last=first+length-1;keys=clip.get('transformKeys') or {};name=self.label(clip)
        motion=clip.get('motionKeys') or []
        if not motion and any(clip.get('end'+axis.upper()) is not None for axis in 'xy'):
            end={axis:clip.get('end'+axis.upper()) for axis in 'xy'}
            motion=[{'t':t,'ease':'linear',**{a:clip[a] if t==0 or end[a] is None else end[a] for a in 'xy'}} for t in (0,1)]
        x,y=(Curve(motion,axis,length,clip[axis]) for axis in 'xy')
        scale,rotation,opacity=(Curve(keys.get(key),'v',length,clip[key]) for key in ('scale','rotation','opacity'))
        still=f'{self.clock(0)}='
        if clip['brightness']:
            self.filter(entry,'brightness','brightness',first,last,{'level':still+number(1+clip['brightness'])})
        for effect in clip.get('effects') or []:self.effect(entry,effect,first,last,name)
        layers=self.layers(x,y,scale,opacity,length);turn=animate((rotation,),self.fps,lambda at:number(rotation.at(at),4),self.losses,name)
        for index,layer in enumerate(layers):
            box=animate(layer,self.fps,lambda at:self.rectangle(layer,at),self.losses,name)
            angle=turn if index==len(layers)-1 else still+'0'
            if box!=f'{still}0 0 {w} {h} 1' or angle!=still+'0':
                self.filter(entry,'qtblend','qtblend',first,last,{'rect':box,'rotation':angle,'rotate_center':1,'compositing':0,'distort':0})
        fade=lambda key:frame(clip[key],self.fps)
        if fade('fadeIn'):
            self.filter(entry,'brightness','fade_from_black',first,first+fade('fadeIn'),{'level':1,'alpha':'0=0;-1=1'})
        if fade('fadeOut'):
            self.filter(entry,'brightness','fade_to_black',last-fade('fadeOut'),last,{'level':1,'alpha':'0=1;-1=0'})

    def rectangle(self,layer,at):
        x,y,size,opacity=(curve.at(at) for curve in layer);w,h=self.width,self.height
        return ' '.join(number(v,4) for v in (x*w-w*size/2,y*h-h*size/2,w*size,h*size,opacity))

    def layers(self,x,y,scale,opacity,length):
        """One Transform effect, or several when the properties have keys no common curve can hold.

        Size may only be split from the position while the picture stays inside the frame,
        because each effect passes a frame-sized picture on.
        """
        if not rough((x,y,scale,opacity)):return [(x,y,scale,opacity)]
        middle,full=(Curve(None,'v',length,value) for value in (.5,1))
        rest=[(x,y,scale,full)]
        if rough(rest[0]) and max(key[1] for key in scale.keys)<=1:rest=[(middle,middle,scale,full),(x,y,full,full)]
        return [(middle,middle,full,opacity)]+rest

    def effect(self,entry,effect,first,last,name):
        kind=effect['type']
        try:source=stock.write({'purpose':'visual','name':'clip','effects':[{**effect,'enabled':True}]})
        except ValueError:
            self.losses.add('effect',name,label=(self.effect_names.get(kind,kind),kind));return
        node=ET.fromstring(source).find('effect')
        values={p.get('name'):p.text for p in node}
        if effect.get('enabled') is False:values['disable']=1
        self.filter(entry,node.get('id'),node.get('id'),first,last,values)

    def sound(self,entry,clip,first,length):
        last=first+length-1;common={'window':75,'max_gain':'20dB','channel_mask':-1}
        if clip['volume']!=1:
            self.filter(entry,'volume','volume',first,last,{**common,'level':f'{self.clock(0)}={number(decibels(clip["volume"]),4)}'})
        fade=lambda key:frame(clip[key],self.fps)
        if fade('audioFadeIn'):self.filter(entry,'volume','fadein',first,first+fade('audioFadeIn'),{**common,'gain':0,'end':1})
        if fade('audioFadeOut'):self.filter(entry,'volume','fadeout',last-fade('audioFadeOut'),last,{**common,'gain':1,'end':0})

    # -- Tracks -----------------------------------------------------------------
    def label(self,clip):
        if clip.get('nested'):return self.sequences[clip['nested']]['name']
        return (clip.get('text') or '').strip().split('\n')[0][:40] or self.sources.get(clip.get('assetId'),{}).get('name') or clip['id']

    def survey(self,clip):
        """Report every setting of a clip that the file will not contain."""
        name=self.label(clip);seen=set()
        for key,value in clip.items():
            if key in CARRIED or key in DEPENDENT or value is None or value is False or value==[] or value=={} or value==NEUTRAL.get(key):continue
            label=FIELD_LABELS.get(key,(key,key))
            if label not in seen:seen.add(label);self.losses.add('field',name,label=label)
        keys=clip.get('transformKeys') or {}
        for key in keys:
            if key not in ('scale','rotation','opacity'):self.losses.add('field',name,label=('키프레임 '+key,'Keyframes: '+key))
        if clip['kind']=='text':self.losses.add('title-metrics',name)

    def lanes(self,track,clips):
        """Kdenlive's two playlists per track: overlapping neighbours alternate."""
        rows=[];mixes=[];lane=0;ends=[0,0]
        for clip in sorted(clips,key=lambda c:c['start']):
            start,length=frame(clip['start'],self.fps),max(1,frame(clip['duration'],self.fps))
            if clip.get('nested'):length=self.inside(clip,length)
            previous=rows[-1] if rows else None
            overlap=previous['start']+previous['length']-start if previous else 0
            if overlap>0:
                hint=clip.get('transition') or clip.get('audioCrossfade') or {}
                if hint.get('fromId')!=previous['clip']['id'] or overlap>=length or start<=previous['start'] or ends[1-lane]>start:
                    raise ValueError(OVERLAP.format(track['name'],clip['start']))
                if hint.get('kind') not in ('dissolve','gain','power') or hint.get('overlapDuration',hint['duration'])!=hint['duration']:
                    self.losses.add('transition',self.label(clip))
                lane=1-lane;mixes.append((start,overlap,lane))
            else:lane=0
            rows.append({'clip':clip,'start':start,'length':length,'lane':lane});ends[lane]=start+length
        return rows,mixes

    def inside(self,clip,length):
        """Length of a nested clip, which cannot run past the end of its sequence."""
        rest=self.sequences[clip['nested']]['frames']-frame(clip['sourceIn'],self.fps)
        if rest<1:raise ValueError(f'중첩한 시퀀스 ‘{self.label(clip)}’가 {clip["start"]:.2f}초 클립보다 짧아요. 클립을 줄이거나 지운 뒤 내보내세요.')
        if rest<length:self.losses.add('range',self.label(clip))
        return min(rest,length)

    def place(self,row,producers,lane_key,*,audio):
        """Timeline producer, first frame inside it, and the finished clip entry."""
        clip,length=row['clip'],row['length'];fps=self.fps
        rate=-100 if clip.get('reverseVideo') else clip.get('ratePercent',100)
        if clip['kind']=='text':
            node=self.title(clip,length);first=0;self.titles.append((clip,length));key='title:'+clip['id']
        elif clip.get('nested'):
            node=self.sequences[clip['nested']]['node'];first=frame(clip['sourceIn'],fps);key='sequence:'+clip['nested']
            if rate!=100:self.losses.add('speed',self.label(clip))
        else:
            key=clip['assetId'];total=self.length(key) if self.sources[key]['type']!='image' else None
            source=frame(clip['sourceIn'],fps)
            if total is None:first=0;extent=length
            elif rate<0:first=max(0,total-source-length);extent=total
            else:
                first=round(source*100/rate);extent=max(1,total*100//rate)
                if first*rate!=source*100:self.losses.add('speed-start',self.label(clip))
            slot=(key,rate,lane_key,row['lane'],length if total is None else 0)
            if slot not in producers:
                producers[slot]=self.media(key,max(extent,first+length),rate)
                put(producers[slot],{'set.test_audio':0 if audio else 1,'set.test_image':1 if audio else 0})
            node=producers[slot]
        entry=ET.Element('entry',{'producer':node.get('id'),'in':self.clock(first),'out':self.clock(first+length-1)})
        put(entry,{'kdenlive:id':self.reserve(key)})
        if audio:self.sound(entry,clip,first,length)
        else:self.picture(entry,clip,first,length)
        return entry

    def track(self,track,rows,mixes,producers,*,audio,paired=False):
        entries=[(row,self.place(row,producers,(track['id'],audio),audio=audio)) for row in rows]
        lists=[]
        for lane in (0,1):
            node=ET.SubElement(self.doc,'playlist',{'id':self.ident('playlist')});cursor=0
            if audio:put(node,{'kdenlive:audio_track':1})
            for row,entry in entries:
                if row['lane']!=lane:continue
                if row['start']>cursor:ET.SubElement(node,'blank',{'length':self.clock(row['start']-cursor)})
                node.append(entry);cursor=row['start']+row['length']
            lists.append(node.get('id'))
        end=max([row['start']+row['length'] for row in rows],default=1)
        node=ET.SubElement(self.doc,'tractor',{'id':self.ident('tractor'),'in':self.clock(0),'out':self.clock(end-1)})
        if audio:put(node,{'kdenlive:audio_track':1})
        # An unnamed audio track is the sound of its picture track; a named one was a track of its own.
        put(node,{'kdenlive:trackheight':67,'kdenlive:timeline_active':1,'kdenlive:collapsed':0,
                  'kdenlive:track_name':'' if paired else track['name']})
        if track.get('locked'):put(node,{'kdenlive:locked_track':1})
        for ref in lists:ET.SubElement(node,'track',{'hide':'video' if audio else 'audio','producer':ref})
        for start,overlap,lane in mixes:
            mix=ET.SubElement(node,'transition',{'id':self.ident('transition'),'in':self.clock(start),'out':self.clock(start+overlap)})
            put(mix,{'a_track':0,'b_track':1})
            if audio:put(mix,{'start':-1,'accepts_blanks':1,'mlt_service':'mix','kdenlive_id':'mix'})
            else:put(mix,{'factory':'loader','softness':0,'alpha_over':1,'fix_background_alpha':1,'mlt_service':'luma','kdenlive_id':'luma'})
            put(mix,{'reverse':0 if lane else 1,'kdenlive:mixcut':overlap//2})
        if audio:self.internal_audio(node,track.get('audioGainDb',0))
        return node.get('id'),end

    def internal_audio(self,node,gain=0,meter=True):
        volume=add(node,'filter',{'id':self.ident('filter')},window=75,max_gain='20dB',channel_mask=-1)
        if gain:put(volume,{'level':number(gain)})
        put(volume,{'mlt_service':'volume','internal_added':INTERNAL,'disable':0 if gain else 1})
        add(node,'filter',{'id':self.ident('filter')},channel=-1,mlt_service='panner',internal_added=INTERNAL,start=.5,disable=1)
        if meter:add(node,'filter',{'id':self.ident('filter')},iec_scale=0,mlt_service='audiolevel',dbpeak=1,disable=1)

    # -- Sequences --------------------------------------------------------------
    def sequence(self,project):
        """Add one timeline.  Returns ``(track name, SRT text)`` for each caption track."""
        captions=[]
        by_track={track['id']:[] for track in project['tracks']}
        for clip in project['clips']:by_track[clip['trackId']].append(clip)
        for key,value in project.items():
            if key in ROOT or not value:continue
            label=ROOT_LABELS.get(key,(key,key))
            if label:self.losses.add('root',project['name'],label=label)
        plans=[]
        for track in project['tracks']:
            clips=by_track[track['id']]
            if track.get('role')=='caption':
                if clips:
                    captions.append((track['name'],srt(clips)));self.losses.add('captions',track['name'])
                continue
            for clip in clips:self.survey(clip)
            for key in track:
                if key not in ('id','name','type','muted','locked','syncRipple','audioGainDb','audioSolo') or key=='audioSolo' and track[key]:
                    self.losses.add('track',track['name'],label=TRACK_LABELS.get(key,(key,key)))
            rows,mixes=self.lanes(track,clips)
            plans.append((track,rows,mixes))
        # A reversed clip is silent here unless its sound is reversed too.
        loud=lambda c:c['kind']=='video' and not c.get('audioDetached') and (not c.get('reverseVideo') or c.get('reverseAudio')) and (
            self.sequences[c['nested']]['audio'] if c.get('nested') else self.sources[c['assetId']]['hasAudio'])
        visual=[plan for plan in plans if plan[0]['type']=='visual']
        sounds=[]
        for track,rows,mixes in visual:
            heard=[row for row in rows if loud(row['clip'])];ids={(row['start'],row['length']) for row in heard}
            if not heard:continue
            kept=[]
            for start,overlap,lane in mixes:
                pair=[row for row in heard if row['start']==start or row['start']+row['length']==start+overlap]
                if len(pair)==2:kept.append((start,overlap,lane));self.losses.add('mix-audio',track['name'])
            sounds.append((track,heard,kept,True))
        sounds+=[(track,rows,mixes,False) for track,rows,mixes in plans if track['type']=='audio']
        if not visual and not sounds:visual=[({'id':'empty','name':'영상 1','type':'visual'},[],[])]      # Only caption tracks.
        producers={};order=[];end=1
        for track,rows,mixes,paired in reversed(sounds):
            ref,last=self.track(track,rows,mixes,producers,audio=True,paired=paired);end=max(end,last)
            order.append((ref,'both' if track.get('muted') else 'video',track,rows,True))
        for track,rows,mixes in visual:
            ref,last=self.track(track,rows,mixes,producers,audio=False);end=max(end,last)
            order.append((ref,'both' if track.get('muted') else 'audio',track,rows,False))
        self.compose(project,order,end)
        return captions

    def compose(self,project,order,end):
        uid=sequence_uuid(project['id']);key='sequence:'+project['id'];number_=self.reserve(key)
        black=add(self.doc,'producer',{'id':self.ident('producer'),'in':self.clock(0),'out':self.clock(end-1)},length=2147483647,
            eof='continue',resource='black',aspect_ratio=1,mlt_service='color',kdenlive__playlistid='black_track',mlt_image_format='rgba')
        put(black,{'set.test_audio':0})
        node=ET.SubElement(self.doc,'tractor',{'id':uid,'in':self.clock(0),'out':self.clock(end-1)})
        audio=sum(row[4] for row in order);zone=project.get('exportRange') or {}
        zone_in,zone_out=(frame(zone[k],self.fps) if k in zone else fallback for k,fallback in (('in',0),('out',end)))
        put(node,{'kdenlive:uuid':uid,'kdenlive:clipname':project['name'],'kdenlive:producer_type':17,'kdenlive:control_uuid':uid,
            'kdenlive:id':number_,'kdenlive:clip_type':0,'kdenlive:folderid':2,'kdenlive:duration':self.clock(end),'kdenlive:maxduration':end})
        put(node,{'kdenlive:sequenceproperties.'+name:value for name,value in {
            'hasAudio':int(audio>0),'hasVideo':int(audio<len(order)),'activeTrack':audio,'tracksCount':len(order),'tracks':len(order),
            'documentuuid':uid,'audioTarget':max(-1,audio-1),'videoTarget':audio,'disablepreview':0,'position':0,'scrollPos':0,'verticalzoom':1,
            'zoom':8,'zonein':zone_in,'zoneout':zone_out,'groups':json.dumps(self.groups(project,order),ensure_ascii=False,indent=4),
            'guides':json.dumps([{'comment':m['name'],'pos':frame(m['time'],self.fps),'type':0} for m in project['markers']],ensure_ascii=False,indent=4)}.items()})
        for marker in project['markers']:
            extra=[k for k in marker if k not in ('id','name','time') and marker[k]]
            if extra:self.losses.add('marker',marker['name'])
        ET.SubElement(node,'track',{'producer':black.get('id')})
        for ref,hide,*_ in order:ET.SubElement(node,'track',{'hide':hide,'producer':ref})
        for index,row in enumerate(order,1):
            blend=ET.SubElement(node,'transition',{'id':self.ident('transition')})
            put(blend,{'a_track':0,'b_track':index})
            if row[4]:put(blend,{'mlt_service':'mix','kdenlive_id':'mix','internal_added':INTERNAL,'always_active':1,'accepts_blanks':1,'sum':1})
            else:put(blend,{'compositing':0,'distort':0,'rotate_center':0,'mlt_service':'qtblend','kdenlive_id':'qtblend','internal_added':INTERNAL,'always_active':1})
        self.internal_audio(node,meter=False)
        self.sequences[project['id']]={'node':node,'name':project['name'],'frames':end,'audio':audio>0}

    def groups(self,project,order):
        """Kdenlive group tree: picture and sound of one clip, then the user's own groups."""
        parts={}
        for index,(_,_,_,rows,_) in enumerate(order):
            for row in rows:
                parts.setdefault(row['clip']['id'],[]).append({'data':f'{index}:{row["start"]}','leaf':'clip','type':'Leaf'})
        for clip in project['clips']:
            if clip.get('avPeerId') and clip['kind']=='video' and clip['avPeerId'] in parts:
                parts[clip['id']]+=parts.pop(clip['avPeerId'])
        nodes={key:rows[0] if len(rows)==1 else {'children':rows,'type':'AVSplit'} for key,rows in parts.items()}
        tree=[]
        for group in project.get('clipGroups') or []:
            members=[nodes.pop(m['clipId']) for m in group['members'] if m['clipId'] in nodes]
            if len(members)>1:tree.append({'children':members,'type':'Normal'})
            else:tree+=members
        return tree+[node for node in nodes.values() if node['type']!='Leaf']

    # -- Document ---------------------------------------------------------------
    def finish(self,assets,names):
        """Add the bin and return the document; ``assets`` keeps unused media in the bin too.

        ``names`` lists the sequence keys in tab order, the open one first."""
        entries=[]
        for asset_id in assets:
            node=self.media(asset_id,self.length(asset_id));entries.append((node.get('id'),self.length(asset_id)))
        for clip,length in self.titles:entries.append((self.title(clip,length).get('id'),length))
        main=ET.SubElement(self.doc,'playlist',{'id':'main_bin'});nodes=[self.sequences[key]['node'] for key in names];root=nodes[0];first=root.get('id')
        put(main,{'kdenlive:folder.-1.2':'Sequences','kdenlive:sequenceFolder':2})
        put(main,{'kdenlive:docproperties.'+key:value for key,value in {
            'activetimeline':first,'audioChannels':2,'binsort':100,'documentid':str(int(uuid.uuid5(uuid.NAMESPACE_URL,first))%10**13),
            'enableTimelineZone':0,'enableexternalproxy':0,'enableproxy':0,'generateimageproxy':0,'generateproxy':0,
            'guidesCategories':json.dumps([{'color':c,'comment':f'Category {i+1}','index':i} for i,c in enumerate(CATEGORIES)],indent=4),
            'kdenliveversion':'24.12.0','opensequences':';'.join(node.get('id') for node in nodes),'profile':'custom',
            'rendercategory':'','seekOffset':30000,'uuid':first,'version':'1.1'}.items()})
        put(main,{'kdenlive:documentnotes':'','kdenlive:expandedFolders':'','kdenlive:binZoom':4,'kdenlive:extraBins':'project_bin:-1:0','xml_retain':1})
        for node in nodes:ET.SubElement(main,'entry',{'producer':node.get('id'),'in':self.clock(0),'out':self.clock(0)})
        for ref,length in entries:ET.SubElement(main,'entry',{'producer':ref,'in':self.clock(0),'out':self.clock(length-1)})
        final=ET.SubElement(self.doc,'tractor',{'id':self.ident('tractor'),'in':root.get('in'),'out':root.get('out')})
        put(final,{'kdenlive:projectTractor':1})
        ET.SubElement(final,'track',{'producer':first,'in':root.get('in'),'out':root.get('out')})
        ET.indent(self.doc,' ')
        return "<?xml version='1.0' encoding='utf-8'?>\n"+ET.tostring(self.doc,encoding='unicode')+'\n'


def srt(clips):
    def stamp(seconds):
        ms=round(seconds*1000)
        return f'{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}'
    rows=[c for c in sorted(clips,key=lambda c:c['start']) if c['kind']=='text' and c['text'].strip()]
    return '\n\n'.join(f'{i}\n{stamp(c["start"])} --> {stamp(c["start"]+c["duration"])}\n'+re.sub(r'\n[ \t]*\n+','\n',c['text'].strip())
                       for i,c in enumerate(rows,1))+'\n'


def inner_first(projects):
    """MLT resolves references in document order, so a nested sequence comes before its user."""
    by_id={project['id']:project for project in projects};done=set();order=[]
    def visit(project):
        if project['id'] in done:return
        done.add(project['id'])
        for clip in project['clips']:
            if clip.get('nested'):visit(by_id[clip['nested']])
        order.append(project)
    for project in projects:visit(project)
    return order


def export(projects,sources,root='',effect_names=()):
    """``(xml, losses, captions)`` for validated projects that share size and frame rate.

    A clip whose ``nested`` is the ID of another project in the list becomes a nested sequence.
    """
    first=projects[0];losses=Losses();captions=[]
    if not any(project['clips'] for project in projects):raise ValueError(EMPTY)
    writer=Writer(first['name'],first['width'],first['height'],first['fps'],sources,losses,root,effect_names)
    for project in inner_first(projects):
        for track,text in writer.sequence(project):captions.append({'sequence':project['name'],'track':track,'text':text})
    assets=list(dict.fromkeys(a['id'] for project in projects for a in project['assets'] if a['id'] in sources))
    return writer.finish(assets,[project['id'] for project in projects]),losses,captions
