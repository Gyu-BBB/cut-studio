"""Durable render queue: one manifest file per batch, feeding the server's single render worker.

Every job keeps its own immutable project snapshot (stored once per content hash), its
settings, state, output name, size and SHA-256.  Files are replaced atomically, so the list
survives a browser reload and a server restart.  A job that was waiting or running when the
app stopped is marked as interrupted and runs again only when the person asks for it.

Jobs with a built-in format go through the same ``/api/render`` admission as the export
button.  Jobs with an extra profile call the same renderer with a carrier preset.  Exports
started with the export button are recorded here too, under the ID the browser already has.
"""
from __future__ import annotations
import contextlib
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import uuid
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZIP_STORED, ZipFile

import output_profiles
import video_effects_key

FOLDER='render-queue'
VERSION=1
MAX_WAITING=60
MAX_HISTORY=300
MAX_LOG=64*1024
MAX_ATTEMPTS=20
REQUEST=2*1024**2+128*1024
STEP_SECONDS=1800
ACTIVE=('queued','rendering')
FINAL=('complete','failed','cancelled','skipped','interrupted')
CONFLICTS=('rename','skip','replace')
TOKEN=re.compile(r'[0-9a-f]{32}\Z')
DIGEST=re.compile(r'[0-9a-f]{64}\Z')
BUSY='다른 렌더 작업이 끝난 뒤 다시 시도하세요.'
GONE='이 렌더 작업이 목록에 없어요.'
BAD='내보내기 작업 형식이 올바르지 않아요.'
# Built-in presets offered in a batch, with the extension the renderer gives them.
BUILTIN={'mp4':'.mp4','hevc':'.mp4','prores422':'.mov','prores4444Alpha':'.mov','wavPcm24':'.wav','flacPcm24':'.flac',
         'pngSequence':'.zip','tiffSequence':'.zip'}
OPTIONS=frozenset(('exportFormat','encodeAcceleration','outputSize','outputFps','videoBitrateKbps','audioBitrateKbps',
                   'loudnessTarget','loudnessPeak','stemsMasterReference','measureProgramLoudness','measureTrackLoudness'))
STAGES={'packaging':'packaging','audioPackaging':'packaging','loudnessMeasure':'loudness','loudnessApply':'loudness','loudnessVerify':'loudness'}


class Issue(ValueError):
    """A failure with a stable code, so the browser can show the right hint."""
    def __init__(self,code,message):
        super().__init__(message);self.code=code


class Cancelled(Exception):
    pass


# -- Pure helpers ----------------------------------------------------------------
def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def safe_name(text,extension):
    """A file name that is valid on macOS and Windows volumes, always inside the export folder."""
    if type(text) is not str or len(text)>400:raise ValueError('파일 이름이 올바르지 않아요.')
    name=unicodedata.normalize('NFC',text)
    name=''.join(' ' if unicodedata.category(c).startswith('C') else c for c in name)
    name=re.sub(r'[/\\:*?"<>|]','_',name)
    name=re.sub(r'\s+',' ',name).strip(' .')
    if name.lower().endswith(extension):name=name[:-len(extension)].rstrip(' .')
    name=name.encode('utf-8')[:180].decode('utf-8','ignore').rstrip(' .')
    if not name:raise ValueError('파일 이름을 입력하세요.')
    return name+extension


def numbered(name,n):
    if n==1:return name
    stem,dot,extension=name.rpartition('.')
    return f'{stem} ({n}){dot}{extension}'


def failure_code(message):
    """Sort an engine or validation message into the causes the interface explains."""
    text=message.lower()
    for code,words in (('disk',('no space left','공간이 부족','disk quota')),('font',('글꼴',)),
                       ('encoder',('unknown encoder','인코더','encoder not found')),
                       ('media',('no such file','파일을 찾지 못','invalid data found','미디어')),
                       ('memory',('cannot allocate memory','out of memory','-max_alloc')),
                       ('settings',('지원하지','선택하세요','지정하세요','설정','구간','범위')),
                       ('engine',('ffmpeg',))):
        if any(word in text for word in words):return code
    return 'other'


def estimate(percent,since,changed,now):
    """Remaining seconds and how far to trust them, from the speed measured so far."""
    if percent<=0 or percent>=100 or changed<=since:return None,'none'
    spent=changed-since
    left=max(0.0,spent*(100-percent)/percent-(now-changed))
    return left,'low' if percent<10 or spent<3 else 'medium' if percent<40 else 'high'


def redact(text,pairs):
    """Replace private folders with short names.  Longest first, so nested folders stay readable."""
    for path,label in sorted(pairs,key=lambda row:-len(row[0])):
        if len(path)>1:
            text=text.replace(path,label).replace(path.replace('\\','\\\\'),label)
    return text


def place(source,folder,name,*,replace=False):
    """Move ``source`` to ``folder/name``.  An existing file is never overwritten unless ``replace`` is set."""
    if replace:
        os.replace(source,folder/name);return folder/name
    for n in range(1,1000):
        target=folder/numbered(name,n)
        try:os.link(source,target)
        except FileExistsError:continue
        except OSError:
            # A volume without hard links: create the name exclusively, then copy.
            try:
                with target.open('xb') as out,source.open('rb') as data:shutil.copyfileobj(data,out,1<<20)
            except FileExistsError:continue
            except OSError:
                target.unlink(missing_ok=True);raise
        source.unlink();return target
    raise Issue('conflict','같은 이름의 파일이 너무 많아요. 다른 이름을 사용하세요.')


def file_hash(path,stop=lambda:False):
    found=hashlib.sha256()
    with path.open('rb') as data:
        while chunk:=data.read(1<<22):
            if stop():raise Cancelled
            found.update(chunk)
    return found.hexdigest()


def read_range(value,total):
    """``{startFrame,endFrame,label}`` inside the timeline, or None for the whole of it."""
    if value is None:return None
    if type(value) is not dict or set(value)!={'startFrame','endFrame','label'} or type(value['label']) is not str or len(value['label'])>200:raise ValueError(BAD)
    start,end=value['startFrame'],value['endFrame']
    if type(start) is not int or type(end) is not int or not 0<=start<end<=total:
        raise ValueError('시작과 끝은 타임라인 안에 있고 시작이 끝보다 빨라야 해요.')
    return dict(value)


