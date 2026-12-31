"""Read a Kdenlive project file into Cut Studio timelines.

``Document`` understands the file and never touches the disk: paths in it are only names to
match against registered media.  ``build`` turns one sequence into an ordinary project once
every used source has a registered asset.
"""
from __future__ import annotations
import json
import math
import re
from xml.sax.saxutils import escape,quoteattr

import clip_retime
import kdenlive_effect_stack as stock
from marker_placement import MAX_MARKERS
from kdenlive_format import MAX_SECONDS,RATES,SIZES,Losses,decimal,frames,keyframes,parse_xml,props,read_title

NOT_KDENLIVE='Kdenlive 프로젝트 파일이 아니에요. .kdenlive 파일을 선택하세요.'
BROKEN_LINK='Kdenlive 파일 안의 연결이 끊어져 있어요. Kdenlive에서 다시 저장한 뒤 시도하세요.'
MAX_ENTRIES=4000
MAX_SOURCES=1000
MAX_CLIPS,MAX_TRACKS=180,16
MAX_CURVE_KEYS=16
STOCK=set(stock.STATIC_VISUAL)|{stock.RGB,stock.THRESHOLD}


def basename(path):
    return re.split(r'[\\/]',path.rstrip('\\/'))[-1]


def integer(value,default=0):
    return int(value) if re.fullmatch(r'-?\d{1,9}',str(value or '').strip()) else default


def rows_of_json(text):
    try:value=json.loads(text or '[]')
    except (ValueError,RecursionError):return []
    return [row for row in value if type(row) is dict][:2000] if type(value) is list else []


