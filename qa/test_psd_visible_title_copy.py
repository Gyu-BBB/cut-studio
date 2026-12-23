"""Independent authored three-glyph synthetic PSD; no Adobe host."""
import hashlib,os,struct,sys,unittest
from pathlib import Path
import psd_visible_title_copy as native
from psd_io import HEADER
W,H=1280,720
def sec(x):return struct.pack('>I',len(x))+x

def fixture(*,hidden=False,wrong_literal=False,extra=False):
    # Independently written glyph coordinates (rows, columns), raw planes.
    shapes=[[(0,1,2,3),(1,0,4),(2,0),(3,0),(4,0),(5,0,4),(6,1,2,3)],
            [(i,0,4) for i in range(6)]+[(6,1,2,3)],
            [(0,0,1,2,3,4)]+[(i,2) for i in range(1,7)]]
    bitmap=bytearray(W*H)
    for i,glyph in enumerate(shapes):
        for y,*columns in glyph:
            for x in columns:
                for yy in range(12):
                    for xx in range(12):
                        bitmap[(100+y*12+yy)*W+100+(i*6+x)*12+xx]=255
    title='CCT' if wrong_literal else 'CUT'
    tag=struct.pack('>H6dHI',1,1.,0.,0.,1.,0.,0.,50,16)
    tag+=bytes(8)+b'TxLr'+struct.pack('>I',2 if extra else 1)+bytes(4)+b'Txt TEXT'+struct.pack('>I',len(title))+title.encode('utf-16-be')
    tag+=struct.pack('>HI',1,16)+bytes(8)+b'warp'+bytes(4)+struct.pack('>4d',0.,0.,1280.,720.)
    planes=[bytearray(bitmap) for _ in range(4)]
    if hidden:planes[0][0]=1
    channels=list(zip((0,1,2,-1),planes))
    record=struct.pack('>iiiiH',0,0,H,W,4)+b''.join(struct.pack('>hI',k,len(p)+2) for k,p in channels)
    extra_data=bytes(8)+b'\x03CUT'+b'8BIMTySh'+sec(tag)+bytes(len(tag)%2)
    info=struct.pack('>h',1)+record+b'8BIMnorm\xff\0\0\0'+sec(extra_data)+b''.join(bytes(2)+p for _,p in channels)
    info+=bytes(len(info)%2)
    return HEADER.pack(b'8BPS',1,bytes(6),3,H,W,8,3)+bytes(8)+sec(sec(info)+bytes(4))+bytes(2)+b''.join(planes[:3])

class VisibleTitle(unittest.TestCase):
    def test_literal_visible_match(self):
        text,planes=native.read(fixture(),(W,H))
        self.assertEqual(text,'CUT')
        self.assertEqual(planes[-1][0],0)
        self.assertEqual(planes[-1][(100*W)+112],255)
    def test_hidden_mismatch_and_opaque_descriptor_refused(self):
        for kwargs in ({'hidden':True},{'wrong_literal':True},{'extra':True}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                native.read(fixture(**kwargs),(W,H))
    def test_actual_complex_refused(self):
        path=os.environ.get('CUT_STUDIO_PSD_TEXT_NEGATIVE')
        if not path:self.skipTest('Existing pinned rights-cleared complex fixture optional')
        raw=Path(path).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),'eb40ec54a5f270913463bcc847be65672ce6fff0d0d56288725f58e299e00f1c')
        with self.assertRaises(ValueError):native.read(raw,(W,H))

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--fixture':Path(sys.argv[2]).write_bytes(fixture())
    else:unittest.main()