def read_settings(value):
    """Settings of one job: an extra profile, or a built-in format with the export dialog's options."""
    if type(value) is not dict:raise ValueError(BAD)
    if 'profile' in value:return output_profiles.normalize(value)
    if value.get('exportFormat') not in BUILTIN or not set(value)<=OPTIONS-{'measureProgramLoudness','measureTrackLoudness'}:
        raise ValueError('지원하지 않는 내보내기 형식이에요.')
    return {key:item for key,item in value.items() if item is not None}


def extension_of(settings):
    return output_profiles.PROFILES[settings['profile']].ext if 'profile' in settings else BUILTIN[settings['exportFormat']]


def read_batch(value,name):
    """A manifest from disk.  Anything unexpected refuses the whole file and leaves it alone."""
    def need(ok):
        if not ok:raise ValueError('manifest')
    need(type(value) is dict and value.get('version')==VERSION and value.get('id')==name and TOKEN.match(name) is not None)
    need(type(value.get('name')) is str and type(value.get('jobs')) is list and 0<len(value['jobs'])<=MAX_WAITING and value.get('origin') in ('direct','queue'))
    for job in value['jobs']:
        need(type(job) is dict and type(job.get('id')) is str and TOKEN.match(job['id']) is not None and job.get('state') in ACTIVE+FINAL)
        need(type(job.get('snapshot')) is str and DIGEST.match(job['snapshot']) is not None and type(job.get('settings')) is dict)
        need(type(job.get('seq')) is int and type(job.get('attempts')) is int and job.get('conflict') in CONFLICTS and type(job.get('project')) is dict)
        output=job.get('output')
        need(output is None or type(output) is dict and type(output.get('filename')) is str and output['filename']==Path(output['filename']).name)
        need(job['state']!='complete' or output is not None)
    return value


class Loopback:
    """A render request from the queue, served by the same route as a request from the browser."""
    def __init__(self,path,value):
        self.path,self.body=path,json.dumps(value,ensure_ascii=False).encode('utf-8')
        self.headers={};self.close_connection=False;self.status=None;self.value=None

    def authority(self):return True

    def data(self,limit):
        if len(self.body)>limit:raise ValueError('요청 크기가 허용 범위를 넘어요.')
        return self.body

    def payload(self,status,value):self.status,self.value=status,value