class Document:
    def __init__(self,source):
        self.root=parse_xml(source);self.losses=Losses()
        if self.root.tag!='mlt':raise ValueError(NOT_KDENLIVE)
        self.nodes={node.get('id'):node for node in self.root if node.get('id')}
        self.main=self.nodes.get('main_bin')
        if self.main is None:raise ValueError(NOT_KDENLIVE)
        self.settings=props(self.main);self.version=self.settings.get('kdenlive:docproperties.version','')
        self.profile();self.sources={};self.entries=0
        self.sequences=[self.sequence(node,index) for index,node in enumerate(self.timelines(),1)]
        if not self.sequences:raise ValueError('이 파일에는 타임라인이 없어요.')
        self.bin()

    def profile(self):
        node=self.root.find('profile')
        if node is None:raise ValueError(NOT_KDENLIVE)
        value=lambda key,default=0:integer(node.get(key),default)
        self.width,self.height=value('width'),value('height');num,den=value('frame_rate_num'),value('frame_rate_den',1) or 1
        if num%den or num//den not in RATES:
            raise ValueError(f'이 파일의 프레임 속도 {num/den:.3f}fps는 지원하지 않아요. Kdenlive에서 24, 25, 30, 50, 60fps 중 하나로 바꾼 뒤 저장하세요.')
        self.fps=num//den
        if (self.width,self.height) not in SIZES:
            raise ValueError(f'이 파일의 화면 크기 {self.width}×{self.height}는 지원하지 않아요. Kdenlive에서 HD, QHD, 4K 또는 정사각형 프로필로 바꾼 뒤 저장하세요.')
        if value('progressive',1)!=1 or value('sample_aspect_num',1)!=value('sample_aspect_den',1):
            raise ValueError('비월 주사나 정사각형이 아닌 픽셀을 쓰는 프로필은 지원하지 않아요.')

    def frames(self,text):
        return frames(text,self.fps)

    def timelines(self):
        """Sequence tractors since document 1.1; before that the last tractor is the only timeline."""
        found=[node for node in self.nodes.values() if node.tag=='tractor' and node.find('track') is not None
               and (props(node).get('kdenlive:uuid') and any('sequenceproperties' in key for key in props(node)))]
        if found:
            order=[entry.get('producer') for entry in self.main if entry.tag=='entry']
            place={ident:i for i,ident in enumerate(order)}
            return sorted(found,key=lambda node:place.get(node.get('id'),len(place)))
        old=[node for node in self.nodes.values() if node.tag=='tractor' and node.find('track') is not None]
        return old[-1:]

    # -- One sequence -----------------------------------------------------------
    def sequence(self,node,index):
        own=props(node);prefix='kdenlive:sequenceproperties.' if 'kdenlive:uuid' in own else 'kdenlive:docproperties.'
        data=own if 'kdenlive:uuid' in own else self.settings
        name=own.get('kdenlive:clipname') or f'시퀀스 {index}';losses=Losses()
        tracks=[]
        for ref in node.findall('track'):
            target=self.nodes.get(ref.get('producer'))
            if target is None:raise ValueError(BROKEN_LINK)
            if target.tag in ('tractor','playlist'):tracks.append(self.track(target,ref.get('hide',''),losses))
        for item in node:
            values=props(item)
            if values.get('internal_added'):continue
            label=values.get('kdenlive_id') or values.get('mlt_service') or '?'
            if item.tag=='transition':losses.add('composition',name,label=(label,label))
            elif item.tag=='filter' and label!='audiolevel':losses.add('subtitles' if 'subtitles' in label else 'master',name,label=None if 'subtitles' in label else (label,label))
        if data.get(prefix+'subtitlesList') and len(rows_of_json(data[prefix+'subtitlesList']))>0:losses.add('subtitles',name)
        markers=[]
        for row in rows_of_json(data.get(prefix+'guides')):
            at=integer(row.get('pos'),-1);text=str(row.get('comment') or '')[:120]
            if not 0<=at<=MAX_SECONDS*self.fps:losses.add('marker',text);continue
            if integer(row.get('type')) or integer(row.get('duration')):losses.add('marker',text)
            markers.append((at,text))
        if len(markers)>MAX_MARKERS:
            losses.add('marker',name,len(markers)-MAX_MARKERS,label=(f'{MAX_MARKERS}개를 넘는 마커',f'Markers beyond {MAX_MARKERS}'));del markers[MAX_MARKERS:]
        custom=sum(row.get('type')=='Normal' for row in rows_of_json(data.get(prefix+'groups')))
        if custom:losses.add('groups',name,custom)
        zone=[integer(data.get(prefix+key),-1) for key in ('zonein','zoneout')]
        return {'id':own.get('kdenlive:uuid') or 'main','name':name,'tracks':tracks,'markers':markers,'losses':losses,'zone':zone,
                'frames':max([row['start']+row['length'] for t in tracks for row in t['rows']],default=0),
                'clips':sum(len(t['rows']) for t in tracks)}

    def track(self,node,hide,losses):
        own=props(node);lanes=[]
        if node.tag=='tractor':
            for ref in node.findall('track'):
                lane=self.nodes.get(ref.get('producer'))
                if lane is None or lane.tag!='playlist':raise ValueError(BROKEN_LINK)
                lanes.append(lane)
        else:lanes=[node]
        audio=own.get('kdenlive:audio_track')=='1' or any(props(lane).get('kdenlive:audio_track')=='1' for lane in lanes)
        name=own.get('kdenlive:track_name','').strip();gain=0.0
        for item in node.findall('filter'):
            values=props(item);service=values.get('mlt_service','');label=values.get('kdenlive_id') or service or '?'
            if service=='volume' and values.get('internal_added'):
                if values.get('disable')!='1':gain=decimal(values.get('level'))
            elif service=='panner' and values.get('internal_added'):
                if values.get('disable')!='1' and abs(decimal(values.get('start'),.5)-.5)>1e-6:losses.add('track',name,label=('좌우 균형','Balance'))
            elif service!='audiolevel':losses.add('track',name,label=(label,label))
        rows=[row for index,lane in enumerate(lanes) for row in self.playlist(lane,index)]
        rows.sort(key=lambda row:row['start'])
        for before,row in zip(rows,rows[1:]):
            overlap=before['start']+before['length']-row['start']
            if overlap<=0:continue
            if overlap>=row['length'] or row['start']<=before['start']:raise ValueError('같은 트랙에서 완전히 겹친 클립이 있어 읽을 수 없어요.')
            row['mix']={'from':before,'length':overlap,'kind':self.mix(node,row['start'],overlap)}
        return {'audio':audio,'name':name,'locked':integer(own.get('kdenlive:locked_track'))>0,'gain':gain,'rows':rows,
                'muted':hide=='both' or hide==('audio' if audio else 'video')}

    def mix(self,node,start,overlap):
        for item in node.findall('transition'):
            first=self.frames(item.get('in') or 0);values=props(item)
            if not start-1<=first<start+overlap:continue
            service=values.get('kdenlive_id') or values.get('mlt_service')
            return 'dissolve' if service in ('luma','dissolve','mix') and not values.get('resource','').strip() else 'other'
        return 'other'

    def playlist(self,node,lane):
        rows=[];cursor=0
        for item in node:
            if item.tag=='blank':cursor+=self.frames(item.get('length') or 0)
            elif item.tag=='entry':
                self.entries+=1
                if self.entries>MAX_ENTRIES:raise ValueError('클립이 너무 많은 파일이에요.')
                target=self.nodes.get(item.get('producer'))
                if target is None:raise ValueError(BROKEN_LINK)
                values=props(target)
                first=self.frames(item.get('in') or target.get('in') or 0)
                last=item.get('out') or target.get('out')
                last=self.frames(last) if last else integer(values.get('length'),1)-1
                if last<first:raise ValueError('길이가 0인 클립이 있어 읽을 수 없어요.')
                rows.append({'start':cursor,'in':first,'length':last-first+1,'lane':lane,**self.source(target,values),
                             'filters':[(props(f),self.frames(f.get('in') or 0),f.get('out') and self.frames(f.get('out'))) for f in item.findall('filter')]})
                cursor+=last-first+1
            if cursor>MAX_SECONDS*self.fps:raise ValueError('30분보다 긴 타임라인은 가져올 수 없어요.')
        return rows

    # -- Sources ----------------------------------------------------------------
    def source(self,node,values):
        """What a timeline entry plays: a file, a title, another sequence or something unsupported."""
        name=values.get('kdenlive:clipname','').strip();service=values.get('mlt_service','')
        if node.tag=='tractor' or service=='xml' or values.get('kdenlive:producer_type')=='17':
            return {'type':'nested','name':name or '시퀀스','ref':values.get('kdenlive:uuid') or node.get('id')}
        if service=='kdenlivetitle':
            return {'type':'title','name':name or '제목','title':values.get('xmldata','')}
        resource=values.get('resource','');rate=100.0
        if service=='timewarp':
            speed,_,path=resource.partition(':')
            rate=decimal(values.get('warp_speed') or speed,1)*100;resource=values.get('warp_resource') or path
        resource=values.get('kdenlive:originalurl') or resource      # With a proxy, the other path is the small copy.
        still=service in ('qimage','pixbuf')
        if not (service.startswith('avformat') or service=='timewarp' or still or service=='' and '.' in basename(resource)) or not resource \
                or still and re.search(r'\.all\.|%\d*d|\?begin',resource):
            return {'type':'other','name':name or service or basename(resource)}
        return {'type':'file','name':name or basename(resource),'source':self.register(resource,values,still,name),'rate':rate}

    def register(self,resource,values,still,name):
        if resource not in self.sources and len(self.sources)>=MAX_SOURCES:raise ValueError(f'미디어가 {MAX_SOURCES}개를 넘는 파일은 열 수 없어요.')
        row=self.sources.setdefault(resource,{'key':f's{len(self.sources)+1}','path':resource,'file':basename(resource),'name':name or basename(resource),
            'kind':'image' if still else 'av','frames':0,'hash':'','size':0,'used':False})
        if values.get('kdenlive:file_hash'):row['hash']=values['kdenlive:file_hash'][:64];row['size']=integer(values.get('kdenlive:file_size'))
        if values.get('mlt_service')!='timewarp':row['frames']=max(row['frames'],self.length(values))
        return row['key']

    def length(self,values):
        try:return self.frames(values.get('length') or 0)
        except ValueError:return 0

    def bin(self):
        """Media that no timeline uses, and data attached to bin items."""
        for sequence in self.sequences:
            for track in sequence['tracks']:
                for row in track['rows']:
                    if row['type']=='file':self.by_key(row['source'])['used']=True
        for entry in self.main.findall('entry'):
            node=self.nodes.get(entry.get('producer'))
            if node is None or node.tag=='tractor':continue
            values=props(node);item=self.source(node,values)
            if rows_of_json(values.get('kdenlive:markers')) or any(key.startswith('kdenlive:clipzone.') for key in values):
                self.losses.add('source-markers',item['name'])

    def by_key(self,key):
        return next(row for row in self.sources.values() if row['key']==key)


