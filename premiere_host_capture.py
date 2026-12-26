"""Shared fixed synthetic Premiere picture-cut acceptance metadata oracle."""
from premiere_cut_import import EXCLUSIONS,SCHEMA,TICKS,parse

FPS=30
SIZE=(1280,720)
STEP=TICKS//FPS
SOURCES=('source-a.mp4','source-b.mp4')
INITIAL=(('source-a.mp4',3,13,4,14),('source-b.mp4',18,28,11,21),('source-a.mp4',31,37,21,27))
EDITED=(INITIAL[0],('source-b.mp4',18,25,11,18),INITIAL[2])


def expected(rows):
    return {'schema':SCHEMA,'ticksPerSecond':TICKS,'ticksPerFrame':STEP,'width':SIZE[0],'height':SIZE[1],
            'sources':[{'id':f'src{i+1}','name':name} for i,name in enumerate(SOURCES)],
            'cuts':[dict(zip(('sourceId','start','end','sourceIn','sourceOut'),
                            (f'src{SOURCES.index(name)+1}',*(v*STEP for v in frame))))
                    for name,*frame in rows],'exclusions':list(EXCLUSIONS)}


def strict_evidence(raw,rows):
    """Same fixed capture oracle, distinguishing malformed input from mismatch."""
    fps,w,h,sources,cuts=parse(raw)
    names={x['id']:x['name'] for x in sources}
    observed=tuple((names[id_],*frames) for id_,*frames in cuts)
    return ((fps,w,h)==(FPS,*SIZE) and set(names.values())==set(SOURCES) and observed==rows)


def evidence(raw,rows):
    """Compare actual Cut Studio interchange JSON; never interpret project file bytes."""
    try:return strict_evidence(raw,rows)
    except (ValueError,TypeError,KeyError):
        return False