class Queue:
    def __init__(self,app):
        self.app=app;self.lock=threading.RLock();self.wake=threading.Event()
        self.batches={};self.live={};self.stop=set();self.logs={}
        self.loaded=False;self.damaged=0;self.revision=0;self.sequence=0;self.thread=None;self.inside=threading.local()

    # -- Storage ------------------------------------------------------------------
    @property
    def folder(self):return self.app.DATA/FOLDER

    def ready(self):
        """Read the manifests once.  Nothing from an earlier run can still be rendering."""
        with self.lock:
            if self.loaded:return self
            self.loaded=True
            for path in sorted(self.folder.glob('*.json')) if self.folder.is_dir() else []:
                try:batch=read_batch(json.loads(path.read_text(encoding='utf-8')),path.stem)
                except (OSError,ValueError,RecursionError):
                    self.damaged+=1;continue
                self.batches[batch['id']]=batch;changed=False
                for job in batch['jobs']:
                    if job['state'] not in ACTIVE:continue
                    started=job['state']=='rendering'
                    job.update(state='interrupted',finished=time.time(),error={'code':'interrupted','message':
                        '렌더하는 중에 앱이 종료됐어요.' if started else '시작하기 전에 앱이 종료됐어요.'});changed=True
                    self.sweep(job)
                if changed:self.save(batch)
        return self

    def save(self,batch):
        with self.lock:
            self.revision+=1
            self.app.write_json(self.folder/(batch['id']+'.json'),batch)

    def sweep(self,job):
        """Remove the unfinished working files of one job of ours."""
        with contextlib.suppress(OSError):
            for path in self.app.EXPORTS.glob(f"cut-queue-{job['id']}*"):path.unlink(missing_ok=True)
            for path in self.app.EXPORTS.glob(f".cut-queue-{job['id']}*"):shutil.rmtree(path,ignore_errors=True)

    def keep_snapshot(self,project):
        text=canonical(project);name=digest(text);path=self.folder/'snapshots'/(name+'.json')
        if not path.is_file():
            path.parent.mkdir(parents=True,exist_ok=True)
            temp=path.with_name('.'+uuid.uuid4().hex)
            try:
                temp.write_bytes(text.encode('utf-8'));os.replace(temp,path)
            finally:temp.unlink(missing_ok=True)
        return name

    def snapshot(self,job):
        path=self.folder/'snapshots'/(job['snapshot']+'.json')
        try:text=path.read_bytes().decode('utf-8')
        except (OSError,UnicodeDecodeError):raise Issue('snapshot','저장해 둔 프로젝트 스냅샷을 찾지 못했어요.') from None
        if digest(text)!=job['snapshot']:raise Issue('snapshot','저장해 둔 프로젝트 스냅샷이 바뀌어 실행하지 않았어요.')
        return json.loads(text)

    def media(self,project):
        """Size and time of every file the timeline uses, to notice a replaced source."""
        out={}
        mattes={fx.get('matteAsset') for fx in video_effects_key.mattes(project)}
        for aid in sorted({c['assetId'] for c in project.get('clips',[]) if type(c) is dict and type(c.get('assetId')) is str}|{m for m in mattes if type(m) is str}):
            try:
                facts=self.app.read_asset(aid)[1].stat();out[aid]=[facts.st_size,facts.st_mtime_ns]
            except (OSError,ValueError,KeyError):continue
        return out

    def find(self,id_):
        for batch in self.batches.values():
            for job in batch['jobs']:
                if job['id']==id_:return batch,job
        raise ValueError(GONE)

    def every(self):
        with self.lock:return [(b,j) for b in self.batches.values() for j in b['jobs']]

    def number(self):
        """The next place in the queue."""
        self.sequence=max([self.sequence,*(j['seq'] for _,j in self.every())])+1
        return self.sequence

    def trim(self):
        """Forget the oldest finished batches; exported files always stay."""
        while len(self.every())>MAX_HISTORY:
            old=[b for b in self.batches.values() if all(j['state'] in FINAL for j in b['jobs'])]
            if not old:return
            self.drop(min(old,key=lambda b:b['created']))

    def drop(self,batch,ids=None):
        gone=[j for j in batch['jobs'] if ids is None or j['id'] in ids]
        batch['jobs']=[j for j in batch['jobs'] if j not in gone]
        path=self.folder/(batch['id']+'.json')
        if batch['jobs']:self.save(batch)
        else:
            self.batches.pop(batch['id'],None);self.revision+=1;path.unlink(missing_ok=True)
        used={j['snapshot'] for _,j in self.every()}
        for job in gone:
            (self.folder/'logs'/(job['id']+'.txt')).unlink(missing_ok=True)
            if job['snapshot'] not in used:(self.folder/'snapshots'/(job['snapshot']+'.json')).unlink(missing_ok=True)

    # -- Planning -----------------------------------------------------------------
    def renderable(self,project):
        """The ordinary validated project behind a request, group and subclip projects included."""
        app=self.app;native=project
        if type(project) is dict and project.get('version')==app.clip_groups.VERSION:native=app.clip_groups.render_project({**project,'exportFormat':'mp4'})
        if type(native) is dict and native.get('version')==app.subclips.VERSION:
            valid=app.validate({k:v for k,v in native.items() if k not in OPTIONS},allow_subclips=True)
            return {**{k:v for k,v in valid.items() if k!=app.subclips.KEY},'version':1}
        return app.validate(native,allow_clip_groups=True)

    def frames(self,project):return round(self.app.track_matte.end_time(project)*project['fps'])

    def owner(self,name):
        """The finished job whose untouched result has this name, if the file is ours."""
        path=self.app.EXPORTS/name
        for _,job in reversed(self.every()):
            output=job.get('output')
            if job['state']=='complete' and output and output['filename']==name and not output.get('replacedBy') and output.get('sha256'):
                return job if path.is_file() and path.stat().st_size==output['size'] and file_hash(path)==output['sha256'] else None
        return None

    def plan(self,value):
        """Check a batch without queueing it: every job, its frame count, name and conflicts."""
        if type(value) is not dict or type(value.get('jobs')) is not list or not 0<len(value['jobs'])<=MAX_WAITING:raise ValueError(BAD)
        if value.get('conflict','rename') not in CONFLICTS:raise ValueError(BAD)
        project=self.renderable(value.get('project'));total=self.frames(project)
        if total<=0:raise ValueError('타임라인에 클립을 추가한 뒤 내보내세요.')
        listed=output_profiles.engine(self.app.FFMPEG);rows=[];seen={}
        for item in value['jobs']:
            row={'error':None};rows.append(row)
            try:
                if type(item) is not dict or not {'name','range','settings'}<=set(item)<={'name','range','settings'}:raise ValueError(BAD)
                settings=read_settings(item['settings']);area=read_range(item['range'],total)
                if settings.get('exportFormat') in ('pngSequence','tiffSequence') and area is None:area={'startFrame':0,'endFrame':total,'label':''}
                name=safe_name(item['name'],extension_of(settings));ticks=(area['endFrame']-area['startFrame']) if area else total
                row.update(settings=settings,range=area,name=name,frames=ticks,seconds=ticks/project['fps'],exists=(self.app.EXPORTS/name).exists(),duplicate=name.lower() in seen)
                seen[name.lower()]=True
                self.check(settings,project,ticks,listed)
            except ValueError as error:row['error']=str(error)
        return project,rows

    def check(self,settings,project,ticks,listed):
        if 'profile' not in settings:return
        profile=output_profiles.PROFILES[settings['profile']]
        reason=output_profiles.missing(profile,listed,settings.get('audioCodec'))
        if reason:raise ValueError(reason)
        if profile.group=='animation' and ticks/project['fps']>output_profiles.ANIMATION_SECONDS:raise ValueError('애니메이션 이미지는 60초까지 만들 수 있어요. 구간을 줄이세요.')
        if profile.group=='sequence' and ticks>self.app.png_sequence.MAX_FRAMES:raise ValueError('이미지 시퀀스는 최대 240장까지 내보낼 수 있어요. 구간을 줄이세요.')
        if profile.codec:output_profiles.expectation(settings,project,ticks)

    # -- Commands -----------------------------------------------------------------
    def add(self,value):
        """Queue a batch.  Either every job is accepted or nothing changes."""
        raw=value.get('project') if type(value) is dict else None
        project,rows=self.plan(value)
        conflict=value.get('conflict','rename')
        bad=next((row['error'] for row in rows if row['error']),None)
        if bad:raise ValueError(bad)
        if conflict!='rename' and any(row['duplicate'] for row in rows):raise ValueError('파일 이름이 서로 같은 작업이 있어요. 이름 규칙에 {range}, {n} 또는 {format}를 넣으세요.')
        request=value.get('requestId')
        if type(request) is not str or not TOKEN.match(request):raise ValueError(BAD)
        title=value.get('title');title=title if type(title) is str and title.strip() else project['name']
        core={k:v for k,v in raw.items() if k not in OPTIONS}
        with self.lock:
            same=next((b for b in self.batches.values() if b.get('request')==request),None)
            if same:return same
            waiting=sum(j['state'] in ACTIVE for _,j in self.every())
            if waiting+len(rows)>MAX_WAITING:raise ValueError(f'대기열에는 최대 {MAX_WAITING}개까지 넣을 수 있어요. 지금 {waiting}개가 있어요.')
            batch={'version':VERSION,'id':uuid.uuid4().hex,'name':title.strip()[:120],'origin':'queue','created':time.time(),'request':request,'jobs':[]}
            snapshot=self.keep_snapshot(core);about=self.about(core,value,project);media=self.media(core)
            for row in rows:
                job=self.entry(uuid.uuid4().hex,snapshot,about,media,row,conflict)
                if value.get('reuse') is True:self.reuse(job)
                batch['jobs'].append(job)
            self.batches[batch['id']]=batch;self.save(batch);self.trim()
        self.start();return batch

    @staticmethod
    def about(core,value,project):
        edits=value.get('revision')
        return {'id':project['id'],'name':project['name'],'fps':project['fps'],'width':project['width'],'height':project['height'],
                'revision':edits if type(edits) is int and 0<=edits<2**53 else None,'unsaved':value.get('unsaved') is True}

    def entry(self,id_,snapshot,about,media,row,conflict):
        return {'id':id_,'seq':self.number(),'state':'queued','snapshot':snapshot,'project':about,'media':media,'settings':row['settings'],'range':row['range'],
                'frames':row['frames'],'name':row['name'],'conflict':conflict,'created':time.time(),'started':None,'finished':None,'attempts':0,
                'error':None,'output':None,'reused':None,'notes':[],'eta':{}}

    def reuse(self,job):
        """Point at an identical finished result after checking that its file is unchanged."""
        for _,old in reversed(self.every()):
            if old['state']=='complete' and (old['snapshot'],old['settings'],old['media'])==(job['snapshot'],job['settings'],job['media']) and self.same_area(old,job) and self.owner(old['output']['filename']) is old:
                job.update(state='complete',finished=time.time(),output=dict(old['output']),reused=old['id']);return

    @staticmethod
    def same_area(a,b):
        cut=lambda job:(job['range']['startFrame'],job['range']['endFrame']) if job['range'] else None
        return cut(a)==cut(b)

    def chosen(self,value,states):
        """Jobs named by ``ids`` or ``batch`` that are in one of ``states``."""
        if type(value) is not dict or set(value) not in ({'ids'},{'batch'}):raise ValueError(BAD)
        if 'batch' in value:
            if value['batch'] not in self.batches:raise ValueError(GONE)
            return [(self.batches[value['batch']],j) for j in self.batches[value['batch']]['jobs'] if j['state'] in states]
        ids=value['ids']
        if type(ids) is not list or not 0<len(ids)<=MAX_HISTORY or any(type(i) is not str for i in ids):raise ValueError(BAD)
        return [(b,j) for b,j in map(self.find,ids) if j['state'] in states]

    def cancel(self,value):
        with self.lock:
            rows=self.chosen(value,ACTIVE);tokens=[]
            for batch,job in rows:
                if job['state']=='queued' and batch['origin']=='queue':self.close(batch,job,'cancelled')
                else:
                    self.stop.add(job['id']);token=self.live.get(job['id'],{}).get('token')
                    if token:tokens.append(token)
        for token in tokens:self.app.cancel_render({'id':token})
        return len(rows)

    def retry(self,value):
        with self.lock:
            states=('failed','interrupted') if type(value) is dict and 'batch' in value else ('failed','interrupted','cancelled','skipped')
            rows=self.chosen(value,states)
            if not rows:raise ValueError('다시 시도할 작업이 없어요.')
            if any(j['attempts']>=MAX_ATTEMPTS for _,j in rows):raise ValueError('같은 작업을 너무 여러 번 시도했어요. 새 작업으로 추가하세요.')
            if sum(j['state'] in ACTIVE for _,j in self.every())+len(rows)>MAX_WAITING:raise ValueError(f'대기열에는 최대 {MAX_WAITING}개까지 넣을 수 있어요.')
            for batch,job in rows:
                job.update(state='queued',seq=self.number(),started=None,finished=None,error=None,eta={});batch['origin']='queue'
                if job['name'] is None:job['name']=safe_name(f"{job['project']['name']}{' · '+job['range']['label'] if job['range'] and job['range']['label'] else ''}",self.direct_extension(job))
            for batch in {b['id']:b for b,_ in rows}.values():self.save(batch)
        self.start();return len(rows)

    @staticmethod
    def direct_extension(job):
        found=BUILTIN.get(job['settings']['exportFormat'])
        if not found:raise ValueError('이 형식은 목록에서 다시 실행할 수 없어요. 내보내기 메뉴에서 다시 만들어 주세요.')
        return found

    def rerun(self,value):
        """Queue every job of a batch again from its own snapshots, as a new batch."""
        if type(value) is not dict or set(value)!={'batch','requestId'} or type(value['requestId']) is not str or not TOKEN.match(value['requestId']):raise ValueError(BAD)
        with self.lock:
            same=next((b for b in self.batches.values() if b.get('request')==value['requestId']),None)
            if same:return same
            old=self.batches.get(value['batch'])
            if old is None:raise ValueError(GONE)
            if sum(j['state'] in ACTIVE for _,j in self.every())+len(old['jobs'])>MAX_WAITING:raise ValueError(f'대기열에는 최대 {MAX_WAITING}개까지 넣을 수 있어요.')
            batch={'version':VERSION,'id':uuid.uuid4().hex,'name':old['name'],'origin':'queue','created':time.time(),'request':value['requestId'],'rerunOf':old['id'],'jobs':[]}
            for job in old['jobs']:
                name=job['name'] or safe_name(job['output']['filename'] if job['output'] else job['project']['name'],self.direct_extension(job))
                batch['jobs'].append(self.entry(uuid.uuid4().hex,job['snapshot'],job['project'],job['media'],{**job,'name':name},job['conflict']))
            self.batches[batch['id']]=batch;self.save(batch);self.trim()
        self.start();return batch

    def remove(self,value):
        with self.lock:
            rows=self.chosen(value,FINAL);groups={}
            for batch,job in rows:groups.setdefault(batch['id'],(batch,set()))[1].add(job['id'])
            for batch,ids in groups.values():self.drop(batch,ids)
            return len(rows)

    def verify(self,id_):
        """Read the finished file again and compare it with the recorded size and SHA-256."""
        with self.lock:
            batch,job=self.find(id_)
            if job['state']!='complete':raise ValueError('완료된 작업만 확인할 수 있어요.')
            output=dict(job['output'])
        path=self.result_path(output);same=file_hash(path)==output['sha256']
        with self.lock:
            job['output']['checked']={'at':time.time(),'ok':same};self.save(batch)
        return {'ok':same}

    def result_path(self,output):
        if output.get('replacedBy'):raise ValueError('이 결과는 새 작업의 결과로 교체됐어요.')
        path=self.app.EXPORTS/output['filename']
        if path.is_symlink() or not path.is_file():raise ValueError('완료한 파일을 찾지 못했어요. 옮겼거나 지웠을 수 있어요.')
        if path.stat().st_size!=output['size']:raise ValueError('파일이 만든 뒤에 바뀌었어요. 이 기록으로는 열지 않아요.')
        return path

    # -- Worker -------------------------------------------------------------------
    def start(self):
        with self.lock:
            if self.thread is None or not self.thread.is_alive():
                self.thread=threading.Thread(target=self.work,name='render-queue',daemon=True);self.thread.start()
        self.wake.set()

    def take(self):
        """The oldest waiting job, once no other render is active."""
        with self.lock:
            waiting=sorted(((b,j) for b,j in self.every() if j['state']=='queued' and b['origin']=='queue'),key=lambda row:row[1]['seq'])
            if not waiting:return None,False
            with self.app.LOCK:busy=any(t['state'] in ACTIVE for t in self.app.TASKS.values())
            if busy:return None,True
            batch,job=waiting[0]
            job.update(state='rendering',started=time.time(),attempts=job['attempts']+1,notes=[])
            self.live[job['id']]={'percent':0,'stage':'prepare','since':None,'changed':None,'token':None}
            # A full disk must not stop the worker; the job itself will report it.
            with contextlib.suppress(OSError):self.save(batch)
            return (batch,job),True

    def work(self):
        while True:
            found,more=self.take()
            if found is None:
                self.wake.wait(.3 if more else None);self.wake.clear();continue
            self.guard(*found,self.run)

    def guard(self,batch,job,action):
        """Run one job.  Whatever happens to it, the next one still gets its turn."""
        state,error='failed',None
        try:state=action(batch,job)
        except Cancelled:state='cancelled'
        except Issue as problem:error={'code':problem.code,'message':str(problem)[:1900]}
        except Exception as problem:
            message=str(problem)[:1900] or type(problem).__name__;error={'code':failure_code(message),'message':self.clean(message)}
        with self.lock:
            if state=='waiting':
                job.update(state='queued',attempts=job['attempts']-1);self.live.pop(job['id'],None);self.save(batch);return
            self.sweep(job);self.close(batch,job,state,error)

    def close(self,batch,job,state,error=None):
        live=self.live.pop(job['id'],{});self.stop.discard(job['id'])
        job.update(state=state,finished=time.time(),error=error)
        if state=='complete' and live.get('guess') and live['since']:
            spent=max(.001,time.time()-live['since'])
            job['eta']={mark:round((total-spent)/spent*100,1) for mark,total in live['guess'].items()}
        with contextlib.suppress(OSError):self.write_log(job,live.get('log',[]))
        with contextlib.suppress(OSError):self.save(batch)

    def run(self,batch,job):
        project=self.snapshot(job);valid=self.renderable(project)
        if self.media(project)!=job['media']:raise Issue('mediaChanged','대기열에 넣은 뒤 원본 미디어가 바뀌었거나 사라졌어요.')
        if job['conflict']=='skip' and (self.app.EXPORTS/job['name']).exists():
            job['notes']=['exists'];return 'skipped'
        self.inside.captions=[]
        try:
            if 'profile' in job['settings']:source=self.render_profile(job,valid)
            else:
                source=self.render_builtin(job,project)
                if source is None:return 'waiting'
            self.finish(batch,job,source,valid);return 'complete'
        finally:self.beside({})

    def beside(self,task):
        """Hold the caption files a render saved under its working name; those of an earlier pass go away."""
        for _,path in self.inside.captions:
            with contextlib.suppress(OSError):path.unlink()
        self.inside.captions=[(row['filename'][len(Path(task['filename']).stem):],self.app.EXPORTS/row['filename']) for row in task.get('companions',[])]

    def stage(self,job,name,percent=None):
        with self.lock:
            live=self.live.get(job['id'])
            if live is None:return
            now=time.time()
            if percent is not None and percent>live['percent']:
                live.update(percent=percent,changed=now)
                live['since']=live['since'] or now
                left,_=estimate(percent,live['since'],now,now)
                for mark in (40,60,80):
                    if percent>=mark and left is not None:live.setdefault('guess',{}).setdefault(str(mark),now-live['since']+left)
            elif percent is not None and live['since'] is None:live['since']=now
            live['stage']=name

    def follow(self,job,token,low=0,high=100,stage='render'):
        """Wait for one render of the worker and mirror its progress.  Returns its final record."""
        with self.lock:
            if job['id'] in self.live:self.live[job['id']]['token']=token
        while True:
            with self.app.LOCK:task=dict(self.app.TASKS[token])
            if job['id'] in self.stop and task['state'] in ACTIVE:
                self.app.cancel_render({'id':token});continue
            if task['state']=='rendering':
                self.stage(job,STAGES.get(task.get('phase'),stage),low+(high-low)*task['percent']/100)
            if task['state']=='cancelled':raise Cancelled
            if task['state']=='failed':raise ValueError(task.get('error') or '내보내기를 완료하지 못했어요.')
            if task['state']=='complete':return task
            time.sleep(.15)

    def render_builtin(self,job,project):
        request={**project,**job['settings']};route='/api/render'
        if job['range']:
            route='/api/render-range';fps=project['fps']
            request['exportRange']={'in':job['range']['startFrame']/fps,'out':job['range']['endFrame']/fps}
        call=Loopback(route,request);self.inside.token=None
        self.app.Handler.do_POST(call)
        if call.status!=202:
            message=(call.value or {}).get('error') or '렌더를 시작하지 못했어요.'
            if message==BUSY:return None
            raise ValueError(message)
        task=self.follow(job,call.value['id'],0,97)
        self.collect(job,call.value['id']);self.beside(task);job['encoder']=[task.get('encoderCodec'),task.get('encoderPath')]
        return self.app.EXPORTS/task['filename']

    def render_carrier(self,job,project,region,carrier,args,settings,low,high):
        app=self.app;token=uuid.uuid4().hex
        size=output_profiles.output_size.choice(settings.get('outputSize'),carrier,(project['width'],project['height'])) if args else None
        ticks=(region[1]-region[0]) if region else self.frames(project)
        rate=app.output_cadence.choice(settings.get('outputFps'),carrier,project['fps'],ticks) if args else None
        with app.LOCK:app.TASKS[token]={'state':'queued','percent':0,'renderFormat':carrier}
        plan=SimpleNamespace(policy='auto',args=args) if args else None
        app.POOL.submit(app.render,project,token,region,carrier,encoding_plan=plan,output_fps=rate,output_dimensions=size)
        try:task=self.follow(job,token,low,high)
        finally:self.collect(job,token)
        self.beside(task)
        return app.EXPORTS/task['filename']

    def tool(self,job,args,seconds,low,high,stage):
        """Run one FFmpeg step in the render worker, visible to its limit, its cancel and the shutdown check."""
        app=self.app;token=uuid.uuid4().hex
        command=[app.FFMPEG,'-hide_banner','-loglevel','warning','-nostdin','-y','-progress','pipe:1',*args]
        with app.LOCK:app.TASKS[token]={'state':'queued','percent':0,'renderFormat':stage}
        def step():
            if not app.update_task(token,state='rendering'):return
            try:
                with tempfile.TemporaryFile() as log,subprocess.Popen(command,stdout=subprocess.PIPE,stderr=log,stdin=subprocess.DEVNULL,text=True) as proc:
                    with app.LOCK:
                        stopped=app.TASKS[token]['state']=='cancelled'
                        if not stopped:app.ACTIVE_RENDER[token]=proc
                    if stopped:proc.terminate();return
                    timer=threading.Timer(STEP_SECONDS,proc.kill);timer.daemon=True;timer.start()
                    try:
                        for line in proc.stdout:
                            if line.startswith('out_time_us=') and line[12:].strip().isdigit():
                                app.update_task(token,percent=max(0,min(99,round(int(line[12:])/1e4/max(.001,seconds)))))
                        code=proc.wait()
                    finally:
                        timer.cancel()
                        with app.LOCK:app.ACTIVE_RENDER.pop(token,None)
                    log.seek(0);text=log.read(MAX_LOG).decode('utf-8','replace');self.record(token,command,text,code)
                    if code:raise ValueError('FFmpeg 변환 실패: '+text.strip()[:1500])
                app.update_task(token,state='complete',percent=100)
            except Exception as error:app.update_task(token,state='failed',error=str(error)[:1900])
        app.POOL.submit(step)
        try:self.follow(job,token,low,high,stage)
        finally:self.collect(job,token)

    def render_profile(self,job,project):
        """Render an extra profile into a private folder on the export volume and return the finished file."""
        settings=job['settings'];profile=output_profiles.PROFILES[settings['profile']];listed=output_profiles.engine(self.app.FFMPEG)
        reason=output_profiles.missing(profile,listed,settings.get('audioCodec'))
        if reason:raise Issue('encoder',reason)
        area=job['range'];total=self.frames(project);region=(area['startFrame'],area['endFrame']) if area else None
        seconds=job['frames']/project['fps'];temp=Path(tempfile.mkdtemp(prefix=f".cut-queue-{job['id']}-",dir=self.app.EXPORTS))
        # Author fields are written by the profile itself; the carrier must not add MOV-only tags.
        plain={k:v for k,v in project.items() if k!='projectMetadata'}
        plain.update({'name':'cut-queue-'+job['id'],output_profiles.COLOUR:bool(profile.codec) or profile.group=='animation'})
        def carrier(args,low,high,name,region=region):
            made=self.render_carrier(job,plain,region,profile.carrier,args,settings,low,high)
            target=temp/name;os.replace(made,target);return target
        final=temp/('result'+profile.ext)
        if profile.codec:
            args=lambda stage:output_profiles.carrier_args(profile,settings,project,listed,stage=stage,stats=temp/'pass')
            if settings.get('mode')=='twopass':
                carrier(args(1),0,45,'first.mkv').unlink()
                return carrier(args(2),45,96,final.name)
            return carrier(args(0),0,96,final.name)
        if profile.group=='animation':
            master=carrier(output_profiles.carrier_args(profile,settings,project,listed),0,70,'master.mkv')
            self.tool(job,output_profiles.animation_derive(profile,settings,master,final),seconds,70,96,'convert')
        elif profile.group=='audio':
            master=carrier(None,0,70,'master.wav')
            self.tool(job,output_profiles.audio_derive(profile,settings,project,master,final),seconds,70,92,'convert')
            job['meter']=self.meter(job,master,seconds)
        else:
            start,end=region or (0,total);pictures=temp/'png';made=temp/'made';pictures.mkdir();made.mkdir()
            archive=carrier(None,0,70,'frames.zip',(start,end));names=[f'frame_{n:08d}.png' for n in range(start,end)]
            with ZipFile(archive) as data:
                if sorted(data.namelist())!=names:raise Issue('verify','이미지 시퀀스의 프레임이 빠졌어요.')
                data.extractall(pictures,names)
            archive.unlink()
            self.tool(job,output_profiles.sequence_derive(profile,settings,project['fps'],start,pictures,made),seconds,70,90,'convert')
            wanted=[f'frame_{n:08d}.{output_profiles.SEQUENCE_EXT[profile.encoder]}' for n in range(start,end)]
            if sorted(p.name for p in made.iterdir())!=wanted:raise Issue('verify','이미지 시퀀스의 프레임 수가 달라요.')
            with ZipFile(final,'x',compression=ZIP_STORED) as out:
                for name in wanted:out.write(made/name,name)
        return final

    def meter(self,job,master,seconds):
        """Loudness and peak of the exact mix the audio file was made from."""
        self.stage(job,'meter')
        found=subprocess.run([self.app.FFMPEG,'-hide_banner','-nostats','-nostdin','-i',str(master),'-af','ebur128=peak=true:framelog=quiet','-f','null','-'],
                             capture_output=True,timeout=max(60,seconds),stdin=subprocess.DEVNULL,check=False)
        summary=found.stderr.decode('utf-8','replace').rpartition('Summary:')[2]
        def read(pattern):
            match=re.search(pattern,summary);value=float(match.group(1)) if match else math.nan
            return value if math.isfinite(value) else None
        lufs=read(r'I:\s+(-?[\d.]+) LUFS');peak=read(r'Peak:\s+(-?[\d.]+) dBFS')
        return {'lufs':lufs if lufs is not None and lufs>-70 else None,'peakDb':peak}

    def finish(self,batch,job,source,project):
        """Check the file, give it its name without overwriting anything, and record what was made."""
        app=self.app;halt=lambda:job['id'] in self.stop
        self.stage(job,'verify',97)
        report,problems=self.inspect(job,source,project);profile='profile' in job['settings']
        if problems and profile:raise Issue('verify','만든 파일이 설정과 달라 저장하지 않았어요. '+' '.join(problems))
        checksum=file_hash(source,halt);size=source.stat().st_size
        if halt():raise Cancelled
        self.stage(job,'publish',99);name=job['name'];old=None
        if name is None:target=source;self.inside.captions=[]
        else:
            old=self.owner(name) if job['conflict']=='replace' else None
            if job['conflict']=='skip' and (app.EXPORTS/name).exists():
                source.unlink();raise Issue('conflict','렌더하는 동안 같은 이름의 파일이 생겨 저장하지 않았어요.')
            target=place(source,app.EXPORTS,name,replace=old is not None)
            if target.name!=name:job['notes'].append('replaceRefused' if job['conflict']=='replace' else 'renamed')
            captions,self.inside.captions=self.inside.captions,[]
            for ending,path in captions:       # Players find captions by the name of the video.
                with contextlib.suppress(OSError,Issue):place(path,app.EXPORTS,target.stem+ending,replace=old is not None)
        with self.lock:
            if old is not None and old['id']!=job['id']:
                owner,_=self.find(old['id']);old['output']['replacedBy']=job['id'];self.save(owner)
            job['output']={'filename':target.name,'size':size,'sha256':checksum,'probe':report,'problems':problems}

    def inspect(self,job,path,project):
        if path.suffix=='.zip':
            with ZipFile(path) as data:entries=len([n for n in data.namelist() if n.startswith('frame_')])
            sequence='profile' in job['settings'] or 'Sequence' in job['settings']['exportFormat']
            return {'container':'zip','entries':entries},['프레임 수가 달라요.'] if sequence and entries!=job['frames'] else []
        if path.suffix=='.webp':
            try:return output_profiles.webp_summary(path),[]
            except (ValueError,OSError):return {},['완성한 파일을 읽지 못했어요.']
        found=subprocess.run(output_profiles.probe_args(self.app.FFPROBE,path),capture_output=True,timeout=300,stdin=subprocess.DEVNULL,check=False)
        if found.returncode:return {},['완성한 파일을 읽지 못했어요.']
        report=output_profiles.summary(found.stdout)
        if 'profile' in job['settings']:return report,output_profiles.differences(report,output_profiles.expectation(job['settings'],project,job['frames']))
        settings=job['settings'];want={'seconds':job['frames']/project['fps']}
        if settings['exportFormat'] not in BUILTIN:return report,[]      # source copies keep the source's own clock
        if settings['exportFormat'] in ('mp4','hevc','prores422','prores4444Alpha'):
            rate=settings.get('outputFps') or project['fps']
            want['video']={'codec':None,'frames':self.app.output_cadence.frame_count(rate,project['fps'],job['frames']),'size':None,'alpha':settings['exportFormat']=='prores4444Alpha'}
        return report,output_profiles.differences(report,want)

    # -- Exports started with the export button ------------------------------------
    def admitted(self,token,route,request,project):
        """Record a render the server just accepted, under the ID the browser already has."""
        if hasattr(self.inside,'token'):return      # the queue's own request
        if request.get('measureProgramLoudness') or request.get('measureTrackLoudness') is not None:return
        self.ready();core={k:v for k,v in (request if 'version' in request else project).items() if k not in OPTIONS}
        settings={k:v for k,v in request.items() if k in OPTIONS and v is not None and v is not False};settings.setdefault('exportFormat','mp4')
        fps=project['fps'];area=None;total=self.frames(project)
        if route=='/api/render-range':
            bounds=project['exportRange'];area={'startFrame':round(bounds['in']*fps),'endFrame':round(bounds['out']*fps),'label':''}
        with self.lock:
            snapshot=self.keep_snapshot(core)
            row={'settings':settings,'range':area,'frames':area['endFrame']-area['startFrame'] if area else total,'name':None}
            job=self.entry(token,snapshot,self.about(core,{},project),self.media(core),row,'rename')
            batch={'version':VERSION,'id':uuid.uuid4().hex,'name':project['name'],'origin':'direct','created':time.time(),'request':None,'jobs':[job]}
            job['attempts']=1;self.live[token]={'percent':0,'stage':'wait','since':None,'changed':None,'token':token}
            self.batches[batch['id']]=batch;self.save(batch);self.trim()
        threading.Thread(target=self.guard,args=(batch,job,self.watch),daemon=True).start()

    def watch(self,batch,job):
        token=job['id']
        while True:
            with self.app.LOCK:state=self.app.TASKS[token]['state']
            if state!='queued':break
            time.sleep(.15)
        with self.lock:job.update(state='rendering',started=time.time());self.save(batch)
        try:task=self.follow(job,token,0,97)
        finally:self.collect(job,token)
        self.finish(batch,job,self.app.EXPORTS/task['filename'],job['project'])
        return 'complete'

    # -- Logs ----------------------------------------------------------------------
    def clean(self,text):
        app=self.app
        return redact(text,[(str(app.EXPORTS),'<exports>'),(str(app.MEDIA),'<media>'),(str(app.DATA),'<data>'),
                            (tempfile.gettempdir(),'<temp>'),(str(Path.home()),'~')])

    def record(self,token,args,text,code):
        # Author fields are the person's own; the log only says that they were written.
        shown=[str(a) for a in args]
        shown=[a.partition('=')[0]+'=<hidden>' if n and shown[n-1].startswith('-metadata') else a for n,a in enumerate(shown)]
        with self.lock:
            self.logs[token]={'args':shown,'text':text,'code':code}
            while len(self.logs)>8:del self.logs[next(iter(self.logs))]   # renders nobody tracks

    def encoded(self,token,args,log,code):
        """Keep the engine's own words and its filter graph before the working folder disappears."""
        text=log.read_bytes()[:MAX_LOG].decode('utf-8','replace') if log.is_file() else ''
        graph=log.with_name('filters.txt')
        if graph.is_file():
            data=graph.read_bytes();text+=f'\n[filter graph sha256 {hashlib.sha256(data).hexdigest()}, {len(data)} bytes]\n'+data[:MAX_LOG].decode('utf-8','replace')
        self.record(token,args,text,code)

    def collect(self,job,token):
        with self.lock:
            entry=self.logs.pop(token,None)
            if entry and job['id'] in self.live:self.live[job['id']].setdefault('log',[]).append(entry)

    def write_log(self,job,runs):
        """A readable export log without private folders.  Its own hash is kept in the manifest."""
        head={key:job[key] for key in ('id','state','attempts','settings','range','frames','conflict','error','notes','output')}
        lines=['Cut Studio export log',f'app {self.app.APP_VERSION}',f"snapshot sha256 {job['snapshot']}",
               json.dumps(head,ensure_ascii=False,indent=2)]
        for n,entry in enumerate(runs,1):lines+=[f"\n--- FFmpeg run {n}, exit code {entry['code']}",' '.join(entry['args']),entry['text'].strip()]
        text=self.clean('\n'.join(lines)+'\n');path=self.folder/'logs'/(job['id']+'.txt');path.parent.mkdir(parents=True,exist_ok=True)
        temp=path.with_name('.'+uuid.uuid4().hex)
        try:
            temp.write_bytes(text.encode('utf-8'));os.replace(temp,path)
        finally:temp.unlink(missing_ok=True)
        job['log']=digest(text)

    # -- Views ---------------------------------------------------------------------
    def progress(self,job,now):
        live=self.live.get(job['id'])
        if live is None:return None
        since=live['since'] or job['started'];left,trust=estimate(live['percent'],live['since'] or 0,live['changed'] or 0,now) if live['since'] else (None,'none')
        return {'percent':round(live['percent'],1),'stage':live['stage'],'elapsed':round(now-since,1) if since else 0,
                'eta':None if left is None else round(left,1),'trust':trust,'cancelling':job['id'] in self.stop}

    def public(self,job):
        out={key:value for key,value in job.items() if key!='media'}
        if job['state']=='complete':
            output=job['output'];path=self.app.EXPORTS/output['filename']
            out['output']={**output,'present':not output.get('replacedBy') and path.is_file() and path.stat().st_size==output['size']}
        return out

    def view(self,known=None):
        with self.lock:
            now=time.time();live={job['id']:self.progress(job,now) for _,job in self.every() if job['state'] in ACTIVE}
            out={'revision':self.revision,'live':live,'now':now}
            if known==str(self.revision):return out
            out.update(folder=str(self.app.EXPORTS),damaged=self.damaged,limits={'worker':1,'waiting':MAX_WAITING},
                       batches=[{**{k:b.get(k) for k in ('id','name','origin','created','rerunOf')},'jobs':[self.public(j) for j in b['jobs']]}
                                for b in sorted(self.batches.values(),key=lambda b:-b['created'])])
            return out