# -- Curves -----------------------------------------------------------------
def rectangle(text,width,height):
    """``x y w h opacity`` in project pixels; MLT accepts any separator and percentages."""
    found=re.findall(r'(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)(%?)',text)[:5]
    if len(found)<4:raise ValueError('Kdenlive 변형 효과의 값을 읽을 수 없어요.')
    x,y,w,h=(float(v)*(size/100 if mark else 1) for (v,mark),size in zip(found,(width,height,width,height)))
    opacity=float(found[4][0]) if len(found)>4 else 1.0
    if len(found)>4 and (found[4][1] or opacity>1):opacity/=100      # Older files store 0…100 without a sign.
    return x,y,w,h,opacity


def fit_keys(rows,length):
    """Move keys into 0…length, cutting straight segments at the clip edges."""
    def between(a,b,at):
        if a[1]=='hold':return a[2]
        return tuple(p+(q-p)*(at-a[0])/(b[0]-a[0]) for p,q in zip(a[2],b[2]))
    exact=True;out=[]
    for edge in (0,length):
        for a,b in zip(rows,rows[1:]):
            if a[0]<edge<b[0]:
                exact=exact and a[1] in ('linear','hold')
                rows=sorted(rows+[(edge,a[1],between(a,b,edge))],key=lambda row:row[0]);break
    out=[row for row in rows if 0<=row[0]<=length]
    if not out:out=[(0,'linear',(rows[0] if rows[0][0]>length else rows[-1])[2])]
    return out,exact


