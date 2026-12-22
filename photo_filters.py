"""SDR luminance and alpha-aware emboss matching the browser filters."""
KINDS={'photoGray','photoEmboss'}
INTERCHANGE='사진 흑백·엠보스는 교환 형식으로 보존할 수 없어요. 합성 출력 형식을 사용하세요.'
BUDGET='사진 필터 렌더 한도를 넘었어요. 크기나 개수를 줄이세요.'
MAX_PIXELS=150_000_000

def active(fx):
    return fx.get('type') in KINDS and fx.get('enabled') is not False

def filters(kind):
    def luma(x,y):
        return f'(.2126*r({x},{y})+.7152*g({x},{y})+.0722*b({x},{y}))'
    center=luma('X','Y')
    def tap(x,y):
        return f'if(gt(alpha({x},{y}),0),{luma(x,y)},{center})'
    value=center if kind=='photoGray' else f'128+{tap("min(X+1,W-1)","min(Y+1,H-1)")}-{tap("max(X-1,0)","max(Y-1,0)")}'
    expr=":".join(f"{c}='clip(floor({value}+.5),0,255)'" for c in 'rgb')
    return ['format=gbrap',f"geq={expr}:a='alpha(X,Y)':interpolation=nearest",'format=rgba']
