"""Owned synthetic PNGs and independent raw PSD comparison for Chrome QA."""
from pathlib import Path
import sys
import json

from native_tone import encode
from test_mcp_hidden_layer_psd import independent, W, H


def create(directory):
    for i,rgb in enumerate((b'\xff\0\0',b'\0\xff\0',b'\0\0\xff')):
        (directory/f'fixture-{i}.png').write_bytes(encode(160,90,None,(rgb+b'\xff')*(160*90)))


def check(visible_path,hidden_path):
    ordinary,ordinary_composite=independent(visible_path.read_bytes())
    preserved,hidden_composite=independent(hidden_path.read_bytes())
    assert [(r['bounds'],r['flag'],r['opacity']) for r in preserved]==[
        ((680,315,160,90),2,191),((640,315,160,90),0,255),((600,315,160,90),0,255)]
    n=160*90
    for row,colors in zip(preserved,((0,0,255),(0,255,0),(255,0,0))):
        assert row['planes']=={**{i:bytes((v,))*n for i,v in enumerate(colors)},-1:b'\xff'*n}
    assert len(ordinary)==2 and all(not r['flag'] for r in ordinary)
    assert [r['bounds'] for r in ordinary]==[(640,315,160,90),(600,315,160,90)]
    # Ordinary placed PNG layers bake their opacity into alpha, while the
    # explicit hidden-preserving route keeps the opacity byte separately.
    assert ordinary[0]['opacity']==255 and ordinary[0]['planes'][-1]==b'\xff'*n
    assert ordinary[1]['opacity']==255 and ordinary[1]['planes'][-1]==b'\xff'*n
    assert ordinary[0]['planes']==preserved[1]['planes'] and ordinary[1]['planes']==preserved[2]['planes']
    # The independently derived RGB composite excludes the hidden blue layer
    # completely; the entire ordinary and explicit outputs must agree.
    expected=[bytearray(W*H) for _ in range(3)]
    for y in range(315,405):
        off=y*W
        expected[0][off+600:off+640]=b'\xff'*40
        expected[1][off+640:off+800]=b'\xff'*160
    expected=b''.join(expected)
    assert hidden_composite==expected
    if ordinary_composite!=hidden_composite:
        from collections import Counter
        area=W*H
        delta=Counter()
        examples=[]
        for i,(actual,want) in enumerate(zip(ordinary_composite,hidden_composite)):
            if actual!=want:
                channel=i//area
                y,x=divmod(i%area,W)
                delta[(channel,actual,want)]+=1
                if len(examples)<8:examples.append((x,y,channel,actual,want))
        raise AssertionError(f'Native default/hidden exact composite mismatch: differing codes={sum(delta.values())}, '
                             f'channel/actual/expected counts={sorted(delta.items())}, examples={examples}')
    print(json.dumps({'visibleRecords':2,'hiddenPreservedRecords':3,'hiddenFlag':2,'hiddenOpacity':191,
                      'hiddenPixels':n,'compositePixelsExact':W*H,'blueExcluded':True}))


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--create':
        create(Path(sys.argv[2]))
    elif len(sys.argv)==4 and sys.argv[1]=='--compare':
        check(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        sys.exit('Expected synthetic fixture folder or two PSD result paths.')
