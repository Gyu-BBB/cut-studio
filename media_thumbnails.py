"""Small pictures of source frames for the clips on the timeline.

A picture shows the source frame that the renderer puts at one place of a clip. The browser asks
only for clips near the visible part of the timeline and repeats the request while it waits. A
small queue extracts the pictures from the original media, stores them below DATA/thumbnails and
stops as soon as no window asks for them any more. The originals are only read.

A picture is named by a rule and whole numbers, where ``fps`` is the project frame rate:

``still``                   the image itself
``at n``                    the last source frame that is not later than n/fps (normal speed)
``near n``                  source frame n of media with the project frame rate (reverse, speed curve)
``after n``                 the first source frame from n/fps on (freeze frame)
``rate source percent n``   frame n of a clip with constant speed that starts at source/fps
"""
from __future__ import annotations
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass

FOLDER='thumbnails'
VERSION=1
HEIGHT=96
RULES={'still':0,'at':1,'near':1,'after':1,'rate':3}
RATES=(50,75,125,150,200)
MAX_FRAME=100*3600*60
MAX_WANTED=64
MAX_CLIENTS=8
MAX_STATUS=500
LEASE=6.0            # seconds a request keeps its pictures in the queue
WORKERS=2
STRIP=8              # pictures of one decoder run
STRIP_SECONDS=4
REACHES=(1,4,16,64,256)  # seconds before a target, searched for a frame that is held until then
TIMEOUT=30
RETRY_AFTER=60.0
MAX_BYTES=256*1024*1024
TOKEN=re.compile(r'[0-9a-f]{32}\Z')
DIGEST=re.compile(r'[0-9a-f]{64}\Z')
FIRST_FRAME=re.compile(r'\bn:\s*0\s+pts:\s*-?\d+\s+pts_time:\s*(-?[0-9.]+(?:e[-+]?\d+)?)')
INVALID='썸네일 요청 형식이 올바르지 않아요.'


@dataclass(frozen=True)
class Job:
    digest:str
    asset:str
    fps:int
    rule:str
    numbers:tuple

    @property
    def family(self):
        """Pictures of one family can come from the same decoder run."""
        return self.asset,self.fps,self.rule,self.numbers[:-1]

    @property
    def seconds(self):
        """Distance along the source, to find neighbours that fit into one run."""
        if not self.numbers:return 0
        return self.numbers[-1]/self.fps*(self.numbers[1]/100 if self.rule=='rate' else 1)


def parse_want(row,fps):
    """Check one row ``[assetId, rule, *numbers]`` and return its parts."""
    if type(row) is not list or not 2<=len(row)<=5 or type(row[0]) is not str or row[1] not in RULES:raise ValueError(INVALID)
    asset,rule,*numbers=row
    if len(numbers)!=RULES[rule] or any(type(n) is not int or not 0<=n<=MAX_FRAME for n in numbers):raise ValueError(INVALID)
    if rule=='rate' and numbers[1] not in RATES:raise ValueError(INVALID)
    return asset,rule,tuple(numbers)


def digest_of(asset,stat,fps,rule,numbers):
    """Name of a picture. A replaced source file gets new names."""
    parts=[VERSION,HEIGHT,asset['id'],asset['filename'],stat.st_size,stat.st_mtime_ns,fps,rule,*numbers]
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


PICTURE=(f"scale=w='min({HEIGHT*4},max(2,trunc({HEIGHT}*dar/2)*2))':h={HEIGHT}:flags=bilinear,setsar=1,"
         'format=gbrap,premultiply=inplace=1,format=yuvj420p')


