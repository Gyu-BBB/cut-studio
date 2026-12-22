"""Bounded overrides for exact project-rate frames; independent of automatic tracking."""
MAX_FRAMES=32

def normalize_frames(raw,total):
    frames={}
    for item in (raw[:MAX_FRAMES] if isinstance(raw,list) else []):
        if not isinstance(item,dict):
            continue
        frame,x,y=(item.get(k) for k in ("frame","x","y"))
        if type(frame) is not int or not 0<=frame<total:
            continue
        if any(type(v) not in (int,float) or not 0<=v<=1 for v in (x,y)):
            continue
        frames[frame]={"frame":frame,"x":round(x,8),"y":round(y,8)}
    return [frames[f] for f in sorted(frames)]

def expressions(rows,start,fps,mx,my):
    if not rows:
        return mx,my
    # Coalesce equal adjacent corrections; short ranges use a single branch.
    ranges=[]
    for row in rows:
        f,x,y=(row[k] for k in ("frame","x","y"))
        if ranges and ranges[-1][1]+1==f and ranges[-1][2:]==[x,y]:
            ranges[-1][1]=f
        else:
            ranges.append([f,f,x,y])
    timing=f"floor((T-{start:.6f})*{fps}+0.0001)"
    for a,b,x,y in reversed(ranges):
        condition=f"between({timing},{a},{b})"
        mx=f"if({condition},{x:.8f},{mx})"
        my=f"if({condition},{y:.8f},{my})"
    return mx,my
