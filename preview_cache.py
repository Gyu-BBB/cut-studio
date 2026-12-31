"""Preview render cache: short exact pieces of the unsaved timeline, made by the export renderer.

The browser names every piece ("segment") by a signature of everything that can change
its picture or sound (static/preview-cache.js).  This module renders missing segments,
keeps the files under those names and serves them.  It never decides that an edited
segment is still valid; it only refuses files whose source media or renderer changed.
"""
from __future__ import annotations
import atexit
import contextlib
import functools
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
import wave
from collections import OrderedDict, deque
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import cache_manager
import clip_groups
import effect_scopes
import noise_grain
import scope_filters
import subclips
import title_typography
import track_matte
import video_effects_key
from native_project_effects import SUPPORTED_EFFECTS

SCHEMA=1
SEGMENT_SECONDS=2
SIZES=(360,540,720,1080,0)      # short side in pixels; 0 keeps the project size
MAX_SEGMENTS=900                # 30 minutes
MAX_RUN=150                     # one FFmpeg process renders at most five minutes
MAX_JOBS=4
MAX_HISTORY=16
MAX_ATTEMPTS=40
MAX_PROBES=12
RATE=48000
GUARD_SECONDS=1                 # sound before a run: decoder warm-up and limiter release
HISTORY_SECONDS=10              # the same for feature filters whose memory is unknown
MIN_FREE_BYTES=500*1024**2
KEY=re.compile(r'[0-9a-f]{40}\Z')
JOB=re.compile(r'[0-9a-f]{32}\Z')
# Exports are untagged and at least 720 lines high, which Chrome reads as BT.709.
# A smaller preview must say so, or the same planes would show other colours.
COLOR='setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709'
# A programme filter that counts frames needs every frame from the start.
COUNTERS=re.compile(r'(?<![A-Za-z0-9_])[nN](?![A-Za-z0-9_])|timecode|frame_num|noise|random|select')
# Clip fields that mean the same picture and sound at every moment of the clip.
STEADY_FIELDS=frozenset('''id trackId kind assetId start duration sourceIn x y scale opacity rotation volume
brightness contrast saturation cropLeft cropRight cropTop cropBottom maskShape maskPath maskX maskY maskWidth
maskHeight maskFeather maskInvert maskCompound fadeIn fadeOut audioFadeIn audioFadeOut endX endY lutId lutName
effects blendMode avPeerId avOriginId audioDetached audioFromVideo text fontSize color fontFamily textAlign
lineSpacing'''.split())

INVALID='미리보기 캐시 요청이 올바르지 않아요.'
STALE='타임라인이 바뀌었어요. 미리보기 캐시를 다시 계산하세요.'
BUSY='미리보기 렌더 대기열이 가득 찼어요. 잠시 뒤 다시 시도하세요.'
NO_JOB='이 미리보기 렌더 작업이 없어요.'
NO_SPACE='디스크 여유 공간이 부족해 미리보기 캐시를 만들 수 없어요.'
NO_ENCODER='FFmpeg에 libx264 또는 aac 인코더가 없어 미리보기 캐시를 만들 수 없어요.'
NO_FONT='누락 글꼴이 있는 제목은 미리보기 캐시를 만들 수 없어요. 글꼴을 선택해 교체하세요.'
BROKEN='미리보기 조각을 만들지 못했어요.'


@dataclass(frozen=True)
class Segment:
    key: str
    first: int
    last: int


def frame_size(width,height,short):
    """Even output size with the project's shape, never larger than the project."""
    side=min(width,height)
    if not short or short>=side:return width,height
    return round(width*short/side/2)*2,round(height*short/side/2)*2


def runs(segments,limit=MAX_RUN):
    """Group neighbouring segments, so that one FFmpeg process renders each group."""
    groups=[]
    for segment in segments:
        if groups and groups[-1][-1].last==segment.first and len(groups[-1])<limit:groups[-1].append(segment)
        else:groups.append([segment])
    return groups