def strip_input(rule,numbers,fps,reach,origin=None,percent=100):
    """Where to start reading for ascending frame ``numbers``.

    Returns ``(seek, length, clock, first)``: whole seconds to seek to, seconds to read, the filters
    that turn the decoded frames into sequence frames, and the number of the first of those frames.
    Whole seconds are exact in every time base, so a source frame on a frame boundary stays there.
    """
    base=numbers[0]//fps
    if rule=='rate':
        at=lambda n:origin/1_000_000+n/fps*percent/100
        seek=max(0,int(at(base*fps))-reach)
        shift=seek*1_000_000-origin
        clock=f'settb=AVTB,setpts=(PTS{shift:+d})*100/{percent}-2,fps={fps}:start_time={base}:round=up'
        return seek,at(numbers[-1])-seek+1,clock,base*fps
    seek=max(0,base-reach)
    clock=f"fps={fps}:start_time={base-seek}:round={'near' if rule=='near' else 'up'}"
    return seek,numbers[-1]/fps-seek+1,clock,base*fps


def strip_command(ffmpeg,demux,path,folder,job,numbers,reach=1,origin=None):
    """FFmpeg arguments that write one JPEG for each of ``numbers`` into ``folder``."""
    head=[ffmpeg,'-nostdin','-hide_banner','-nostats','-loglevel','info','-threads','2',*demux]
    tail=['-map','0:v:0','-an','-sn','-dn','-fps_mode','passthrough','-frames:v',str(len(numbers)),
          '-q:v','4','-f','image2',str(folder/'%d.jpg')]
    if job.rule=='still':return [*head,'-i',str(path),'-vf',PICTURE,*tail]
    if job.rule=='after':
        seek=numbers[0]/job.fps
        return [*head,*(['-ss',f'{seek:.6f}'] if seek else []),'-i',str(path),'-vf',PICTURE,*tail]
    percent=job.numbers[1] if job.rule=='rate' else 100
    seek,length,clock,first=strip_input(job.rule,numbers,job.fps,reach,origin,percent)
    chosen='+'.join(f'eq(n,{n-first})' for n in numbers)
    # Past the end of the source its last frame stays, as in a player that has reached the end. The
    # frame count is limited, because `select` would drop endless copies without ever finishing.
    count=numbers[-1]-first+1
    chain=f"showinfo=checksum=0,{clock},tpad=stop={count}:stop_mode=clone,trim=end_frame={count},select='{chosen}',{PICTURE}"
    return [*head,*(['-ss',str(seek)] if seek else []),'-t',f'{length:.6f}','-i',str(path),'-vf',chain,*tail]


def first_time(log):
    """Seconds from the seek point to the first decoded frame, read from the showinfo lines."""
    found=FIRST_FRAME.search(log)
    return float(found[1]) if found else None


def held_before(rule,numbers,fps,seek,first,origin=None,percent=100):
    """Whether decoding started at or before the frame that is on screen at the first number."""
    if first is None:return False
    target=(origin/1_000_000+numbers[0]/fps*percent/100 if rule=='rate' else (numbers[0]+(.5 if rule=='near' else 0))/fps)-seek
    return first<=target+.000002


class Cancelled(Exception):
    """No window wants the pictures of this run any more."""


