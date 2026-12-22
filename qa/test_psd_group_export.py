import io
import unittest

from psd_group_export import cut, plan, write
from psd_group_import import read
from psd_icc import srgb


@unittest.skipUnless(srgb(),'local sRGB')
class GroupedExport(unittest.TestCase):
    def test_native_markers_bounds_and_channel_values(self):
        folder={'id':'known','name':'새 폴더','closed':True}
        base=bytes((255,0,0,255))*16
        top=bytes((0,255,255,0))*4
        out=io.BytesIO()
        write(out,4,4,[('Bottom',base,255,(0,0,4,4),None),('Transparent cyan',top,128,(1,1,2,2),folder)],srgb())
        data=out.getvalue();self.assertIn(b'8BIMlsct'+bytes.fromhex('0000000c000000023842494d70617373'),data)
        w,h,profile,r=read(data,2,('4','4'))
        self.assertEqual((w,h,profile),(4,4,srgb()))
        self.assertEqual((r[1]['folder']['name'],r[1]['folder']['closed']),('새 폴더',True))
        self.assertEqual((r[1]['bounds'],r[1]['opacity']),( (1,1,2,2),128))
        self.assertEqual(bytes(r[1]['channels'][2]),bytes((255,))*4)
        self.assertEqual(bytes(r[1]['channels'][-1]),bytes(4))

    def test_geometry_and_noncontiguous_folder_reject(self):
        with self.assertRaises(ValueError):
            cut(bytes((0,0,255,0))*16,4,4,(1,1,2,2))
        t=[dict(id=k,name=k,muted=False,type='visual',psdRaster={'bounds':[0,0,4,4],'folder':None}) for k in 'abcd']
        group={'name':'Folder','id':'same','closed':False}
        t[1]['psdRaster']['folder']=t[3]['psdRaster']['folder']=group
        clips=[dict(trackId=k,assetId=k,start=0,duration=1,kind='image',x=.5,y=.5,opacity=1) for k in 'abcd']
        with self.assertRaises(ValueError):
            plan(dict(width=4,height=4,fps=24,tracks=t,clips=clips),0)