def register(registry):
    queue=Queue(registry.app)

    def body(request,limit=16*1024):return request.json(limit)

    def plan(request):
        _,rows=queue.ready().plan(body(request,REQUEST));return {'jobs':rows}

    def log(request):
        with queue.ready().lock:_,job=queue.find(request.tail)
        path=queue.folder/'logs'/(job['id']+'.txt')
        if not path.is_file():raise ValueError('아직 기록된 로그가 없어요.')
        request.file(Path(f"cut-studio-export-log-{job['id'][:8]}.txt"),download=True,body=path.read_bytes())

    def file(request):
        with queue.ready().lock:
            _,job=queue.find(request.tail)
            if job['state']!='complete':raise ValueError('아직 완료되지 않은 작업이에요.')
            path=queue.result_path(job['output'])
        request.file(path,download=request.arg('download')=='1')

    def reveal(request):
        value=body(request)
        if set(value)!={'id'}:raise ValueError(BAD)
        with queue.ready().lock:path=queue.result_path(queue.find(value['id'])[1].get('output') or {'filename':'','size':-1})
        if sys.platform!='darwin':raise ValueError('Finder에서 보기는 macOS에서만 쓸 수 있어요.')
        subprocess.run(['/usr/bin/open','-R',str(path)],timeout=10,check=False,stdin=subprocess.DEVNULL)
        return {'ok':True}

    def verify(request):
        value=body(request)
        if set(value)!={'id'}:raise ValueError(BAD)
        return queue.ready().verify(value['id'])

    def command(action):
        def handle(request):return {'count':action(body(request)),**queue.view()}
        return handle

    registry.get('render-queue',lambda request:queue.ready().view(request.arg('known')))
    registry.get('render-queue/log/*',log)
    registry.get('render-queue/file/*',file)
    registry.post('render-queue/plan',plan)
    registry.post('render-queue/add',lambda request:(202,{'batch':queue.ready().add(body(request,REQUEST))['id'],**queue.view()}))
    registry.post('render-queue/rerun',lambda request:(202,{'batch':queue.ready().rerun(body(request))['id'],**queue.view()}))
    registry.post('render-queue/cancel',command(lambda value:queue.ready().cancel(value)))
    registry.post('render-queue/retry',command(lambda value:queue.ready().retry(value)))
    registry.post('render-queue/remove',command(lambda value:queue.ready().remove(value)))
    registry.post('render-queue/verify',verify)
    registry.post('render-queue/reveal',reveal)
    registry.on_render(admitted=queue.admitted,encoded=queue.encoded)
    return queue
