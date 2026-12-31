"""Deterministic, alpha-preserving spatial noise reduction and texture."""
TYPE="noiseGrain"
PARAMS={"noiseReduction":(0,100,75),"grainAmount":(0,100,0),"grainSeed":(0,255,23)}
MAX_PIXELS=75_000_000
BUDGET="노이즈·그레인 렌더 한도를 넘었어요. 효과가 걸린 길이, 개수 또는 해상도를 줄이세요."
ANIMATION_LIMIT="프레임마다 변하는 그레인은 시퀀스와 같은 정수 프레임률의 1× 영상에서만 지원해요. 배속·안정화·전환을 제거하거나 그레인을 고정하세요."
INTERCHANGE="노이즈·그레인은 교환 형식으로 보존할 수 없어요. 합성 출력 형식을 사용하세요."

def active(fx):
    return fx.get("type")==TYPE and fx.get("enabled") is not False and bool(fx.get("noiseReduction",75) or fx.get("grainAmount",0))

def animated(fx):
    return fx.get('type')==TYPE and fx.get('grainAnimate') is True


def can_animate(clip, asset, fps):
    return (clip.get('kind')=='video' and (asset or {}).get('reverseSource',{}).get('fps')==fps
            and clip.get('ratePercent',100)==100 and clip.get('freezeAt') is None
            and not any(clip.get(k) for k in ('speedCurve','frameInterpolation','reverseVideo','multicamGroup','stabilization','transition')))


def texture(effect, *, fps=0, start=0):
    """FFmpeg expression of the brightness offset of a pixel, or "0"."""
    amplitude=effect["grainAmount"]*24/100
    seed=effect["grainSeed"]
    # Products fit exact signed 32-bit integers for app dimensions; modulo
    # avoids platform-dependent sin()-based noise across WebGL and FFmpeg.
    phase=f"+307*max(0,floor((T-{start:.12f})*{fps}+0.5))" if fps and animated(effect) else ""
    t=f"mod(73*X+137*Y+93*{seed}{phase},4093)"
    return f"((mod(({t})*(({t})+17),4093)/4092*2-1)*{amplitude:.6f})" if amplitude else "0"


def filters(effect, *, fps=0, start=0):
    strength=effect["noiseReduction"]/100
    noise=texture(effect,fps=fps,start=start)
    positions=[("max(X-1,0)","Y"),("min(X+1,W-1)","Y"),("X","max(Y-1,0)"),("X","min(Y+1,H-1)")]
    delta=[]
    for x,y in positions:
        # Compare by largest RGB difference, not by just one channel. Ignore
        # transparent/fractionally transparent neighbours so edges cannot bleed.
        distance=f"max(abs(r({x},{y})-r(X,Y)),max(abs(g({x},{y})-g(X,Y)),abs(b({x},{y})-b(X,Y))))"
        delta.append((x,y,f"lte({distance},28)*gte(alpha({x},{y}),254)"))
    channels=[]
    for fn in "rgb":
        p=f"{fn}(X,Y)"
        change="+".join(f"({fn}({x},{y})-{p})*({gate})" for x,y,gate in delta)
        averaged=f"{p}+({change})*{strength/4:.6f}" if strength else p
        channels.append(f"{fn}='if(gt(alpha(X,Y),0),clip(floor({averaged}+{noise}+.5),0,255),0)'")
    return ["format=gbrap","geq="+":".join(channels)+":a='alpha(X,Y)':interpolation=nearest","format=rgba"]
