"""Bounded alpha-aware highlight glow on SDR RGB layers."""
TYPE='highlightGlow'
PARAMS={'glowThreshold':(0,100,65),'glowRadius':(1,24,8),'glowStrength':(0,200,70)}
MAX_PIXELS=1_200_000_000
BUDGET='글로우 렌더링 한도를 넘었어요. 효과가 걸린 클립 길이, 개수 또는 해상도를 줄이세요.'
INTERCHANGE='글로우는 교환 형식으로 보존할 수 없어요. MP4 또는 다른 합성 출력 형식을 사용하세요.'


def active(effect):
    return effect.get('type')==TYPE and effect.get('enabled') is not False and effect.get('glowStrength',70)>0 and effect.get('glowThreshold',65)<100


def filters(source,prefix,effect,w,h):
    """Blur only thresholded, alpha-weighted RGB; preserve the original alpha."""
    radius=min(effect['glowRadius'],w//2,h//2)
    threshold=effect['glowThreshold']*255/100
    strength=effect['glowStrength']/100
    peak='max(max(r(X,Y),g(X,Y)),b(X,Y))'
    gate=f'clip(({peak}-{threshold:.6f})/max(1,{255-threshold:.6f}),0,1)*alpha(X,Y)/255'
    extract=':'.join(f"{c}='{c}(X,Y)*{gate}'" for c in 'rgb')+":a='alpha(X,Y)'"
    combine=':'.join(f"c{i}_expr='clip(A+B*{strength:.4f},0,255)'" for i in range(3))+":c3_expr='A'"
    out=prefix+'_out'
    return [
        f'[{source}]format=gbrap,split=2[{prefix}_base][{prefix}_light]',
        f'[{prefix}_light]geq={extract},boxblur=lr={radius}:lp=2:cr={radius}:cp=2:ar=0:ap=0[{prefix}_blur]',
        f'[{prefix}_base][{prefix}_blur]blend={combine}[{out}]',
    ],out