def thin(rows):
    """Drop keys that do not change the curve, so a round trip returns the original keys."""
    near=lambda p,q:all(abs(a-b)<2e-6 for a,b in zip(p,q))
    kept=[]
    for index,row in enumerate(rows):
        following=rows[index+1] if index+1<len(rows) else None
        if following and near(row[2],following[2]):row=(row[0],'linear',row[2])
        if kept and following:
            before=kept[-1]
            same=near(before[2],row[2])
            line=tuple(p+(q-p)*(row[0]-before[0])/(following[0]-before[0]) for p,q in zip(before[2],following[2]))
            if before[1]==row[1]=='linear' and near(line,row[2]) or before[1]==row[1]=='hold' and same:continue
        kept.append(row)
    return kept[:1] if all(near(row[2],kept[0][2]) for row in kept) else kept


# -- Building a project -----------------------------------------------------
class Builder:
    def __init__(self,document,sequence,assets,losses,new_id):
        self.doc,self.seq,self.assets,self.losses,self.new_id=document,sequence,assets,losses,new_id
        self.fps,self.w,self.h=document.fps,document.width,document.height

    def project(self,name,ident):
        # A nested sequence that is imported too plays like a file: its asset stands for the sequence.
        for track in self.seq['tracks']:
            for row in track['rows']:
                if row['type']=='nested' and row['ref'] in self.assets:row.update(type='file',source=row['ref'],rate=100.0)
        visual=[t for t in self.seq['tracks'] if not t['audio']];audio=[t for t in self.seq['tracks'] if t['audio']][::-1]
        mates=self.pair(visual,audio)
        merged={id(t):owner for t,owner in self.absorbed(visual,audio,mates)}
        kept=[t for t in audio if id(t) not in merged]
        if len(visual)+len(kept)>MAX_TRACKS:raise ValueError(f'‘{self.seq["name"]}’에는 트랙이 {len(visual)+len(kept)}개 있어요. 16개까지 가져올 수 있어요.')
        tracks=[];clips=[];self.made={};sound={id(owner):t for t in audio for owner in [merged.get(id(t))] if owner}
        for kind,rows in (('audio',kept),('visual',visual)):
            for index,track in enumerate(rows,1):
                out={'id':kind[0]+str(index),'name':track['name'] or ('오디오 ' if kind=='audio' else '영상 ')+str(index),'type':kind,
                     'muted':track['muted'],'locked':track['locked']}
                gain=(sound.get(id(track)) or track)['gain']
                if gain:
                    limited=max(-36,min(12,round(gain,1)))
                    if abs(limited-gain)>.05:self.losses.add('range',out['name'])
                    if limited:out['audioGainDb']=limited
                tracks.append(out)
        for track,out in zip(kept+visual,tracks):
            for row in track['rows']:
                clip=self.clip(row,out,track['audio'])
                if clip:self.made[id(row)]=clip;clips.append(clip)
        for track in visual:
            for row in track['rows']:self.join(row,mates.get(id(row)),id(sound.get(id(track))))
        for track in kept+visual:
            for row in track['rows']:self.transition(row,track['audio'])
        if len(clips)>MAX_CLIPS:raise ValueError(f'‘{self.seq["name"]}’에는 클립이 {len(clips)}개 있어요. 180개까지 가져올 수 있어요.')
        zone_in,zone_out=self.seq['zone'];end=max([c['start']+c['duration'] for c in clips],default=0)
        region={'in':zone_in/self.fps,'out':zone_out/self.fps} if 0<=zone_in<zone_out<=round(end*self.fps) and (zone_in or zone_out<round(end*self.fps)) and (zone_in,zone_out)!=(0,75) else {}
        return {'version':1,'id':ident,'name':name,'width':self.w,'height':self.h,'fps':self.fps,'tracks':tracks or [{'id':'v1','name':'영상 1','type':'visual'}],
            'assets':list({asset['id']:asset if asset.get('sequenceId') else {'id':asset['id']} for asset in self.assets.values()}.values()),'clips':clips,
            'markers':[{'id':self.new_id(),'name':text or '마커','time':at/self.fps} for at,text in self.seq['markers']],'exportRange':region}

    # Kdenlive splits a clip with sound into a picture part and a sound part.
    def pair(self,visual,audio):
        key=lambda row:(row.get('source'),row['start'],row['in'],row['length'],row.get('rate'))
        waiting={}
        for track in visual:
            for row in track['rows']:
                if row['type']=='file':waiting.setdefault(key(row),[]).append((row,track))
        mates={}
        for track in audio:
            for row in track['rows']:
                if row['type']=='file' and waiting.get(key(row)):
                    picture,owner=waiting[key(row)].pop(0)
                    mates[id(picture)]=(row,track);mates[id(row)]=(picture,owner)
        return mates

    def absorbed(self,visual,audio,mates):
        """Unnamed audio tracks that hold nothing but the sound of one picture track."""
        taken=set()
        for track in audio:
            owners=[mates[id(row)][1] if id(row) in mates else None for row in track['rows']]
            owner=owners[0] if owners else None
            if (owner is None or track['name'] or any(o is not owner for o in owners) or id(owner) in taken
                    or (track['muted'],track['locked'])!=(owner['muted'],owner['locked'])):continue
            taken.add(id(owner));yield track,owner

    def join(self,row,mate,sound):
        clip=self.made.get(id(row))
        if not clip or clip['kind']!='video' or not self.assets[row['source']]['hasAudio']:return
        retimed=clip.get('ratePercent',100)!=100
        if clip.get('reverseVideo'):
            if mate:self.losses.add('effect',row['name'],label=('거꾸로 재생한 소리','Reversed sound'))
            return
        if mate and id(mate[1])==sound:
            self.sound(mate[0],clip)
            return
        partner=self.made.get(id(mate[0])) if mate else None
        if retimed:clip['volume']=0           # Speed and a detached sound exclude each other in our format.
        else:
            clip['audioDetached']=True
            if partner:clip['avPeerId']=partner['id'];partner.update(avPeerId=clip['id'],avOriginId=clip['id'])

    # -- Clips ------------------------------------------------------------------
    def clip(self,row,track,audio):
        name=row['name']
        if row['type'] in ('nested','other') or audio and row['type']=='title':
            self.losses.add('nested' if row['type']=='nested' else 'clip',name);return None
        clip={'id':self.new_id(),'trackId':track['id'],'start':row['start']/self.fps,'duration':row['length']/self.fps,'sourceIn':0,
              'x':.5,'y':.5,'scale':1,'opacity':1,'rotation':0,'volume':1,'brightness':0}
        if row['type']=='title':
            fields=read_title(row['title'],self.w,self.h,self.losses,name)
            if fields is None:self.losses.add('clip',name);return None
            clip.update(fields,kind='text');self.picture(row,clip,(self.w,self.h));return clip
        asset=self.assets[row['source']];clip.update(kind=asset['type'],assetId=asset['id'])
        if asset.get('sequenceId'):clip['sequenceId']=asset['sequenceId']
        if audio:
            if not asset['hasAudio'] and asset['type']!='audio':raise ValueError(f'‘{name}’의 소리를 쓰는 클립이 있지만 연결한 파일에는 오디오가 없어요.')
            clip['kind']='audio'
            if asset['type']=='video':clip.update(audioFromVideo=True,avOriginId=self.new_id())
        elif asset['type']=='audio':raise ValueError(f'‘{name}’에는 영상이나 이미지가 필요해요. 오디오 파일이 연결돼 있어요.')
        if clip['kind']!='image':self.timing(row,clip,asset)
        if audio:self.sound(row,clip)
        else:self.picture(row,clip,(asset['width'],asset['height']))
        return clip

    def timing(self,row,clip,asset):
        total=max(1,math.floor(asset['duration']*self.fps+1e-6));length=row['length'];rate=round(row['rate'],4);source=row['in']
        if rate!=100 and (rate not in clip_retime.RATES and rate!=-100 or clip.get('audioFromVideo')):
            self.losses.add('speed',f'{row["name"]} ({rate:g}%)');source=min(max(0,total-length),round(source*abs(rate)/100));rate=100
        if rate==-100:
            source=total-source-length
            try:
                if source<0:raise ValueError
                clip_retime.validate_reverse(asset,self.fps,source,length);clip['reverseVideo']=True
            except ValueError:self.losses.add('speed',f'{row["name"]} (−100%)');source=max(0,source)
            needed=length
        elif rate!=100:
            source=int(source*rate//100);clip['ratePercent']=int(rate);needed=clip_retime.source_frames(length,int(rate))
        else:needed=length
        over=source+needed-total
        if over>0:
            # Kdenlive may count one or two frames more at the end of a file than we do.
            if over>2 or over>=length:
                raise ValueError(f'‘{row["name"]}’에 연결한 파일이 타임라인에서 쓰는 길이보다 {over}프레임 짧아요. 원본과 같은 파일을 연결하세요.')
            clip['duration']=(length-over)/self.fps;self.losses.add('range',row['name'])
        clip['sourceIn']=source/self.fps

    def seconds(self,clip,count,name):
        limit=clip['duration']/2;value=max(0,count)/self.fps
        if value>limit+1e-9:self.losses.add('range',name)
        return min(value,limit)

    def sound(self,row,clip):
        name=row['name']
        for values,first,last in row['filters']:
            label=values.get('kdenlive_id') or values.get('mlt_service') or '?'
            if values.get('disable')=='1':self.losses.add('effect',name,label=(label,label))
            elif label in ('fadein','fadeout'):
                clip['audioFadeIn' if label=='fadein' else 'audioFadeOut']=self.seconds(clip,(last or first)-first,name)
            elif label in ('volume','mute','gain') and values.get('mlt_service')=='volume':
                text=values.get('level') or values.get('gain','0' if label=='mute' else '')
                rows,_=keyframes(text or '0',self.fps,row['length'])
                if len({value for _,_,value in rows})>1:self.losses.add('keyframes',name)
                value=rows[0][2].lower();linear='level' not in values and not value.endswith('db')
                amount=decimal(value.removesuffix('db'))
                # Several volume effects multiply; the limit keeps a damaged value from overflowing.
                volume=clip['volume']*(amount if linear else 0.0 if amount<=-90 else 10**(min(amount,120)/20))
                clip['volume']=round(max(0,min(2,volume)),6)
                if volume>2.0001:self.losses.add('range',name)
            else:self.losses.add('effect',name,label=(label,label))

    def picture(self,row,clip,content):
        name=row['name'];effects=[];still=lambda *point:[(0,'linear',tuple(map(float,point)))]
        state={'place':still((clip['x']-.5)*self.w,(clip['y']-.5)*self.h),'size':still(1),'opacity':still(clip['opacity']),'turn':still(0)}
        for values,first,last in row['filters']:
            label=values.get('kdenlive_id') or values.get('mlt_service') or '?'
            if label in STOCK and row['type']!='title':
                effect=self.stock(label,values)
                if effect:effects.append({**effect,'enabled':values.get('disable')!='1'});continue
            if values.get('disable')=='1':self.losses.add('effect',name,label=(label,label))
            elif label in ('fade_from_black','fade_to_black'):
                clip['fadeIn' if label=='fade_from_black' else 'fadeOut']=self.seconds(clip,(last or first)-first,name)
                if values.get('alpha','1').strip()=='1':self.losses.add('fade-black',name)
            elif label=='brightness' and values.get('level') and 'alpha' not in values:
                rows,_=keyframes(values['level'],self.fps,row['length'])
                if len({value for _,_,value in rows})>1:self.losses.add('keyframes',name)
                wanted=round(decimal(rows[0][2],1)-1,6);clip['brightness']=max(-.5,min(.5,wanted))
                if clip['brightness']!=wanted:self.losses.add('range',name)
            elif label in ('qtblend','affine','pan_zoom') and (values.get('rect') or values.get('transition.rect')):
                self.transform(values,first,row,state,content)
            else:self.losses.add('effect',name,label=(label,label))
        self.settle(row,clip,state)
        if effects:
            clip['effects']=effects[:8]
            if len(effects)>8:self.losses.add('effect',name,len(effects)-8,label=('효과 8개 초과','More than eight effects'))

    def stock(self,label,values):
        """Effects that already have an exact counterpart in the Kdenlive effect-stack import."""
        wanted=stock.FIELDS if label==stock.RGB else {'midpoint','use_alpha','invert'} if label==stock.THRESHOLD else set()
        body=''
        for key in sorted(wanted&set(values)):
            rows,_=keyframes(values[key],self.fps,1)
            if len(rows)!=1:return None
            body+=f'<property name={quoteattr(key)}>{escape(rows[0][2])}</property>'
        try:return stock.parse({'xml':f'<effectgroup id="clip"><effect id={quoteattr(label)}>{body}</effect></effectgroup>'})['effects'][0]
        except ValueError:return None

    def transform(self,values,first,row,state,content):
        """Apply one Transform effect on top of the ones before it.

        ``state`` holds the curves of position (from the centre, in pixels), size, opacity and angle.
        """
        name=row['name'];length=row['length'];shift=first-row['in'];w,h=self.w,self.h;cw,ch=content[0] or w,content[1] or h
        if values.get('compositing','0').split('=')[-1] not in ('0',''):self.losses.add('field',name,label=('혼합 모드','Blend mode'))
        turn=self.curve(values.get('rotation') or '0',shift,length,name,lambda text:(decimal(text),))
        if values.get('transition.rotate_z') or values.get('rotate_center','1')=='0' and any(v for _,_,(v,) in turn):
            self.losses.add('effect',name,label=('다른 기준점의 회전','Rotation around another point'));turn=[(0,'linear',(0.0,))]
        def geometry(text):
            x,y,rw,rh,opacity=rectangle(text,w,h)
            if values.get('distort')=='1' and abs(rw/cw-rh/ch)>.01*max(rw/cw,rh/ch,1e-9):self.losses.add('stretch',name)
            return x+rw/2-w/2,y+rh/2-h/2,min(rw/cw,rh/ch)/min(w/cw,h/ch),opacity
        rows=self.curve(values.get('rect') or values['transition.rect'],shift,length,name,geometry)
        part=lambda lo,hi:thin([(at,ease,point[lo:hi]) for at,ease,point in rows])
        place,size,opacity=part(0,2),part(2,3),part(3,4)
        one=lambda curve:len(curve)==1
        def clash():
            self.losses.add('keyframes',name)
        before=state['place'];moved=not one(before) or any(abs(v)>1e-6 for v in before[0][2])
        if not moved:state['place']=place
        else:
            if not (one(size) and one(turn)) or not (one(before) or one(place)):clash()
            angle=math.radians(turn[0][2][0]);scale=size[0][2][0];base=before if one(place) else place
            def shifted(point):
                (ox,oy),(px,py)=(point,place[0][2]) if one(place) else (before[0][2],point)
                return px+scale*(ox*math.cos(angle)-oy*math.sin(angle)),py+scale*(ox*math.sin(angle)+oy*math.cos(angle))
            state['place']=[(at,ease,shifted(point)) for at,ease,point in base]
        for key,new,join in (('size',size,lambda a,b:a*b),('opacity',opacity,lambda a,b:a*b),('turn',turn,lambda a,b:a+b)):
            old=state[key]
            if not (one(old) or one(new)):clash()
            fixed,curve=(new,old) if one(new) else (old,new)
            state[key]=[(at,ease,(join(v,fixed[0][2][0]),)) for at,ease,(v,) in curve]

    def settle(self,row,clip,state):
        """Store the combined curves as Cut Studio's fixed values and keyframes."""
        name=row['name'];length=row['length'];keys={}
        def limited(curve,limits,scale=(1,),offset=0):
            out=[(at,ease,tuple(round(max(lo,min(hi,v/s+offset)),6) for v,s,(lo,hi) in zip(point,scale,limits))) for at,ease,point in curve]
            if any(abs(v/s+offset-n)>2e-6 for (_,_,p),(_,_,q) in zip(curve,out) for v,s,n in zip(p,scale,q)):self.losses.add('range',name)
            return out
        place=limited(state['place'],((0,1),(0,1)),(self.w,self.h),.5)
        clip['x'],clip['y']=place[0][2];moving=self.keys(place,length,name)
        if moving:clip['motionKeys']=[{'t':t,'x':v[0],'y':v[1],'ease':ease} for t,ease,v in moving]
        turn=state['turn']
        if len(turn)==1:turn=[(0,'linear',((turn[0][2][0]+180)%360-180,))]
        for key,field,curve,limits in (('size','scale',state['size'],(.05,4)),('opacity','opacity',state['opacity'],(0,1)),('turn','rotation',turn,(-180,180))):
            curve=limited(curve,(limits,));clip[field]=curve[0][2][0];found=self.keys(curve,length,name)
            if found:keys[field]=[{'t':t,'v':v[0],'ease':ease} for t,ease,v in found]
        if keys:clip['transformKeys']=keys

    def curve(self,text,shift,length,name,read):
        rows,exact=keyframes(text,self.fps,length)
        if len(rows)==1:return [(0,'linear',read(rows[0][2]))]
        out,whole=fit_keys([(at+shift,ease,read(value)) for at,ease,value in rows],length)
        if not (exact and whole):self.losses.add('curve',name)
        return out

    def keys(self,rows,length,name):
        found=thin(rows)
        if len(found)<2:return []
        if len(found)>MAX_CURVE_KEYS:self.losses.add('keyframes',name);return []
        if any(ease=='smooth' for _,ease,_ in found[:-1]):self.losses.add('smooth',name)
        return [(round(at/length,8),'linear' if i==len(found)-1 else ease,point) for i,(at,ease,point) in enumerate(found)]

    def transition(self,row,audio):
        mix,clip=row.get('mix'),self.made.get(id(row))
        before=self.made.get(id(mix['from'])) if mix else None
        if not clip or not before:return
        seconds=mix['length']/self.fps
        if audio:clip['audioCrossfade']={'fromId':before['id'],'kind':'gain','duration':seconds};return
        if 'text' in (clip['kind'],before['kind']):self.losses.add('title-mix',row['name']);before['duration']-=seconds;return
        if mix['kind']!='dissolve':self.losses.add('transition',row['name'])
        clip['transition']={'kind':'dissolve','fromId':before['id'],'duration':seconds}