def prepared(app,raw):
    """Normalise an unsaved project exactly like the export route."""
    if type(raw) is not dict:raise ValueError(INVALID)
    native=clip_groups.render_project(raw) if raw.get('version')==clip_groups.VERSION else raw
    if native.get('version')!=subclips.VERSION:return app.validate(native,allow_clip_groups=True)
    whole=app.validate(native,allow_subclips=True)
    return {**{k:v for k,v in whole.items() if k!=subclips.KEY},'version':1}


def parse_segments(project,raw):
    """Check the requested frames against the fixed two-second grid of this project."""
    if type(raw) is not list or not 1<=len(raw)<=MAX_SEGMENTS:raise ValueError(INVALID)
    length=SEGMENT_SECONDS*project['fps'];end=round(track_matte.end_time(project)*project['fps'])
    rows={}
    for item in raw:
        if type(item) is not dict or set(item)!={'key','in','out'} or type(item['key']) is not str or not KEY.match(item['key']):
            raise ValueError(INVALID)
        first,last=item['in'],item['out']
        if type(first) is not int or type(last) is not int or first<0 or first%length or first in rows:raise ValueError(INVALID)
        if first>=end or last!=min(first+length,end):raise ValueError(STALE)
        rows[first]=Segment(item['key'],first,last)
    if len({s.key for s in rows.values()})!=len(rows):raise ValueError(INVALID)
    return [rows[first] for first in sorted(rows)]


def frames_of(clip,fps):
    first=round(clip['start']*fps)
    return first,first+round(clip['duration']*fps)


