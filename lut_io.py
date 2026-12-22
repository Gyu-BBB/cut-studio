
"""Read conventional RGB .cube LUTs as bounded passive numeric data."""
import math

def parse_cube(text):
    size=0; rows=[]
    for line in text.splitlines():
        line=line.split('#',1)[0].split()
        if not line:continue
        key=line[0].upper()
        if key=='TITLE':continue
        if key=='LUT_3D_SIZE' and len(line)==2 and not size:
            size=int(line[1])
            if not 2<=size<=33:raise ValueError('2~33 크기의 3D LUT만 지원해요.')
            continue
        if key in ('DOMAIN_MIN','DOMAIN_MAX'):
            if len(line)==4 and list(map(float,line[1:]))==[0 if key=='DOMAIN_MIN' else 1]*3:continue
            raise ValueError('0~1 입력 범위의 LUT만 지원해요.')
        if len(line)!=3 or not size:raise ValueError('지원하지 않는 3D LUT 형식이에요.')
        values=list(map(float,line))
        if not all(math.isfinite(x) and 0<=x<=1 for x in values):
            raise ValueError('0~1 출력 범위의 LUT만 지원해요.')
        rows.append(values)
        if len(rows)>size**3:raise ValueError('LUT 행 수가 맞지 않아요.')
    if not size or len(rows)!=size**3:raise ValueError('LUT 행 수가 맞지 않아요.')
    return size,rows


def canonical_cube(size,rows):
    """Same passive ASCII table used for native catalog storage and export."""
    return ('LUT_3D_SIZE '+str(size)+'\n'+'\n'.join(' '.join(f'{v:.8f}' for v in row) for row in rows)+'\n').encode('ascii')
