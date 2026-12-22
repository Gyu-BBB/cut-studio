import struct
import unittest

from psd_group_import import read
from psd_export_layers import label_bytes
from psd_io import HEADER,encode_rgb_psd


def section(data):
    return struct.pack('>I',len(data))+data


def fixture(w=1280,h=720,folder_opacity=255,folder_flags=24,blend=b'pass'):
    def row(name,geometry,color,opacity=255,tag=b'',flags=8):
        top,left,bottom,right=geometry
        a=(bottom-top)*(right-left)
        channels=[b'\0\0'+bytes((v,))*a for v in color]
        meta=bytes(8)+label_bytes(name)+tag
        record=struct.pack('>iiiiH',*geometry,4)+b''.join(
            struct.pack('>hI',i,len(c)) for i,c in zip((0,1,2,-1),channels))
        return record+b'8BIMnorm'+bytes((opacity,0,flags,0))+section(meta),b''.join(channels)

    def marker(kind,data=b''):
        return b'8BIMlsct'+section(struct.pack('>I',kind)+data)

    rows=[
      row('Boundary',(0,0,0,0),(0,0,0,0),tag=marker(3),flags=24),
      row('Child red',(0,0,h,w),(255,0,0,255)),
      row('Child green',(h//4,w//4,h*3//4,w*3//4),(0,255,0,128),opacity=191),
      row('Child blue',(h//3,w//3,h*2//3,w*2//3),(0,0,255,128)),
      row('Folder only',(0,0,0,0),(0,0,0,0),opacity=folder_opacity,tag=marker(1,b'8BIM'+blend),flags=folder_flags),
    ]
    data=struct.pack('>h',len(rows))+b''.join(a for a,_ in rows)+b''.join(b for _,b in rows)
    data+=bytes(len(data)%2)
    composite=encode_rgb_psd(w,h,bytes((255,255,255,255))*w*h)
    return composite[:HEADER.size+8]+section(section(data)+section(b''))+composite[HEADER.size+12:]


class PsdFolderTests(unittest.TestCase):
    def test_child_positions_and_opacity_preserved(self):
        w,h,p,layers=read(fixture(12,12),3,('12','12'))
        self.assertEqual((w,h,p),(12,12,None))
        self.assertEqual([x['name'] for x in layers],['Child red','Child green','Child blue'])
        self.assertEqual([x['opacity'] for x in layers],[255,191,255])
        self.assertEqual(layers[1]['bounds'],(3,3,6,6))
        self.assertEqual(layers[1]['channels'][-1],bytes([128])*36)

    def test_legit_unsupported_folders(self):
        for args in [{'folder_opacity':128},{'folder_flags':26},{'blend':b'norm'}]:
            with self.assertRaises(ValueError):
                read(fixture(12,12,**args),3,('12','12'))
        with self.assertRaises(ValueError):
            read(fixture(12,12),2,('12','12'))


if __name__=='__main__':
    unittest.main()
