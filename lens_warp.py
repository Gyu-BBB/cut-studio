"""Centered radial resampling in square-pixel SDR clip coordinates."""
TYPE="lensWarp"
PARAMS={"lensAmount":(-30,30,15)}
MAX_PIXELS=150_000_000
BUDGET="렌즈 효과 렌더링 한도를 넘었어요. 효과가 걸린 길이, 개수 또는 해상도를 줄이세요."
INTERCHANGE="렌즈 효과는 교환 형식으로 보존할 수 없어요. MP4 또는 다른 합성 출력 형식을 사용하세요."

def active(effect):
    return effect.get("type")==TYPE and effect.get("enabled") is not False and bool(effect.get("lensAmount",15))

def coordinates(effect):
    """FFmpeg expressions of the source column, the source row and the test for a point outside."""
    # Use pixel centers and corner-normalized radial distance. The allowed
    # negative coefficient keeps the radial mapping monotone (1+3*k >= .1).
    k=effect["lensAmount"]/100
    q="((pow(2*X+1-W,2)+pow(2*Y+1-H,2))/(W*W+H*H))"
    mult=f"(1+({k:.4f})*{q})"
    x=f"floor(W/2+(X+.5-W/2)*{mult})"
    y=f"floor(H/2+(Y+.5-H/2)*{mult})"
    return x,y,f"gt(max(abs(({x})+.5-W/2)*2/W,abs(({y})+.5-H/2)*2/H),1)"

def filter_chain(effect):
    x,y,outside=coordinates(effect)
    channels=":".join(f"{c}='if({outside},0,{fn}({x},{y}))'" for c,fn in [('r','r'),('g','g'),('b','b'),('a','alpha')])
    return ['format=gbrap',f'geq={channels}:interpolation=nearest','format=rgba']