class Run:
    """One uninterrupted run of segments.  ``server.render`` drives it through ``preview=``."""

    def __init__(self,app,folder,segments,short,should_stop,on_done=lambda key:None):
        self.app,self.folder,self.segments,self.short,self.should_stop,self.on_done=app,folder,segments,short,should_stop,on_done
        self.region=(segments[0].first,segments[-1].last)
        self.published=0
        self.error=None
        self.probed={}

    def sizing(self,size):
        width,height=frame_size(*size,self.short)
        scale='' if (width,height)==tuple(size) else f'scale={width}:{height}:flags=bicubic,setsar=1,'
        return f'{scale}format=yuv420p,{COLOR},'

    def prepare(self,project,graph,label,temp,duration):
        """Plan the run.  Returns the main video label and how many leading frames it dropped."""
        features=self.app.FEATURES
        self.project,self.temp,self.fps=project,temp,project['fps']
        self.assets={a['id']:a for a in project['assets']}
        muted={t['id'] for t in project['tracks'] if t['muted']}
        self.exact=not any(c.get('transition') for c in project['clips'] if c['trackId'] not in muted)
        if any(c['kind']=='text' and c['trackId'] not in muted and self.overlaps(c)
               and not title_typography.resolve_font(c['fontFamily']) for c in project['clips']):
            raise ValueError(NO_FONT)
        stage=SimpleNamespace(graph=[],add_input=lambda values:0,tag='previewprobe',width=project['width'],height=project['height'],
            canvas=(project['width'],project['height']),fps=self.fps,start=0,duration=duration,frames=round(duration*self.fps),
            kind='program',clip=None,temp=temp,localpath=self.app.localpath,transparent=False,region=None)
        plain=features.finish_video(project,'previewprobe',stage)=='previewprobe' and not stage.graph
        # An effect that reads earlier frames needs the clips in front of the run, on the programme and on a track.
        self.picture_tail=not plain or any(scope_filters.temporal(fx,self.app) for track in project['tracks']
            if not track['muted'] for fx in effect_scopes.pictures(track.get('trackEffects'),self.app))
        self.sound_tail=bool(features.finish_audio(project))
        if plain:leading=self.region[0]
        elif COUNTERS.search(';'.join(stage.graph)):leading=0
        else:leading=max(0,self.region[0]-HISTORY_SECONDS*self.fps)
        if not leading:return label,0
        # Every overlay copies its main frame, so empty time before the run would cost seconds.
        graph.append(f'[{label}]trim=start_frame={leading}[previewbase]')
        return 'previewbase',leading

    def overlaps(self,clip):
        first,last=frames_of(clip,self.fps)
        return first<self.region[1] and last>self.region[0]

    def clip(self,clip):
        """The clip as this run has to render it, or None when it can be neither seen nor heard."""
        first,last=frames_of(clip,self.fps);begin,end=self.region
        long=self.picture_tail or self.sound_tail or self.app.FEATURES.clip_audio_suffix(clip)
        reach=(HISTORY_SECONDS if long else GUARD_SECONDS)*self.fps
        if first>end or last<=begin-reach:return None
        if first<end and (last>begin or self.picture_tail):return self.shortened(clip,first,last,reach)
        return self.sound_only(clip)

    def sound_only(self,clip):
        """A neighbour that only matters because the limiter still remembers its sound."""
        if clip['kind']=='audio':return clip
        if clip['kind']!='video' or clip['volume']<=0 or not self.assets[clip['assetId']].get('hasAudio'):return None
        moving=('transformKeys','frameInterpolation','frei0rVideoInvert','frei0rSeatbeltSourceSha256')
        return {**{k:v for k,v in clip.items() if k not in moving},'opacity':0,'effects':[]}

    def shortened(self,clip,first,last,reach):
        """Skip whole leading seconds of a long steady clip when no frame or sample can change."""
        skip=(self.region[0]-reach-first)//self.fps
        if skip<1 or not self.steady(clip) or max(clip['fadeIn'],clip['audioFadeIn'])>skip:return clip
        fps=self.fps
        moved={**clip,'start':first/fps+skip,'duration':(last-first)/fps-skip,'audioFadeIn':0}
        if clip['kind']=='video':moved['sourceIn']=clip['sourceIn']+skip
        # The fade ended long ago.  One leftover frame keeps the renderer on the same path.
        if clip['fadeIn']:moved['fadeIn']=1/fps
        return moved if self.same_frames(clip,moved,skip) else clip

    def steady(self,clip):
        return (clip['kind'] in ('video','image','text') and set(clip)<=STEADY_FIELDS
            and clip.get('endX') in (None,clip['x']) and clip.get('endY') in (None,clip['y'])
            and not self.app.FEATURES.clip_audio_suffix(clip)
            and all(not fx['enabled'] or fx['type'] in SUPPORTED_EFFECTS and not noise_grain.animated(fx) for fx in clip.get('effects',[])))

    def same_frames(self,clip,moved,skip):
        """Whether every frame of the run still shows the same source frame.

        FFmpeg truncates ``start/TB``, so for some starts all frames land one tick early.
        The shorter clip must land on exactly the ticks of the original.
        """
        fps=self.fps
        exact=self.exact and not clip.get('effects') and clip['maskShape']=='none' and not any(
            clip.get(k) for k in ('blendMode','maskCompound','fadeIn','fadeOut'))
        if clip['kind']=='video':
            rate=(self.assets[clip['assetId']].get('reverseSource') or {}).get('fps')
            if not rate and not self.has_frame(clip['assetId'],moved['sourceIn']):return False
            if clip['volume']>0 and self.assets[clip['assetId']].get('hasAudio') and not self.full_rate(clip['assetId']):return False
            if clip['sourceIn']<=0:
                # Without a seek the renderer matches source time stamps directly, which only
                # equals its frame-counting path when the source runs at the project's rate.
                return rate==fps and (exact or self.lands(moved,round(moved['start']*fps)))
        if exact:return True
        old,new=(float(f"{c['start']:.6f}")/(1/fps) for c in (clip,moved))
        return all(int(skip*fps+n+old)==int(n+new) for n in self.span(moved))

    def span(self,clip):
        first,last=frames_of(clip,self.fps)
        return range(max(0,self.region[0]-first-1),min(last-first,self.region[1]-first+1))

    def lands(self,clip,tick):
        shift=float(f"{clip['start']:.6f}")/(1/self.fps)
        return all(int(n+shift)==n+tick for n in self.span(clip))

    def full_rate(self,asset_id):
        """The renderer's sound conversion drifts by parts of a sample, so only 48 kHz sound may start later."""
        name=(asset_id,'rate')
        if name not in self.probed:
            _,path=self.app.read_asset(asset_id);self.probed[name]=False
            with contextlib.suppress(OSError,subprocess.SubprocessError):
                done=subprocess.run([self.app.FFPROBE,'-v','error',*self.app.file_input(path.suffix.lower()),'-select_streams','a:0',
                    '-show_entries','stream=sample_rate','-of','csv=p=0',str(path)],capture_output=True,timeout=5)
                self.probed[name]=done.stdout.strip()==str(RATE).encode()
        return self.probed[name]

    def has_frame(self,asset_id,at):
        """A variable-rate source may show one frame for seconds; the new start needs a frame just before it."""
        name=(asset_id,round(at*self.fps))
        if name in self.probed:return self.probed[name]
        if len(self.probed)>=MAX_PROBES:return False
        self.probed[name]=False
        _,path=self.app.read_asset(asset_id)
        command=[self.app.FFPROBE,'-v','error',*self.app.file_input(path.suffix.lower()),'-select_streams','v:0',
                 '-read_intervals',f'{max(0,at-1):.6f}%{at+.25:.6f}','-show_entries','format=start_time:packet=pts_time','-of','json',str(path)]
        with contextlib.suppress(OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
            report=json.loads(subprocess.run(command,capture_output=True,timeout=5,check=True).stdout)
            origin=float(report['format']['start_time'])
            self.probed[name]=any(at-.24<float(p['pts_time'])-origin<=at+1e-6 for p in report['packets'] if 'pts_time' in p)
        return self.probed[name]

    def command(self,args):
        """Finish the FFmpeg command: one H.264 file per segment and one uninterrupted sound file."""
        cuts=','.join(str(s.last-self.region[0]) for s in self.segments)
        nice=['/usr/bin/nice','-n','10'] if os.name=='posix' and os.access('/usr/bin/nice',os.X_OK) else []
        return [*nice,*args,'-an','-r',str(self.fps),'-c:v','libx264','-threads','4','-preset','veryfast','-crf','16','-bf','0',
                '-g',str(max(1,round(self.fps/2))),'-force_key_frames',f'expr:not(mod(n,{SEGMENT_SECONDS*self.fps}))',
                '-f','segment','-segment_format','mp4','-segment_frames',cuts,'-reset_timestamps','1',
                '-segment_list',str(self.temp/'parts.txt'),'-segment_list_type','flat',str(self.temp/'part-%05d.mp4'),
                '-map','[outa]','-c:a','pcm_s16le','-f','s16le',str(self.temp/'sound.pcm')]

    def collect(self,final=False):
        """Publish every finished part.  Returns False when FFmpeg should stop."""
        try:
            parts=self.temp/'parts.txt';sound=self.temp/'sound.pcm'
            listed=parts.read_text(encoding='utf-8').count('\n') if parts.is_file() else 0
            heard=sound.stat().st_size if sound.is_file() else 0
            while self.published<min(listed,len(self.segments)) and not self.should_stop():
                segment=self.segments[self.published]
                begin,end=self.samples(segment)
                if heard<end*4 and not final:break
                if not self.publish(segment,begin,end):return False
                self.published+=1
                self.on_done(segment.key)
        except (OSError,ValueError,subprocess.SubprocessError) as error:
            self.error=str(error)[:600] or BROKEN
            return False
        return not self.should_stop()

    def samples(self,segment):
        origin=round(self.region[0]*RATE/self.fps)
        return round(segment.first*RATE/self.fps)-origin,round(segment.last*RATE/self.fps)-origin

    def publish(self,segment,begin,end):
        part=self.temp/f'part-{self.published:05d}.mp4';cut=self.temp/'cut.wav'
        with (self.temp/'sound.pcm').open('rb') as f:
            f.seek(begin*4);data=f.read((end-begin)*4)
        with wave.open(str(cut),'wb') as w:
            w.setnchannels(2);w.setsampwidth(2);w.setframerate(RATE);w.writeframes(data.ljust((end-begin)*4,b'\0'))
        staged=self.folder/f'.{segment.key}.{uuid.uuid4().hex}.mp4'
        try:
            output=self.interruptible([self.app.FFMPEG,'-hide_banner','-loglevel','error','-nostdin','-y','-progress','pipe:1',
                '-i',str(part),'-i',str(cut),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','256k',
                '-map_metadata','-1','-movflags','+faststart',str(staged)])
            if output is None:return False
            frames=re.findall(rb'^frame=\s*(\d+)',output,re.M)
            if not frames or int(frames[-1])!=segment.last-segment.first:raise ValueError(BROKEN)
            size=staged.stat().st_size
            os.replace(staged,self.folder/(segment.key+'.mp4'))
        finally:
            with contextlib.suppress(OSError):staged.unlink()
        width,height=frame_size(self.project['width'],self.project['height'],self.short)
        self.app.write_json(self.folder/(segment.key+'.json'),{'schema':SCHEMA,'engine':engine(self.app),'bytes':size,
            'project':self.project['id'],'fps':self.fps,'in':segment.first,'out':segment.last,'size':[width,height],
            'sources':sources(self.app,self.project,segment)})
        part.unlink()
        return True

    def interruptible(self,command):
        """Output of a short FFmpeg step, or None when the run had to stop meanwhile."""
        with subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
            deadline=time.monotonic()+60
            while True:
                try:
                    output,_=proc.communicate(timeout=.1);break
                except subprocess.TimeoutExpired:
                    if self.should_stop():proc.kill();return None
                    if time.monotonic()>deadline:proc.kill();raise ValueError(BROKEN)
        if proc.returncode:raise ValueError(BROKEN)
        return output


@functools.lru_cache(maxsize=4)
def renderer_version(version,ffmpeg):
    """Changes whenever the renderer's code or FFmpeg changes."""
    first=subprocess.run([ffmpeg,'-version'],capture_output=True,timeout=10).stdout.split(b'\n',1)[0]
    digest=hashlib.sha256(f'{SCHEMA} {version} '.encode()+first)
    for path in sorted(Path(__file__).resolve().parent.glob('*.py')):digest.update(path.name.encode()+b'\0'+path.read_bytes())
    return digest.hexdigest()[:32]


def engine(app):
    return renderer_version(app.APP_VERSION,app.FFMPEG)


def stamp(app,kind,ident):
    path=app.DATA/'luts'/(ident+'.cube') if kind=='lut' else app.read_asset(ident)[1]
    info=path.stat()
    return [kind,ident,info.st_size,info.st_mtime_ns]


def sources(app,project,segment):
    """Size and time of every source file that the segment can show or play."""
    fps=project['fps'];wanted=set()
    for clip in project['clips']:
        first,last=frames_of(clip,fps)
        if first>segment.last or last<segment.first-GUARD_SECONDS*fps:continue
        if clip.get('assetId'):wanted.add(('media',clip['assetId']))
        if clip.get('lutId'):wanted.add(('lut',clip['lutId']))
    # A matte is a source as well, whether a clip, a track, the programme or a medium carries the effect.
    known={asset['id'] for asset in project['assets']}
    wanted.update(('media',fx['matteAsset']) for fx in video_effects_key.mattes(project) if fx.get('matteAsset') in known)
    return [stamp(app,*row) for row in sorted(wanted)]


def usable(app,folder,key,memo):
    """Whether the stored file was made by this renderer from the sources as they are now."""
    path,note=folder/(key+'.mp4'),folder/(key+'.json')
    try:
        if path.is_symlink() or note.is_symlink() or note.stat().st_size>256*1024:return False
        meta=json.loads(note.read_bytes())
        if meta['schema']!=SCHEMA or meta['engine']!=engine(app) or path.stat().st_size!=meta['bytes']:return False
        for row in meta['sources']:
            name=(row[0],row[1])
            if name not in memo:memo[name]=stamp(app,*name)
            if memo[name]!=row:return False
        return True
    except (OSError,ValueError,KeyError,TypeError,IndexError):
        return False


def touch(folder,key):
    """The modification time is the last use; the storage limit removes the oldest first."""
    with contextlib.suppress(OSError):os.utime(folder/(key+'.mp4'))


class Worker:
    """Renders one job at a time and always gives way to a real export."""

    def __init__(self,app):
        self.app=app
        self.lock=threading.Lock()
        self.wake=threading.Condition(self.lock)
        self.jobs=OrderedDict()
        self.thread=None
        self.closed=False
        self.token=None

    @property
    def folder(self):
        return cache_manager.preview_folder(self.app)

    def submit(self,project,short,segments):
        job=SimpleNamespace(id=uuid.uuid4().hex,project=project,short=short,segments=segments,state='queued',done=[],
            failed=[],error=None,cancelled=False,total=len(segments))
        with self.lock:
            if sum(j.state in ('queued','rendering','waiting') for j in self.jobs.values())>=MAX_JOBS:raise ValueError(BUSY)
            self.jobs[job.id]=job
            for old in [j.id for j in self.jobs.values() if j.project is None][:max(0,len(self.jobs)-MAX_HISTORY)]:self.jobs.pop(old)
            if self.thread is None:
                self.thread=threading.Thread(target=self.loop,name='preview-cache',daemon=True);self.thread.start()
                atexit.register(self.close)
            self.wake.notify_all()
        return job

    def report(self,job,since=0):
        with self.lock:
            percent=100 if job.state=='complete' else min(99,round((len(job.done)+len(job.failed))*100/job.total))
            return {'id':job.id,'state':job.state,'percent':percent,'total':job.total,'done':job.done[since:],'next':len(job.done),
                    'failed':list(job.failed),'error':job.error}

    def find(self,ident):
        with self.lock:job=self.jobs.get(ident) if type(ident) is str else None
        if job is None:raise ValueError(NO_JOB)
        return job

    def cancel(self,ident):
        job=self.find(ident)
        with self.lock:
            job.cancelled=True
            if job.state=='queued':job.state,job.project='cancelled',None
            token=self.token if job.state in ('rendering','waiting') else None
            self.wake.notify_all()
        if token:
            with contextlib.suppress(ValueError):self.app.cancel_render({'id':token})
        return self.report(job)

    def close(self):
        with self.lock:
            self.closed=True;token=self.token;self.wake.notify_all()
        if token:
            with contextlib.suppress(ValueError):self.app.cancel_render({'id':token})
        self.thread.join(timeout=4)

    def exporting(self):
        with self.app.LOCK:
            return any(row['state'] in ('queued','rendering') and not row.get('preview') for row in self.app.TASKS.values())

    def loop(self):
        with contextlib.suppress(OSError,ValueError):cache_manager.sweep(self.app)
        while True:
            with self.lock:
                job=next((j for j in self.jobs.values() if j.state=='queued'),None)
                if self.closed:return
                if job is None:
                    self.wake.wait(60);continue
                job.state='rendering'
            try:self.work(job)
            except Exception as error:
                job.error=str(error)[:600] or BROKEN
            with self.lock:
                job.state='cancelled' if job.cancelled else 'failed' if job.error and not job.done else 'complete'
                job.project=None
            with contextlib.suppress(OSError,ValueError):
                cache_manager.enforce(self.app,'previews',keep={s.key for s in job.segments})

    def work(self,job):
        app,folder=self.app,self.folder
        listed=app.hardware_diagnostics.build_encoders(app.FFMPEG)
        if listed is not None and 'libx264' not in listed:raise ValueError(NO_ENCODER)
        memo={};missing=[]
        for segment in job.segments:
            if usable(app,folder,segment.key,memo):
                touch(folder,segment.key);job.done.append(segment.key)
            else:missing.append(segment)
        waiting=deque(runs(missing));attempts=0
        while waiting and not job.cancelled and not self.closed:
            self.give_way(job)
            if job.cancelled or self.closed:break
            segments=waiting.popleft();attempts+=1
            if shutil.disk_usage(folder).free<MIN_FREE_BYTES+len(segments)*4*1024**2:raise ValueError(NO_SPACE)
            run,error,yielded=self.render(job,folder,segments)
            rest=segments[run.published:]
            if not rest or job.cancelled or self.closed:continue
            if yielded and not run.error:
                waiting.appendleft(rest);attempts-=1;continue
            if len(rest)>1 and attempts<MAX_ATTEMPTS:
                # Find the segment that cannot be rendered instead of losing the whole run.
                half=len(rest)//2;waiting.extendleft((rest[half:],rest[:half]));continue
            job.error=run.error or error or BROKEN
            job.failed.extend({'key':s.key,'error':job.error} for s in rest)

    def give_way(self,job):
        while self.exporting() and not job.cancelled and not self.closed:
            with self.lock:
                job.state='waiting';self.wake.wait(.5)
        job.state='rendering'

    def render(self,job,folder,segments):
        app=self.app;token=uuid.uuid4().hex;yielded=False
        def should_stop():
            nonlocal yielded
            yielded=yielded or self.exporting()
            return yielded or job.cancelled or self.closed
        run=Run(app,folder,segments,job.short,should_stop,job.done.append)
        finished=threading.Event()
        def guard():
            # FFmpeg reports nothing before its first frame, and an export must not wait for that.
            while not finished.wait(.2):
                if should_stop():
                    with contextlib.suppress(ValueError):app.cancel_render({'id':token})
                    return
        with app.LOCK:app.TASKS[token]={'state':'queued','percent':0,'renderFormat':'mp4','preview':True}
        with self.lock:self.token=token
        threading.Thread(target=guard,name='preview-guard',daemon=True).start()
        try:
            app.render(job.project,token,run.region,'mp4',preview=run)
            with app.LOCK:row=dict(app.TASKS[token])
            return run,row.get('error'),yielded
        finally:
            finished.set()
            with self.lock:self.token=None
            with app.LOCK:app.TASKS.pop(token,None);app.ACTIVE_RENDER.pop(token,None)


def register(registry):
    app=registry.app
    worker=Worker(app)

    def keys_of(value,limit=MAX_SEGMENTS):
        if type(value) is not list or len(value)>limit or any(type(k) is not str or not KEY.match(k) for k in value):raise ValueError(INVALID)
        return value

    def status(request):
        count,size=cache_manager.usage(app,'previews')
        return {'seconds':SEGMENT_SECONDS,'sizes':list(SIZES),'count':count,'bytes':size,
                'limit':cache_manager.settings(app)['limits']['previews'],
                'jobs':[worker.report(j,len(j.done)) for j in list(worker.jobs.values()) if j.state in ('queued','rendering','waiting')]}

    def lookup(request):
        folder=worker.folder;memo={};ready=[]
        for key in keys_of(request.json(64*1024,keys=('keys',))['keys']):
            if usable(app,folder,key,memo):touch(folder,key);ready.append(key)
        return {'ready':ready}

    def render(request):
        body=request.json(2*1024**2+128*1024,keys=('project','size','segments'))
        if body['size'] not in SIZES or type(body['size']) is not int:raise ValueError(INVALID)
        project=prepared(app,body['project'])
        return 202,worker.report(worker.submit(project,body['size'],parse_segments(project,body['segments'])))

    def job(request):
        if not JOB.match(request.tail):raise ValueError(NO_JOB)
        since=request.arg('since','0')
        return worker.report(worker.find(request.tail),int(since) if re.fullmatch(r'[0-9]{1,4}',since) else 0)

    def cancel(request):
        return worker.cancel(request.json(1024,keys=('id',))['id'])

    def delete(request):
        keys=keys_of(request.json(128*1024,keys=('keys',))['keys'],2*MAX_SEGMENTS)
        return cache_manager.remove_previews(app,keys)

    def file(request):
        if not KEY.match(request.tail) or not usable(app,worker.folder,request.tail,{}):raise FileNotFoundError(INVALID)
        touch(worker.folder,request.tail)
        request.file(worker.folder/(request.tail+'.mp4'))

    registry.get('preview-cache/status',status)
    registry.post('preview-cache/lookup',lookup)
    registry.post('preview-cache/render',render)
    registry.get('preview-cache/job/*',job)
    registry.post('preview-cache/cancel',cancel)
    registry.post('preview-cache/delete',delete)
    registry.get('preview-cache/file/*',file)
