"""Bounded native float WAV stems from the existing pre-master track mixer."""
from dataclasses import dataclass, replace
import json
import re
import zipfile

PRESET='wavTrackStems'
RATE=48000
MAX_TRACKS=6
MAX_AUDIO_CLIPS=24
MAX_SECONDS=30
ZIP_WRITE_CHUNK=256*1024
LIMIT='트랙 스템은 30초 이내 타임라인, 오디오가 있는 최대 6트랙·24클립을 지원해요.'
SELECT_TRACK='오디오가 있는 트랙을 선택하세요.'
TRACK_OPTION='트랙 음량 측정에는 트랙 하나만 선택할 수 있고 마스터 참조를 함께 내보낼 수 없어요.'
NO_TRACKS='스템으로 내보낼 오디오 포함 트랙이 없어요.'
OUTPUT='스템의 PCM 길이 또는 형식을 검증하지 못했어요.'
LOUDNESS='트랙 스템은 마스터 리미터 및 별도 음량 정상화 없이 저장해요.'
SUFFIX=re.compile(r'.+ · audio-stems(?: · range)? · [0-9]{8}-[0-9]{6}-[a-f0-9]{32}\.zip\Z')
MASTER_OPTION='최종 믹스 참조 옵션은 트랙 스템 ZIP에서만 사용할 수 있어요.'
MASTER_FILENAME='master-reference.wav'
MASTER_CODEC=('-vn','-map_metadata','-1','-map_chapters','-1','-c:a','pcm_s24le','-ar','48000','-ac','2','-f','wav')
CODEC=('-vn','-map_metadata','-1','-map_chapters','-1','-c:a','pcm_f32le','-ar','48000','-ac','2','-f','wav')


@dataclass(frozen=True)
class Stem:
    track_id: str
    number: int
    name: str
    routing: str

    @property
    def filename(self):
        return f'track-{self.number:02}.wav'


@dataclass(frozen=True)
class Plan:
    stems: tuple
    start_sample: int
    end_sample: int
    fps: int
    master_reference: bool = False

    @property
    def extent(self):return self.end_sample-self.start_sample

    @property
    def workspace_bytes(self):
        return (len(self.stems)+int(self.master_reference))*(self.extent*8+262144)*2+4*1024*1024


def plan(project,region,end,master_reference=False):
    fps=project['fps']
    if fps not in (24,25,30,50,60) or type(end) is not int or not 0<end<=MAX_SECONDS*fps:
        raise ValueError(LIMIT)
    inside=region or (0,end)
    if len(inside)!=2 or any(type(x) is not int for x in inside) or not 0<=inside[0]<inside[1]<=end:
        raise ValueError(LIMIT)
    audio_assets={a['id'] for a in project['assets'] if a['hasAudio']}
    clips=[c for c in project['clips'] if c['kind'] in ('video','audio') and c.get('assetId') in audio_assets]
    if len(clips)>MAX_AUDIO_CLIPS:raise ValueError(LIMIT)
    ids={c['trackId'] for c in clips}
    solo=any(t.get('audioSolo') and not t.get('muted') for t in project['tracks'])
    rows=tuple(Stem(t['id'],i,t['name'],'muted' if t.get('muted') else
                    'excludedBySolo' if solo and not t.get('audioSolo') else 'preserved')
               for i,t in enumerate(project['tracks'],1) if t['id'] in ids)
    if not rows:raise ValueError(NO_TRACKS)
    if len(rows)>MAX_TRACKS:raise ValueError(LIMIT)
    return Plan(rows,inside[0]*(RATE//fps),inside[1]*(RATE//fps),fps,master_reference)


def selected(plan,track_id):
    rows=tuple(x for x in plan.stems if x.track_id==track_id)
    if not rows:raise ValueError(SELECT_TRACK)
    if plan.master_reference:raise ValueError(TRACK_OPTION)
    return replace(plan,stems=rows)


def append_mix(graph,plan,clip_labels,master_labels=(),master_trim='',master_fx=''):
    """Exact per-track float outputs, no normalization or master limiter.

    ``master_fx`` holds the filters of the programme mix, each followed by a comma."""
    zeros=len(plan.stems)+int(plan.master_reference)
    if zeros>1:
        graph.append(f'[0:a]asplit={zeros}'+''.join(f'[stemzero{i}]' for i in range(len(plan.stems)))
                     +('[masterzero]' if plan.master_reference else ''))
    for i,stem in enumerate(plan.stems):
        silent='0:a' if zeros==1 else f'stemzero{i}'
        inputs=[silent,*clip_labels[stem.track_id]]
        chain=f'amix=inputs={len(inputs)}:duration=first:normalize=0,' if len(inputs)>1 else ''
        graph.append(''.join(f'[{x}]' for x in inputs)+chain+
                     f'atrim=start_sample={plan.start_sample}:end_sample={plan.end_sample},asetpts=PTS-STARTPTS[stemout{i}]')

    if plan.master_reference:
        inputs=['masterzero',*master_labels]
        graph.append(''.join(f'[{x}]' for x in inputs)+
                     f'amix=inputs={len(inputs)}:duration=first:normalize=0,{master_fx}alimiter=limit=.97:latency=1{master_trim}[masterout]')


def pack(ffprobe,temp,target,plan,progress,probe):
    manifest={'schema':'cut-studio.audio-stems.v1','sampleRate':RATE,'channels':2,'sampleFormat':'float32le',
              'masterLimiterApplied':False,'timelineFps':plan.fps,'timelineStartSample':plan.start_sample,
              'timelineEndExclusiveSample':plan.end_sample,'samplesPerChannel':plan.extent,
              'tracks':[{'file':s.filename,'trackIndex':s.number,'name':s.name,'routing':s.routing} for s in plan.stems]}
    entries=[(s.filename,'pcm_f32le',8) for s in plan.stems]
    if plan.master_reference:
        manifest['masterReference']={'file':MASTER_FILENAME,'sampleFormat':'pcm_s24le',
                                     'masterLimiterApplied':True,'purpose':'finalProgramMix'}
        entries.append((MASTER_FILENAME,'pcm_s24le',6))
    with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_STORED) as z:
        for i,(filename,codec,sample_bytes) in enumerate(entries,1):
            if not progress(90+i):return False
            path=temp/filename
            if (not path.is_file() or path.is_symlink() or
                    not plan.extent*sample_bytes<=path.stat().st_size<=plan.extent*sample_bytes+65536):
                raise ValueError(OUTPUT)
            result=probe([ffprobe,'-v','error','-protocol_whitelist','file','-f','wav',
                '-show_entries','stream=codec_type,codec_name,sample_rate,channels,time_base,duration_ts',
                '-of','json',str(path)])
            if result is None or not progress(90+i):return False
            try:
                streams=json.loads(result)['streams']
            except (KeyError,ValueError,TypeError) as error:raise ValueError(OUTPUT) from error
            if streams!=[{'codec_type':'audio','codec_name':codec,'sample_rate':'48000',
                                               'channels':2,'time_base':'1/48000','duration_ts':plan.extent}]:
                raise ValueError(OUTPUT)
            with path.open('rb') as source,z.open(filename,'w') as entry:
                while progress(90+i):
                    chunk=source.read(ZIP_WRITE_CHUNK)
                    if not chunk:break
                    entry.write(chunk)
                else:return False
        if not progress(98):return False
        z.writestr('manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    return True
