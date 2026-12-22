"""Static PNG track mattes. Coverage multiplies the target's existing alpha."""
ERROR='트랙 매트에는 대상 구간 전체를 덮는 PNG 한 장이 필요해요. 매트 트랙과 길이를 확인하세요.'
EXCHANGE='트랙 매트는 편집 교환 파일에 보존할 수 없어요. 합성으로 내보내세요.'
MAX_PIXELS=4_000_000


def source_tracks(project):
    return {c['trackMatte']['track'] for c in project['clips'] if c.get('trackMatte')}


def end_time(project):
    refs=source_tracks(project)
    return max((c['start']+c['duration'] for c in project['clips'] if c['trackId'] not in refs),default=0)


def sources(project):
    """Return track IDs consumed as mattes, plus target-ID -> original PNG asset ID."""
    refs=source_tracks(project)
    assets={a['id']:a for a in project['assets']}
    tracks={t['id']:t for t in project['tracks']}
    consumed={}
    for track in refs:
        cs=[c for c in project['clips'] if c['trackId']==track]
        if len(cs)!=1 or tracks.get(track,{}).get('type')!='visual':
            continue
        c=cs[0]; a=assets.get(c.get('assetId'),{})
        if c['kind']=='image' and not c.get('trackMatte') and a.get('name','').lower().endswith('.png') and a.get('width',0)*a.get('height',0)<=MAX_PIXELS:
            consumed[track]=c
    sources={}
    for c in project['clips']:
        if not c.get('trackMatte'):continue
        if tracks[c['trackId']]['muted']:continue
        source=consumed.get(c['trackMatte']['track'])
        if c['trackId'] in refs or not source or source['start']>c['start']+1e-5 or source['start']+source['duration']<c['start']+c['duration']-1e-5:
            raise ValueError(ERROR)
        sources[c['id']]=source['assetId']
    return refs,sources


def mask_filter(mode,w,h,begin):
    # Pure coverage uses the source plane: Alpha never examines the RGB payload.
    matte='format=rgba,'
    if mode=='luma':
        a='floor(alpha(X,Y)*(.2126*r(X,Y)+.7152*g(X,Y)+.0722*b(X,Y))/255+.5)'
        matte+=f"format=gbrap,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='{a}':interpolation=nearest,format=gbrap,"
    return matte+f'alphaextract,format=gray,scale={w}:{h}:flags=neighbor,setsar=1,setpts=PTS-STARTPTS+{begin:.6f}/TB'
