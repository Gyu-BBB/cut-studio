"""Bounded, local ROI pixelation for image/video clips. Never removes a mask."""
TYPE = 'privacyMosaic'
PARAMS = {'mosaicSize': (3,50,15), 'mosaicLeft':(0,95,25), 'mosaicTop':(0,95,25),
          'mosaicWidth':(5,100,50), 'mosaicHeight':(5,100,50)}
BUDGET='모자이크 렌더링 한도를 넘었어요. 효과가 걸린 클립 길이, 개수 또는 해상도를 줄이세요.'
MAX_PIXELS=5_000_000_000

def active(effect):
    return effect.get('type')==TYPE and effect.get('enabled') is not False

def geometry(effect,w,h):
    def pct(x,n):
        return (int(x)*n+50)//100
    left=min(w-1,pct(effect['mosaicLeft'],w))
    top=min(h-1,pct(effect['mosaicTop'],h))
    right=min(w,max(left+1,pct(effect['mosaicLeft']+effect['mosaicWidth'],w)))
    bottom=min(h,max(top+1,pct(effect['mosaicTop']+effect['mosaicHeight'],h)))
    block=max(2,pct(effect['mosaicSize'],min(w,h)))
    return left,top,right,bottom,max(1,(right-left)//block),max(1,(bottom-top)//block)

def filters(source,prefix,effect,w,h):
    """Separate the ROI and untouched strips, sampling RGBA together.
    Unlike alpha overlay or maskedmerge, even a transparent ROI pixel replaces
    the original pixel, so no original RGB/alpha detail bleeds through.
    """
    x,y,right,bottom,cols,rows=geometry(effect,w,h)
    middle=bottom-y
    strips={
        'top':(w,y,0,0), 'left':(x,middle,0,y),
        'roi':(right-x,middle,x,y), 'right':(w-right,middle,right,y),
        'bottom':(w,h-bottom,0,bottom)
    }
    parts=[k for k,(ww,hh,*_) in strips.items() if ww and hh]
    graph=[f'[{source}]format=rgba[{prefix}_rgba]']
    source=f'{prefix}_rgba'
    def tag(key):return f'{prefix}_{key}'
    output=tag('out')
    if len(parts)>1:
        graph.append(f'[{source}]split={len(parts)}'+''.join(f'[{tag(k+"in")}]' for k in parts))
    band=[]
    for key in parts:
        ww,hh,left,top=strips[key]
        src=source if len(parts)==1 else tag(key+'in')
        dest=output if len(parts)==1 else tag(key)
        op=f'[{src}]crop={ww}:{hh}:{left}:{top}:exact=1'
        if key=='roi':
            # Scale separate grayscale planes. Packed RGB swscale can distort
            # center samples and alpha for odd/small grids (e.g. 3×2).
            graph.append(op+',extractplanes=r+g+b+a'+''.join(f'[{tag(k)}]' for k in 'rgba'))
            for k in 'rgba':
                graph.append(f'[{tag(k)}]scale={cols}:{rows}:flags=neighbor,scale={ww}:{hh}:flags=neighbor[{tag(k+"block")}]')
            graph.append(''.join(f'[{tag(k+"block")}]' for k in 'rgba')+
                         f'mergeplanes=0x10200030:gbrap,format=rgba[{dest}]')
        else:graph.append(f'{op}[{dest}]')
        if key in ('left','roi','right'):band.append(dest)
    if len(parts)==1:return graph,output
    middle=band[0]
    vertical=[tag('top')] if 'top' in parts else []
    if len(band)>1:
        middle=tag('middle') if 'top' in parts or 'bottom' in parts else output
        graph.append(''.join(f'[{p}]' for p in band)+f'hstack={len(band)}:shortest=1[{middle}]')
    vertical.append(middle)
    if 'bottom' in parts:vertical.append(tag('bottom'))
    if len(vertical)>1:
        graph.append(''.join(f'[{p}]' for p in vertical)+f'vstack={len(vertical)}:shortest=1[{output}]')
    return graph,output
