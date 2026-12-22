import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
import zlib

import nested_preview as preview


def _chunk(kind,data):
    return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))


def _png(animated=False):
    header=struct.pack('>IIBBBBB',1,1,8,6,0,0,0)
    animation=_chunk(b'acTL',struct.pack('>II',1,0)) if animated else b''
    return b'\x89PNG\r\n\x1a\n'+_chunk(b'IHDR',header)+animation+_chunk(b'IDAT',zlib.compress(b'\0\x11\x22\x33\xff'))+_chunk(b'IEND',b'')


class NestedPreviewTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.png=Path(temp.name)/'still.png';self.png.write_bytes(_png())
        self.apng=Path(temp.name)/'anim.png';self.apng.write_bytes(_png(True))
        self.read=lambda ident:(dict(type='image',hasAudio=False),self.png)
        child={'id':'child','durationFrames':3,'items':[{'id':'leaf','kind':'media','assetId':'a','startFrame':0,'sourceFrame':0,'lengthFrames':3}]}
        root={'id':'root','durationFrames':8,'items':[{'id':ident,'kind':'sequence','sequenceId':'child','startFrame':at,
                'sourceFrame':0,'lengthFrames':3} for ident,at in (('l',0),('r',5))]}
        self.request=dict(width=1280,height=720,assetIds=['a','b'],graph=dict(version=1,fps=30,rootId='root',nodes=[root,child]))

    def test_readonly_native_copy_link_and_revision(self):
        data=preview.read_request(json.dumps(self.request).encode())
        original=json.dumps(data)
        first,rev=preview.project(data,self.read)
        self.assertEqual(json.dumps(data),original)
        self.assertEqual(preview.project(data,self.read),(first,rev))
        self.assertEqual(first['assets'],[{'id':'a'}])
        self.assertTrue(first['tracks'][0]['locked'])
        self.assertEqual([(c['start'],c['duration']) for c in first['clips']],[(0,3/30),(5/30,3/30)])
        self.assertNotEqual(first['clips'][0]['id'],first['clips'][1]['id'])
        data['graph']['nodes'][1]['items'][0]['assetId']='b'
        edited,rev2=preview.project(data,self.read)
        self.assertNotEqual(edited['id'],first['id'])
        self.assertNotEqual(rev2,rev)
        self.assertEqual([c['id'] for c in edited['clips']],[c['id'] for c in first['clips']])
        self.assertEqual([c['assetId'] for c in edited['clips']],['b','b'])

    def test_no_silent_audio_or_motion_or_animation_or_lost_end(self):
        with self.assertRaisesRegex(ValueError,preview.MEDIA):
            preview.project(self.request,lambda ident:(dict(type='audio',hasAudio=True),self.png))
        with self.assertRaisesRegex(ValueError,preview.MEDIA):
            preview.project(self.request,lambda ident:(dict(type='video',hasAudio=False),self.png))
        with self.assertRaisesRegex(ValueError,preview.MEDIA):
            preview.project(self.request,lambda ident:(dict(type='image',hasAudio=False),self.apng))
        self.request['graph']['nodes'][0]['durationFrames']=9
        with self.assertRaisesRegex(ValueError,preview.END):
            preview.project(self.request,self.read)

    def test_only_explicit_local_asset_ids_and_unique_json_members(self):
        with self.assertRaises(ValueError):preview.read_request(b'{"assetIds":[],"assetIds":[]}')
        with self.assertRaises(ValueError):preview.read_request(b'{"width":NaN}')
        for handle in ('/tmp/owned.png','http://example.invalid/a.png','../other'):
            with self.subTest(handle=handle),self.assertRaises(ValueError):
                preview.project(dict(self.request,assetIds=[handle]),lambda _:self.fail('unvalidated lookup'))
