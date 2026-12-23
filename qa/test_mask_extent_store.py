"""Protected extent workbench persistence tests, no render worker required."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import mask_extent_store as store

A='a'*32
K=[{'t':0,'x':.5,'y':.5,'width':.4,'height':.4},{'t':3,'x':.5,'y':.5,'width':.6,'height':.6}]
META={'id':A,'filename':A+'.png','type':'image','width':32,'height':32,'duration':4,'hasAudio':False}
BODY=b'ordinary synthetic test bytes; no image decode'

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.data=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.media=self.data/store.SOURCE_ROOT;self.media.mkdir(mode=0o700)
        self.ordinary=self.data/'media';self.ordinary.mkdir(mode=0o700)
        self.projects=self.data/'projects';self.projects.mkdir(mode=0o700)
        self.meta=self.media/(A+'.json');self.meta.write_text(json.dumps(META));self.meta.chmod(0o600)
        self.source=self.media/(A+'.png');self.source.write_bytes(BODY);self.source.chmod(0o600)
    def inspect(self):
        return store.inspect_source(self.data,{'assetId':A,'approve':True})
    def new(self):
        source=self.inspect()
        return store.new_project(self.data,{'assetId':A,'sourceToken':source['sourceToken'],'sourceInFrame':0,
               'durationFrames':4,'shape':'rectangle','keys':K,'approve':True})
    def save(self,p,shape='ellipse'):
        return store.save_project(self.data,{'projectId':p['id'],'expectedRevision':p['revision'],
               'shape':shape,'keys':K,'approve':True})
    def test_protected_append_only_revision_and_stale_rejection(self):
        self.assertEqual(store.list_projects(self.data),[])
        p=self.new();self.assertEqual(p['revision'],1)
        original=self.data/store.ROOT/(p['id']+'.1.json');before=original.read_bytes()
        self.assertEqual(store.open_project(self.data,p['id']),p)
        revised=self.save(p);self.assertEqual(revised['revision'],2)
        self.assertEqual(revised['document']['shape'],'ellipse')
        self.assertEqual(store.list_projects(self.data),[revised])
        self.assertEqual(original.read_bytes(),before)
        self.assertEqual(list(self.projects.iterdir()),[])
        with self.assertRaisesRegex(ValueError,'REVISION_CHANGED'):self.save(p)
        self.assertEqual(self.source.read_bytes(),BODY)
    def test_approval_digest_and_proxy_rejection(self):
        source=self.inspect()
        req={'assetId':A,'sourceToken':source['sourceToken'],'sourceInFrame':0,'durationFrames':4,'shape':'rectangle','keys':K,'approve':True}
        self.source.write_bytes(BODY+b'changed')
        with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):store.new_project(self.data,req)
        self.source.write_bytes(BODY)
        p=self.new()
        self.meta.write_text(json.dumps(META|{'name':'changed'}))
        with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):self.save(p)
        self.meta.write_text(json.dumps(META))
        proxy=self.media/(A+'.proxy.mp4');proxy.write_bytes(b'proxy')
        with self.assertRaisesRegex(ValueError,'PROXY_REFUSED'):self.inspect()
    def test_links_scope_and_strict_shapes(self):
        for req in ({'assetId':A,'approve':False},{'assetId':A,'approve':True,'path':'/arbitrary'},
                    {'assetId':'../bad','approve':True}):
            with self.assertRaises(ValueError):store.inspect_source(self.data,req)
        self.source.unlink();elsewhere=self.data/'private.dat';elsewhere.write_bytes(BODY)
        self.source.symlink_to(elsewhere)
        with self.assertRaises(OSError):self.inspect()
        self.source.unlink();self.source.write_bytes(BODY);self.source.chmod(0o600)
        protected=self.data/store.ROOT;protected.symlink_to(self.projects,target_is_directory=True)
        with self.assertRaises(OSError):self.new()
        self.assertEqual(list(self.projects.iterdir()),[])
    def test_ordinary_registered_media_never_reused(self):
        meta=self.ordinary/(A+'.json');meta.write_bytes(self.meta.read_bytes())
        source=self.ordinary/(A+'.png');source.write_bytes(BODY)
        self.meta.unlink();self.source.unlink()
        with self.assertRaises(OSError):self.inspect()
        self.assertEqual(source.read_bytes(),BODY)
    def test_registration_isolated_new_source(self):
        fake=types.SimpleNamespace(inspect_source=lambda *a,**kw:{k:v for k,v in META.items() if k not in ('id','filename')})
        with patch.dict(sys.modules,{'mask_extent_render':fake}):
            source=store.register_source(self.data,BODY,'png','ffmpeg','ffprobe')
        self.assertNotEqual(source['assetId'],A)
        self.assertEqual(source,store.inspect_source(self.data,{'assetId':source['assetId'],'approve':True}))
        self.assertEqual(list(self.ordinary.iterdir()),[])
    def test_render_receipt_exact_revision_and_source_snapshot(self):
        p=self.new()
        req={'projectId':p['id'],'expectedRevision':p['revision'],'frame':2,'approve':True}
        png=b'\x89PNG\r\n\x1a\n'+b'fake renderer only'
        calls=[]
        def renderer(raw,asset,source,frame,**kwargs):
            calls.append((raw['id'],frame,source))
            self.assertNotEqual(source,self.source)
            self.assertEqual(source.read_bytes(),BODY)
            self.assertTrue(str(source).startswith(str(self.data)))
            return png
        fake=types.SimpleNamespace(render_frame=renderer,preview_frame=renderer)
        with patch.dict(sys.modules,{'mask_extent_render':fake}):
            self.assertEqual(store.render_frame(self.data,req,'ffmpeg','ffprobe'),png)
            self.assertEqual(store.render_frame(self.data,req,'ffmpeg','ffprobe',preview=True),png)
            self.assertTrue(all(not row[2].exists() for row in calls))
            self.save(p)
            with self.assertRaisesRegex(ValueError,'REVISION_CHANGED'):store.render_frame(self.data,req,'ffmpeg','ffprobe')
            self.assertEqual(len(calls),2)
    def test_sequence_rejects_stale_source_and_path_and_busy(self):
        from native_tone import encode
        import mask_extent_render as renderer
        raw=encode(32,32,None,b'\xff\x00\x00\xff'*(32*32))
        self.source.write_bytes(raw)
        p=self.new();req={'projectId':p['id'],'expectedRevision':1,'approve':True}
        for bad in (req|{'approve':False},req|{'path':'/arbitrary'},req|{'frame':0}):
            with self.assertRaises(ValueError):store.render_sequence(self.data,bad,'ffmpeg','ffprobe')
        with store.RENDER:
            with self.assertRaisesRegex(ValueError,'RENDER_BUSY'):store.render_sequence(self.data,req,'ffmpeg','ffprobe')
        real=renderer.render
        def changing(*args,**kwargs):
            result=real(*args,**kwargs)
            self.source.write_bytes(raw+b'changed')
            return result
        with patch.object(renderer,'render',changing):
            with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):store.render_sequence(self.data,req,'ffmpeg','ffprobe')
        self.source.write_bytes(raw)
        self.save(p)
        with self.assertRaisesRegex(ValueError,'REVISION_CHANGED'):store.render_sequence(self.data,req,'ffmpeg','ffprobe')
        self.assertFalse(list(self.data.glob('cut-mask-extent-*')))
        self.assertEqual(list(self.projects.iterdir()),[])
    def test_render_changed_inputs_before_return_refused(self):
        p=self.new()
        req={'projectId':p['id'],'expectedRevision':p['revision'],'frame':2,'approve':True}
        def renderer(*args,**kwargs):
            self.source.write_bytes(BODY+b'changed')
            return b'\x89PNG\r\n\x1a\n'
        with patch.dict(sys.modules,{'mask_extent_render':types.SimpleNamespace(render_frame=renderer)}):
            with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):store.render_frame(self.data,req,'ffmpeg','ffprobe')


class ProtectedHTTPTests(unittest.TestCase):
    def test_gate_and_exact_route_authority(self):
        import http.client,threading,os
        import server
        data=Path(self.enterContext(tempfile.TemporaryDirectory()))
        with server.LocalServer(('127.0.0.1',0),server.Handler) as local:
            thread=threading.Thread(target=local.serve_forever,daemon=True);thread.start()
            def request(method,route,body=None,headers=None):
                conn=http.client.HTTPConnection('127.0.0.1',local.server_port,timeout=5)
                try:
                    conn.request(method,route,body=body,headers=headers or {})
                    reply=conn.getresponse();return reply.status,json.loads(reply.read())
                finally:conn.close()
            try:
                with patch.object(server,'DATA',data),patch.dict(os.environ,{store.MODE:'0'}):
                    self.assertEqual(request('GET','/api/mask-extent-capability'),(200,{'enabled':False}))
                    self.assertEqual(request('GET','/api/mask-extent/projects')[0],404)
                    self.assertEqual(request('GET','/mask-extent-workbench.html')[0],404)
                    self.assertEqual(request('POST','/api/mask-extent/new','{}',{'X-Cut-Studio':'local'})[0],404)
                    self.assertEqual(request('POST','/api/mask-extent/export-sequence','{}',{'X-Cut-Studio':'local'})[0],404)
                with patch.object(server,'DATA',data),patch.dict(os.environ,{store.MODE:'1'}):
                    self.assertEqual(request('GET','/api/mask-extent-capability'),(200,{'enabled':True}))
                    self.assertEqual(request('GET','/api/mask-extent/projects'),(200,{'projects':[]}))
                    self.assertEqual(request('GET','/api/mask-extent/projects',headers={'Host':'not-local.invalid'})[0],403)
                    self.assertEqual(request('POST','/api/mask-extent/source','{}')[0],403)
                    self.assertEqual(request('POST','/api/mask-extent/source','{}',{'X-Cut-Studio':'local','Origin':'https://not-local.invalid'})[0],403)
                    self.assertEqual(request('POST','/api/mask-extent/register-source',b'x',{'X-Cut-Studio':'local','X-Mask-Extent-Type':'png'})[0],400)
                    self.assertEqual(request('POST','/api/mask-extent/register-source',b'x',{'X-Cut-Studio':'local','X-Mask-Extent-Approve':'1','X-Mask-Extent-Type':'zip'})[0],400)
                    self.assertEqual(request('POST','/api/mask-extent/render','{"approve":false}',{'X-Cut-Studio':'local'})[0],400)
                    self.assertEqual(request('POST','/api/mask-extent/export-sequence','{"approve":false}',{'X-Cut-Studio':'local'})[0],400)
                    self.assertEqual(request('POST','/api/mask-extent/export-sequence','{}')[0],403)
                    self.assertEqual(request('POST','/api/mask-extent/new','{"approve":true,"approve":false}',{'X-Cut-Studio':'local'})[0],400)
                    self.assertEqual(list(data.iterdir()),[])
            finally:local.shutdown();thread.join(5)

if __name__=='__main__':unittest.main()