class Thumbnails:
    def __init__(self,app):
        self.app=app
        self.root=app.DATA/FOLDER
        self.ready=threading.Condition()
        self.clients=OrderedDict()   # token -> (end of the lease, jobs in order)
        self.running=set()
        self.failed={}               # digest -> (retry time, reason)
        self.origins=OrderedDict()   # first frame of clips with constant speed
        self.threads=[]
        self.bytes=None

    # -- Requests -----------------------------------------------------------
    def path(self,digest):
        return self.root/digest[:2]/(digest+'.jpg')

    def _source(self,asset_id):
        asset,path=self.app.read_asset(asset_id)
        if asset.get('type') not in ('image','video'):raise ValueError(INVALID)
        return asset,path

    def request(self,client,fps,rows):
        """Replace what this window wants and return the state of every picture."""
        sources={};jobs=[];items=[];now=time.monotonic()
        for asset_id,rule,numbers in rows:
            if asset_id not in sources:
                try:
                    asset,path=self._source(asset_id);sources[asset_id]=(asset,path.stat())
                except (OSError,ValueError):sources[asset_id]=None
            if sources[asset_id] is None:
                items.append({'state':'missing'});continue
            asset,stat=sources[asset_id]
            if (rule=='still')!=(asset['type']=='image'):raise ValueError(INVALID)
            job=Job(digest_of(asset,stat,fps,rule,numbers),asset_id,fps,rule,numbers)
            if self.path(job.digest).is_file():items.append({'state':'ready','id':job.digest});continue
            retry,reason=self.failed.get(job.digest,(0,None))
            if retry>now:items.append({'state':'failed','reason':reason});continue
            jobs.append(job);items.append({'state':'queued','id':job.digest})
        with self.ready:
            self.clients.pop(client,None)
            if jobs:self.clients[client]=(now+LEASE,jobs)
            while len(self.clients)>MAX_CLIENTS:self.clients.popitem(last=False)
            if jobs and not self.threads:
                self.threads=[threading.Thread(target=self._work,name=f'thumbnails-{i}',daemon=True) for i in range(WORKERS)]
                for thread in self.threads:thread.start()
            self.ready.notify_all()
        return items

    def _wanted(self):
        """Jobs of all live requests, the newest window first. Needs the lock."""
        now=time.monotonic()
        for client in [c for c,(until,_) in self.clients.items() if until<=now]:del self.clients[client]
        jobs=OrderedDict()
        for _,rows in reversed(self.clients.values()):
            for job in rows:jobs.setdefault(job.digest,job)
        return jobs

    # -- Queue --------------------------------------------------------------
    def _take(self):
        """The next jobs that one decoder run can serve, or None after a pause."""
        with self.ready:
            now=time.monotonic()
            free=[job for digest,job in self._wanted().items()
                  if digest not in self.running and self.failed.get(digest,(0,None))[0]<=now and not self.path(digest).is_file()]
            if not free:
                self.ready.wait(1);return None
            lead=free[0];strip=[lead]
            if lead.rule in ('at','near','rate'):
                near=[job for job in free if job.family==lead.family and 0<=job.seconds-lead.seconds<=STRIP_SECONDS]
                strip=sorted(near,key=lambda job:job.seconds)[:STRIP]
            self.running.update(job.digest for job in strip)
            return strip

    def _work(self):
        while True:
            strip=self._take()
            if strip is None:continue
            reason=None
            try:self._extract(strip)
            except Cancelled:pass
            except FileNotFoundError:reason='missing'
            except Exception:reason='decode'
            finally:
                with self.ready:
                    now=time.monotonic()
                    self.failed={d:v for d,v in self.failed.items() if v[0]>now}
                    if reason:self.failed.update({job.digest:(now+RETRY_AFTER,reason) for job in strip})
                    self.running.difference_update(job.digest for job in strip)

    def _run(self,command,folder,strip):
        """Run FFmpeg while somebody waits for the result, and return its log."""
        log=folder/'log'
        with log.open('wb') as sink:
            process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=sink)
            end=time.monotonic()+TIMEOUT
            try:
                while True:
                    try:code=process.wait(.1);break
                    except subprocess.TimeoutExpired:pass
                    with self.ready:wanted=self._wanted()
                    if not any(job.digest in wanted for job in strip):raise Cancelled
                    if time.monotonic()>end:raise TimeoutError
            finally:
                if process.poll() is None:process.kill();process.wait()
        if code:raise ValueError('thumbnail decoder')
        return log.read_text('utf-8','replace')

    def _origin(self,strip,demux,path,folder):
        """Microseconds of the first frame that a clip with constant speed decodes."""
        source,fps=strip[0].numbers[0],strip[0].fps
        stat=path.stat();key=(str(path),stat.st_size,stat.st_mtime_ns,source,fps)
        with self.ready:known=self.origins.get(key)
        if known is None:
            seek=round(source/fps*1_000_000)
            command=[self.app.FFMPEG,'-nostdin','-hide_banner','-nostats','-loglevel','info','-threads','2',*demux,
                     *(['-ss',f'{seek/1_000_000:.6f}'] if seek else []),'-i',str(path),'-map','0:v:0',
                     '-frames:v','1','-vf','settb=AVTB,showinfo=checksum=0','-f','null','-']
            first=first_time(self._run(command,folder,strip))
            if first is None:raise ValueError('thumbnail origin')
            known=seek+round(first*1_000_000)
            with self.ready:
                self.origins[key]=known
                while len(self.origins)>512:self.origins.popitem(last=False)
        return known

    def _extract(self,strip):
        lead=strip[0];_,path=self._source(lead.asset)
        demux=self.app.file_input(path.suffix.lower())
        numbers=[job.numbers[-1] for job in strip] if lead.numbers else [0]
        self.root.mkdir(parents=True,exist_ok=True)
        folder=self.root/('.work-'+uuid.uuid4().hex);folder.mkdir()
        try:
            origin=self._origin(strip,demux,path,folder) if lead.rule=='rate' else None
            percent=lead.numbers[1] if lead.rule=='rate' else 100
            for reach in REACHES:
                log=self._run(strip_command(self.app.FFMPEG,demux,path,folder,lead,numbers,reach,origin),folder,strip)
                if lead.rule in ('still','after'):break
                seek=strip_input(lead.rule,numbers,lead.fps,reach,origin,percent)[0]
                if not seek or held_before(lead.rule,numbers,lead.fps,seek,first_time(log),origin,percent):break
            for i,job in enumerate(strip,1):self._publish(folder/f'{i}.jpg',job.digest)
        finally:shutil.rmtree(folder,ignore_errors=True)
        self._prune()

    # -- Files --------------------------------------------------------------
    def _publish(self,picture,digest):
        target=self.path(digest);target.parent.mkdir(parents=True,exist_ok=True)
        size=picture.stat().st_size
        os.replace(picture,target)
        with self.ready:
            if self.bytes is not None:self.bytes+=size

    def _prune(self):
        """Delete the pictures that were not shown for the longest time once the folder is too large."""
        with self.ready:
            if self.bytes is not None and self.bytes<=MAX_BYTES:return
            for folder in self.root.glob('.work-*'):
                # Left behind when the server was stopped in the middle of a run.
                try:stale=time.time()-folder.stat().st_mtime>3600
                except OSError:continue
                if stale:shutil.rmtree(folder,ignore_errors=True)
            rows=[]
            for path in self.root.glob('??/*.jpg'):
                try:stat=path.stat();rows.append((stat.st_mtime,stat.st_size,path))
                except OSError:continue
            total=sum(size for _,size,_ in rows)
            if total>MAX_BYTES:
                for _,size,path in sorted(rows,key=lambda row:row[0]):
                    if total<=MAX_BYTES*.8:break
                    try:path.unlink();total-=size
                    except OSError:continue
            self.bytes=total

    def image(self,digest):
        path=self.path(digest)
        try:os.utime(path)
        except OSError:return None
        return path


