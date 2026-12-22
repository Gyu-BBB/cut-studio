"""Bounded native float WAV stems from the existing pre-master track mixer."""
from dataclasses import dataclass
import json
import re
import subprocess
import zipfile

PRESET='wavTrackStems'
RATE=48000
MAX_TRACKS=6
MAX_AUDIO_CLIPS=24
MAX_SECONDS=30
LIMIT='트랙 스템은 30초 이내 타임라인, 오디오가 있는 최대 6트랙·24클립을 지원해요.'
NO_TRACKS='스템으로 내보낼 오디오 포함 트랙이 없어요.'
REVERSE='역재생 오디오가 있는 프로젝트는 트랙 스템으로 내보낼 수 없어요.'
OUTPUT='스템의 PCM 길이 또는 형식을 검증하지 못했어요.'
LOUDNESS='트랙 스템은 마스터 리미터 및 별도 음량 정상화 없이 저장해요.'
SUFFIX=re.compile(r'.+ · audio-stems(?: · range)? · [0-9]{8}-[0-9]{6}-[a-f0-9]{32}\.zip\Z')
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

    @property
    def extent(self):return self.end_sample-self.start_sample

    @property
    def workspace_bytes(self):
        return len(self.stems)*(self.extent*8+262144)*2+4*1024*1024


def plan(project,region,end):
    fps=project['fps']
    if fps not in (24,25,30,50,60) or type(end) is not int or not 0<end<=MAX_SECONDS*fps:
        raise ValueError(LIMIT)
    inside=region or (0,end)
    if len(inside)!=2 or any(type(x) is not int for x in inside) or not 0<=inside[0]<inside[1]<=end:
        raise ValueError(LIMIT)
    audio_assets={a['id'] for a in project['assets'] if a['hasAudio']}
    clips=[c for c in project['clips'] if c['kind'] in ('video','audio') and c.get('assetId') in audio_assets]
    if len(clips)>MAX_AUDIO_CLIPS:raise ValueError(LIMIT)
    if any(c.get('reverseAudio') for c in clips):raise ValueError(REVERSE)
    ids={c['trackId'] for c in clips}
    solo=any(t.get('audioSolo') and not t.get('muted') for t in project['tracks'])
    rows=tuple(Stem(t['id'],i,t['name'],'muted' if t.get('muted') else
                    'excludedBySolo' if solo and not t.get('audioSolo') else 'preserved')
               for i,t in enumerate(project['tracks'],1) if t['id'] in ids)
    if not rows:raise ValueError(NO_TRACKS)
    if len(rows)>MAX_TRACKS:raise ValueError(LIMIT)
    return Plan(rows,inside[0]*(RATE//fps),inside[1]*(RATE//fps),fps)


def append_mix(graph,plan,clip_labels):
    """Exact per-track float outputs, no normalization or master limiter."""
    if len(plan.stems)>1:
        graph.append(f'[0:a]asplit={len(plan.stems)}'+''.join(f'[stemzero{i}]' for i in range(len(plan.stems))))
    for i,stem in enumerate(plan.stems):
        silent='0:a' if len(plan.stems)==1 else f'stemzero{i}'
        inputs=[silent,*clip_labels[stem.track_id]]
        chain=f'amix=inputs={len(inputs)}:duration=first:normalize=0,' if len(inputs)>1 else ''
        graph.append(''.join(f'[{x}]' for x in inputs)+chain+
                     f'atrim=start_sample={plan.start_sample}:end_sample={plan.end_sample},asetpts=PTS-STARTPTS[stemout{i}]')


def pack(ffprobe,temp,target,plan,progress):
    manifest={'schema':'cut-studio.audio-stems.v1','sampleRate':RATE,'channels':2,'sampleFormat':'float32le',
              'masterLimiterApplied':False,'timelineFps':plan.fps,'timelineStartSample':plan.start_sample,
              'timelineEndExclusiveSample':plan.end_sample,'samplesPerChannel':plan.extent,
              'tracks':[{'file':s.filename,'trackIndex':s.number,'name':s.name,'routing':s.routing} for s in plan.stems]}
    with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_STORED) as z:
        for i,stem in enumerate(plan.stems,1):
            if not progress(90+i):return False
            path=temp/stem.filename
            if (not path.is_file() or path.is_symlink() or
                    not plan.extent*8<=path.stat().st_size<=plan.extent*8+65536):
                raise ValueError(OUTPUT)
            result=subprocess.run([ffprobe,'-v','error','-protocol_whitelist','file','-f','wav',
                '-show_entries','stream=codec_type,codec_name,sample_rate,channels,time_base,duration_ts',
                '-of','json',str(path)],capture_output=True,timeout=4,stdin=subprocess.DEVNULL)
            try:
                streams=json.loads(result.stdout)['streams']
            except (KeyError,ValueError,TypeError) as error:raise ValueError(OUTPUT) from error
            if result.returncode or streams!=[{'codec_type':'audio','codec_name':'pcm_f32le','sample_rate':'48000',
                                               'channels':2,'time_base':'1/48000','duration_ts':plan.extent}]:
                raise ValueError(OUTPUT)
            z.write(path,arcname=stem.filename)
        z.writestr('manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    return True
