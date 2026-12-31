"""Waveform of every channel of a source file, for the timeline.

The levels are read at the sample rate of the source without resampling, so each value is the
lowest or highest sample of its block. The original file is only read.
"""
from __future__ import annotations
from collections import OrderedDict
import json
import math
import re
import subprocess
from threading import Lock

import audio_wave

BINS=320
MAX_CHANNELS=8
MAX_RANGE=1800
TIMEOUT=25
CACHE_SIZE=96
FULL=32768
NAMES={'mono':['M'],'stereo':['L','R'],'2.1':['L','R','LFE'],'3.0':['L','R','C'],'4.0':['L','R','C','Cs'],
       'quad':['L','R','Ls','Rs'],'5.0':['L','R','C','Ls','Rs'],'5.0(side)':['L','R','C','Ls','Rs'],
       '5.1':['L','R','C','LFE','Ls','Rs'],'5.1(side)':['L','R','C','LFE','Ls','Rs'],
       '7.1':['L','R','C','LFE','Lb','Rb','Ls','Rs']}
LEVEL=re.compile(r'lavfi\.astats\.(\d+)\.(Min|Max)_level=(\S+)\Z')
INVALID='파형 구간이 올바르지 않아요.'
UNREADABLE='파형을 읽지 못했어요.'


def channel_names(layout,count):
    names=NAMES.get(layout or {1:'mono',2:'stereo'}.get(count))
    return names if names and len(names)==count else [str(i+1) for i in range(count)]


def time_range(query,extent):
    values=[]
    for name,default in (('start',0),('duration',MAX_RANGE)):
        raw=query.get(name,[None])
        if len(raw)!=1 or raw[0] is not None and len(raw[0])>18:raise ValueError(INVALID)
        try:value=default if raw[0] is None else float(raw[0])
        except ValueError:raise ValueError(INVALID) from None
        if not math.isfinite(value):raise ValueError(INVALID)
        values.append(value)
    start,duration=values
    duration=min(duration,extent-start)
    if not 0<=start<extent or not 0<duration<=MAX_RANGE:raise ValueError(INVALID)
    return start,duration


def probe(ffprobe,demux,path):
    """Sample rate, channel count and channel names of the first audio stream."""
    run=subprocess.run([ffprobe,'-v','error',*demux,'-select_streams','a:0','-show_entries',
                        'stream=sample_rate,channels,channel_layout','-of','json',str(path)],
                       capture_output=True,timeout=TIMEOUT)
    try:
        stream=json.loads(run.stdout)['streams'][0]
        rate,count=int(stream['sample_rate']),int(stream['channels'])
    except (KeyError,IndexError,TypeError,ValueError):raise ValueError(UNREADABLE) from None
    if run.returncode or not 1<=rate<=768000 or not 1<=count<=64:raise ValueError(UNREADABLE)
    return rate,count,channel_names(stream.get('channel_layout'),count)


def command(ffmpeg,demux,path,start,duration,rate,shown):
    count=max(1,round(duration*rate));block=math.ceil(count/BINS)
    # `pan` keeps the first channels of a large recording, one by one and unmixed.
    chain=(f'aformat=sample_fmts=flt,atrim=end_sample={count},pan={shown}c|'+'|'.join(f'c{i}=c{i}' for i in range(shown))+
           f',asetnsamples=n={block}:p=0,astats=metadata=1:reset=1:measure_overall=none:measure_perchannel=Min_level+Max_level,'
           'ametadata=mode=print:file=-')
    return [ffmpeg,'-v','error','-nostdin','-threads','1','-filter_threads','1',*(['-ss',f'{start:.6f}'] if start else []),*demux,'-i',str(path),
            '-map','0:a:0','-vn','-sn','-dn','-af',chain,'-f','null','-'],count,block


def read_levels(output,shown):
    """One row of [lowest, highest] pairs for every block, as signed 16-bit numbers."""
    rows=[];row=None
    for line in output.splitlines():
        if line.startswith('frame:'):
            row=[[0,0] for _ in range(shown)];rows.append(row);continue
        found=LEVEL.match(line.strip())
        if found and row is not None and int(found[1])<=shown:
            value=float(found[3])
            if math.isfinite(value):row[int(found[1])-1][found[2]=='Max']=max(-FULL,min(FULL-1,round(value*FULL)))
    return rows[:BINS]


class Channels:
    def __init__(self,app):
        self.app=app;self.lock=Lock();self.cache=OrderedDict();self.formats=OrderedDict()

    def _remember(self,table,key,value,size):
        with self.lock:
            table[key]=value;table.move_to_end(key)
            while len(table)>size:table.popitem(last=False)
        return value

    def read(self,asset_id,query):
        asset,path=self.app.read_asset(asset_id)
        if not asset.get('hasAudio') or asset.get('type') not in ('video','audio'):return {'state':'none'}
        start,duration=time_range(query,float(asset['duration']))
        stat=path.stat();file=(str(path),stat.st_mtime_ns,stat.st_size);key=(*file,start,duration)
        with self.lock:
            if key in self.cache:self.cache.move_to_end(key);return self.cache[key]
        # The same two slots as the mixed waveform, so both views together stay light.
        if not audio_wave._SLOTS.acquire(blocking=False):return {'state':'busy'}
        try:
            demux=self.app.file_input(path.suffix.lower())
            with self.lock:form=self.formats.get(file)
            if form is None:form=self._remember(self.formats,file,probe(self.app.FFPROBE,demux,path),256)
            rate,count,names=form;shown=min(count,MAX_CHANNELS)
            args,samples,block=command(self.app.FFMPEG,demux,path,start,duration,rate,shown)
            run=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=TIMEOUT)
            if run.returncode:raise ValueError(UNREADABLE)
            peaks=read_levels(run.stdout.decode('ascii','replace'),shown)
        except subprocess.TimeoutExpired:raise ValueError(UNREADABLE) from None
        finally:audio_wave._SLOTS.release()
        return self._remember(self.cache,key,{'state':'complete','sampleRate':rate,'sampleCount':samples,'stepSamples':block,
            'channels':names[:shown],'channelCount':count,'peaks':peaks},CACHE_SIZE)


def register(registry):
    channels=Channels(registry.app)
    registry.get('waveform-channels/*',lambda request:channels.read(request.tail,request.query))
