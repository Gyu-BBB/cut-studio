"""Strict native 30000/1001 DF hard-cut exchange for the opt-in workbench."""
import re

import edl
import fractional_project as frac
import fractional_audio

ERROR='실험 EDL은 최대 네 개의 원본, 연속 영상 하드 컷 1~4개와 29.97 DF만 지원해요.'
SOURCE='DF 타임코드 트랙이 있는 검증된 무음 29.97 MP4 원본을 연결하세요.'
ORIGIN='EDL의 소스 시작 타임코드가 선택한 원본과 다르거나 컷이 원본 범위를 벗어나요.'
MAX_BYTES=3000
TOKENS={'BL','BLACK'}
ALLOWED_NOTE='* NATIVE SILENT CUTS ONLY - NO MEDIA OR PATHS'
REEL_CLOCK=re.compile(r'\* CUT STUDIO REEL ([A-Z0-9_][A-Z0-9_.-]{0,7}) ORIGIN: ('+edl.DF_CODE+r')',re.ASCII)
MAPPING='각 릴에 서로 다른 등록 원본을 하나씩 연결하세요.'


def df_label(i):
    if type(i) is not int or not 0<=i<24*6*17982:raise ValueError(ERROR)
    block,within=divmod(i,17982)
    skipped=block*18+2*(max(0,within-2)//1798)
    label=edl.tc(i+skipped,30)
    return label[:8]+';'+label[9:]


def composition(text, *, multiple=False):
    if (type(text) is not str or len(text.encode('utf-8',errors='surrogatepass'))>MAX_BYTES
        or any(not 32<=ord(c)<=126 and c not in '\r\n\t\ufeff' for c in text)):
        raise ValueError(ERROR)
    clocks={}
    for raw in text.lstrip('\ufeff').splitlines():
        line=raw.strip()
        if not line or line.upper().startswith(('TITLE:','FCM:')):continue
        reel_clock=REEL_CLOCK.fullmatch(line)
        if reel_clock and multiple:
            reel,label=reel_clock.groups()
            if reel in clocks:raise ValueError(ORIGIN)
            clocks[reel]=label;continue
        if edl.METADATA.fullmatch(line) or line==ALLOWED_NOTE or edl.DF_EVENT.fullmatch(line):continue
        # No directives, relink labels, speed changes or silent dropping.
        raise ValueError(ERROR)
    _title,metadata,_events=edl._parse(text,drop_report=True)
    rows=edl.inspect_drop_frame({'edl':text})['rows']
    if not 1<=len(rows)<=4:raise ValueError(ERROR)
    reels=list(dict.fromkeys(row['reel'] for row in rows))
    if any(r in TOKENS for r in reels) or not multiple and len(reels)!=1:raise ValueError(ERROR)
    at=first=rows[0]['recordFrames'][0]
    if set(clocks)-set(reels) or clocks and set(clocks)!=set(reels) or clocks and len(reels)==1:raise ValueError(ORIGIN)
    if 'SOURCE ORIGIN' in metadata and (len(reels)!=1 or clocks):raise ValueError(ORIGIN)
    if 'SOURCE ORIGIN' in metadata:clocks[reels[0]]=metadata['SOURCE ORIGIN']
    if any(label[8]!=rows[0]['sourceLabels'][0][8] for label in clocks.values()):raise ValueError(ORIGIN)
    for label in clocks.values():edl.df_frame(label)
    if 'RECORD ORIGIN' in metadata and edl.df_frame(metadata['RECORD ORIGIN'])!=first:
        raise ValueError(ERROR)
    for row in rows:
        if row['recordFrames'][0]!=at:raise ValueError(ERROR)
        at=row['recordFrames'][1]
    if at-first>frac.MAX_FRAMES:raise ValueError(ERROR)
    return (reels,first,rows,clocks) if multiple else (reels[0],first,rows,clocks.get(reels[0]))


def verified_source(asset,dims,read_asset,ffprobe,file_input):
    if type(asset) is not str or not frac.ASSET.fullmatch(asset):raise ValueError(SOURCE)
    try:
        a,p=read_asset(asset)
        if a.get('type')!='video' or a.get('hasAudio'):raise ValueError(SOURCE)
        frames,audio,clock=frac.probe(p,ffprobe,file_input,dims,frac.PROFILE)
    except (FileNotFoundError,ValueError,OSError) as exc:
        raise ValueError(SOURCE) from exc
    if audio or clock is None:raise ValueError(SOURCE)
    return frames,clock


def scan(raw):
    if type(raw) is not dict or set(raw)!={'edl'}:raise ValueError(ERROR)
    reels,first,rows,clocks=composition(raw['edl'],multiple=True)
    return {'reels':reels,'startTimecode':df_label(first),'cuts':len(rows),'declaredClocks':clocks}


def scan_project(data,raw):
    if type(raw) is not dict or set(raw)!={'id','revision','edl'} or type(raw['revision']) is not int:
        raise ValueError(ERROR)
    p=frac.open_project(data,raw['id'])
    if p['revision']!=raw['revision']:raise ValueError(frac.STALE)
    if p['frameRate']!=frac.PROFILE or p['cuts']:raise ValueError(ERROR)
    return scan({'edl':raw['edl']})


def incoming(data,raw,read_asset,ffprobe,file_input):
    if type(raw) is not dict or type(raw.get('revision')) is not int:raise ValueError(ERROR)
    legacy=set(raw)=={'id','revision','assetId','edl'}
    if not legacy and set(raw)!={'id','revision','sources','edl'}:raise ValueError(ERROR)
    reels,first,rows,declared=composition(raw['edl'],multiple=not legacy)
    if legacy:
        reels=[reels];declared={reels[0]:declared} if declared is not None else {}
    sources={reels[0]:raw['assetId']} if legacy else raw['sources']
    if (type(sources) is not dict or set(sources)!=set(reels)
        or any(type(a) is not str or not frac.ASSET.fullmatch(a) for a in sources.values())
        or len(set(sources.values()))!=len(reels)):raise ValueError(MAPPING)
    if not frac.WORK.acquire(blocking=False):raise ValueError(frac.BUSY)
    try:
        p=frac.open_project(data,raw['id'])
        if p['revision']!=raw['revision']:raise ValueError(frac.STALE)
        if p['frameRate']!=frac.PROFILE or p['cuts']:raise ValueError(ERROR)
        proof={}
        for reel in reels:
            frames,clock=verified_source(sources[reel],(p['width'],p['height']),read_asset,ffprobe,file_input)
            base=edl.df_frame(clock)
            if reel in declared and edl.df_frame(declared[reel])!=base:raise ValueError(ORIGIN)
            proof[reel]=(frames,clock,base)
        cuts=[]
        for row in rows:
            reel=row['reel'];frames,_,base=proof[reel]
            at,end=(x-base for x in row['sourceFrames'])
            if not 0<=at<end<=frames:raise ValueError(ORIGIN)
            cuts.append({'assetId':sources[reel],'sourceInFrame':at,'lengthFrames':end-at})
        start=df_label(first)
        if legacy:
            frac.validate({**p,'cuts':cuts,'startTimecode':start})
            return {'reel':reels[0],'sourceStartTimecode':proof[reels[0]][1],'startTimecode':start,'cuts':cuts}
        mapping={aid:reel for reel,aid in sources.items()}
        frac.validate({**p,'cuts':cuts,'startTimecode':start,'edlReels':mapping})
        return {'edlReels':mapping,'sourceClocks':[{'reel':r,'clock':proof[r][1]} for r in reels],
                'startTimecode':start,'cuts':cuts}
    finally:frac.WORK.release()


def outgoing(data,raw,read_asset,ffprobe,file_input):
    if type(raw) is not dict or set(raw) not in ({'id','revision'},{'id','revision','reel'}) or type(raw['revision']) is not int:
        raise ValueError(ERROR)
    reel=raw.get('reel')
    if 'reel' in raw and (type(reel) is not str or not edl.REEL.fullmatch(reel) or reel in TOKENS):raise ValueError(ERROR)
    if not frac.WORK.acquire(blocking=False):raise ValueError(frac.BUSY)
    try:
        p=frac.open_project(data,raw['id'])
        if p['revision']!=raw['revision']:raise ValueError(frac.STALE)
        ids=list(dict.fromkeys(c['assetId'] for c in p['cuts']))
        if p.get('upperCuts'):raise ValueError('위 영상 트랙이 있는 시간축은 EDL로 내보내지 않아요.')
        if frac.has_gaps(p) or p.get('audioClips') or fractional_audio.has_mixer(p.get('audioMixer')):
            raise ValueError('빈 구간이나 오디오 편집이 있는 시간축은 EDL로 내보내지 않아요.')
        if p['frameRate']!=frac.PROFILE or not ids:raise ValueError(ERROR)
        if reel and len(ids)!=1:raise ValueError(ERROR)
        by_id=({ids[0]:reel} if reel else p.get('edlReels'))
        if by_id is None:raise ValueError(MAPPING)
        proof={}
        for aid in ids:
            frames,clock=verified_source(aid,(p['width'],p['height']),read_asset,ffprobe,file_input)
            proof[aid]=(frames,edl.df_frame(clock))
        record=edl.df_frame(p.get('startTimecode','00:00:00;00'))
        rows=['TITLE: Cut Studio 29.97 Native Cuts','FCM: DROP FRAME','','* CUT STUDIO FPS: 30000/1001',
              '* CUT STUDIO RECORD ORIGIN: '+df_label(record)]
        if len(ids)==1:rows.append('* CUT STUDIO SOURCE ORIGIN: '+df_label(proof[ids[0]][1]))
        else:
            for aid in ids:rows.append('* CUT STUDIO REEL '+by_id[aid]+' ORIGIN: '+df_label(proof[aid][1]))
        rows.extend([ALLOWED_NOTE,''])
        for i,c in enumerate(p['cuts'],1):
            aid=c['assetId'];at,n=c['sourceInFrame'],c['lengthFrames']
            frames,source=proof[aid]
            if at+n>frames:raise ValueError(ORIGIN)
            spans=map(df_label,(source+at,source+at+n,record,record+n))
            rows.append(f'{i:03}  {by_id[aid]} V     C        '+' '.join(spans))
            record+=n
        return {'edl':'\r\n'.join(rows)+'\r\n','cuts':len(p['cuts'])}
    finally:frac.WORK.release()
