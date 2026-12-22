"""SDR code-value curves and bounded split-tone wheels for the RGB renderer."""
TYPE='rgbCurves'
CURVES=('curveRed','curveGreen','curveBlue')
WHEELS=(('shadowX','shadowY'),('midX','midY'),('lightX','lightY'))
PARAMS={**{k:(5,95,50) for k in CURVES},**{k:(-50,50,0) for pair in WHEELS for k in pair}}
INTERCHANGE='RGB 곡선과 색상 휠은 교환 형식으로 보존할 수 없어요. 합성 출력 형식을 사용하세요.'
SIZE=33
LUMA=(.2126,.7152,.0722)


def active(effect):
    return (effect.get('type')==TYPE and effect.get('enabled') is not False and
            any(effect.get(k,p[2])!=p[2] for k,p in PARAMS.items()))


def transform(effect,rgb):
    values=[effect.get(k,50)/100 for k in CURVES]
    curved=[2*m*v if v<=.5 else m+2*(1-m)*(v-.5) for m,v in zip(values,rgb)]
    luma=sum(c*l for c,l in zip(rgb,LUMA))
    x=y=0
    for center,(a,b) in zip((.16,.5,.84),WHEELS):
        t=max(0,min(1,1-abs(luma-center)/.16))
        w=t*t*(3-2*t)
        x+=effect.get(a,0)*w/100
        y+=effect.get(b,0)*w/100
    delta=(x+.5*y,-.7*y,-x+.5*y)
    neutral=sum(d*l for d,l in zip(delta,LUMA))
    return tuple(max(0,min(1,c+.24*(d-neutral))) for c,d in zip(curved,delta))


def get_cube(effect,temp,cache):
    key=tuple(effect.get(k,p[2]) for k,p in PARAMS.items())
    if key not in cache:
        if len(cache)>=64:
            raise ValueError('RGB 곡선 설정 조합이 너무 많아요. 여러 클립에 같은 설정을 쓰거나 나눠 내보내세요.')
        path=temp/f'rgb-curves-{len(cache)}.cube'
        levels=[i/(SIZE-1) for i in range(SIZE)]
        with path.open('x',encoding='ascii') as out:
            out.write(f'LUT_3D_SIZE {SIZE}\n')
            for b in levels:
                for g in levels:
                    out.writelines(f'{r2:.7f} {g2:.7f} {b2:.7f}\n' for r2,g2,b2 in
                                   (transform(effect,(r,g,b)) for r in levels))
        cache[key]=path
    return cache[key]