def register(registry):
    shelf=Thumbnails(registry.app)

    def request(req):
        body=req.json(32*1024,keys=('client','fps','want'))
        if type(body['client']) is not str or not TOKEN.match(body['client']):raise ValueError(INVALID)
        if body['fps'] not in (24,25,30,50,60) or type(body['fps']) is not int:raise ValueError(INVALID)
        if type(body['want']) is not list or len(body['want'])>MAX_WANTED:raise ValueError(INVALID)
        return {'items':shelf.request(body['client'],body['fps'],[parse_want(row,body['fps']) for row in body['want']])}

    def image(req):
        path=shelf.image(req.tail) if DIGEST.match(req.tail) else None
        if path is None:return 404,{'error':'파일을 찾지 못했어요.'}
        return req.file(path)

    def status(req):
        """Which of these assets have no readable source file."""
        ids=req.json(64*1024,keys=('assets',))['assets']
        if type(ids) is not list or len(ids)>MAX_STATUS or any(type(i) is not str for i in ids):raise ValueError(INVALID)
        missing=[]
        for asset_id in dict.fromkeys(ids):
            try:registry.app.read_asset(asset_id)
            except (OSError,ValueError):missing.append(asset_id)
        return {'missing':missing}

    registry.post('thumbnails/request',request)
    registry.get('thumbnails/image/*',image)
    registry.post('media-status',status)
