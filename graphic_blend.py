"""8-bit SDR blend functions with straight-alpha source-over composition."""
MODES = ('normal', 'multiply', 'screen', 'overlay')
UNSUPPORTED = '혼합 모드는 이미지 클립에서만 사용할 수 있어요.'
TRANSITION = '혼합 모드가 지정된 이미지와 전환을 함께 내보낼 수 없어요. 혼합을 보통으로 바꾸거나 전환을 제거하세요.'
BUDGET = '혼합 모드 렌더링 한도를 넘었어요. 프로젝트 크기나 전체 길이를 줄이세요.'
MAX_PIXELS = 240_000_000
MAX_OPAQUE_PIXELS = 8_000_000_000

def normalize(clip, kind):
    mode = clip.get('blendMode', 'normal')
    if mode not in MODES or mode != 'normal' and kind != 'image':
        raise ValueError(UNSUPPORTED)
    return mode

def render_filters(back, label, mode, start, duration, transparent=True):
    if not transparent:
        # The black program backdrop is opaque. Use optimized FFmpeg blend
        # and masked merge instead of solving straight alpha per pixel.
        return [
            f'[{back}]format=gbrp,split=2[gbbase{label}][gbraw{label}]',
            f'[gbfront{label}]format=gbrap,split=2[gbfg{label}][gbfgalpha{label}]',
            f'[gbfg{label}]format=gbrp[gbtop{label}]',
            f'[gbfgalpha{label}]alphaextract,format=gbrp[gbmask{label}]',
            f'[gbbase{label}][gbtop{label}]blend=all_mode={mode}:shortest=1[gbmixed{label}]',
            f'[gbraw{label}][gbmixed{label}][gbmask{label}]maskedmerge,format=rgba[v{label}]',
        ]
    # The two inputs are the current full-frame composite and a full-frame
    # straight-alpha arrangement of the new layer. Registers are private to
    # each expression/worker. Only the left half has to be calculated.
    def color(channel):
        expr={'multiply':'ld(2)*ld(3)/255','screen':'ld(2)+ld(3)-ld(2)*ld(3)/255',
              'overlay':'if(lt(ld(2),127.5),2*ld(2)*ld(3)/255,255-2*(255-ld(2))*(255-ld(3))/255)'}[mode]
        return (f"if(gte(X,W/2),0,st(0,alpha(X,Y)/255);st(1,alpha(X+W/2,Y)/255);"
                f"st(2,{channel}(X,Y));st(3,{channel}(X+W/2,Y));"
                f"if(lte(ld(1),0),ld(2),if(lte(ld(0),0),ld(3),"
                f"floor(.5+(ld(0)*(1-ld(1))*ld(2)+ld(1)*(1-ld(0))*ld(3)+ld(0)*ld(1)*({expr}))"
                "/(ld(1)+ld(0)*(1-ld(1)))))))")
    alpha="if(gte(X,W/2),0,floor(.5+alpha(X+W/2,Y)+alpha(X,Y)*(1-alpha(X+W/2,Y)/255)))"
    return [f'[{back}]format=gbrap[gbbase{label}]',
            f'[gbfront{label}]format=gbrap[gbtop{label}]',
            f'[gbbase{label}][gbtop{label}]hstack=inputs=2:shortest=1,'
            + 'geq=' + ':'.join(f"{ch}='{color(ch)}'" for ch in 'rgb')
            + f":a='{alpha}':interpolation=nearest:enable='gte(t,{start:.6f})*lt(t,{start+duration:.6f})',"
              f"crop=w=iw/2:h=ih:x=0:y=0,format=rgba[v{label}]"]
