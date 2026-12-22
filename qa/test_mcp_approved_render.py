"""Private generated fixture only: official SDK to the same renderer as the app."""
import asyncio
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from test_mcp_readonly import ClientSession, MCPError, StdioServerParameters, stdio_client, ROOT
from mcp_approved_render import ApprovedRangeRenderStore
from mcp_read_store import ReadFault, snapshot_revision

FFMPEG='/opt/homebrew/bin/ffmpeg'
FFPROBE='/opt/homebrew/bin/ffprobe'
ACTION='render_approved_range'
STATUS='get_approved_range_render_status'
SECRET='PRIVATE_SYNTHETIC_TEST_NAME'


def fixture(base):
    for sub in ('projects','media','mcp-render-output'):
        (base/sub).mkdir(mode=0o700)
    source=base/'media'/'native-test.mp4'
    subprocess.run([FFMPEG,'-v','error','-nostdin',
        '-f','lavfi','-i','color=red:s=640x360:r=30:d=1',
        '-f','lavfi','-i','color=cyan:s=640x360:r=30:d=1',
        '-f','lavfi','-i','sine=frequency=660:sample_rate=48000:duration=2',
        '-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]','-map','2:a',
        '-threads','2','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',str(source)],
        capture_output=True,check=True,timeout=10)
    asset={'id':'native-test','type':'video','duration':2,'width':640,'height':360,'hasAudio':True,'name':SECRET}
    (base/'media'/'native-test.json').write_text(json.dumps(asset|{'filename':'native-test.mp4'}))
    project={'id':'fixture','version':1,'name':SECRET,'width':1280,'height':720,'fps':30,
             'tracks':[{'id':'v1','type':'visual','muted':False}],
             'clips':[{'id':'c1','trackId':'v1','kind':'video','assetId':'native-test','start':0,'duration':2,'sourceIn':0}],
             'assets':[asset]}
    saved=base/'projects'/'fixture.cutstudio.json'
    saved.write_text(json.dumps(project))
    args=dict(project_id='fixture',start_frame=30,end_frame_exclusive=45,preset='mp4',
              expected_revision=snapshot_revision(project))
    return source,saved,project,args


def cli(base,args=None):
    flags=[] if args is None else ['--approve-range-render',args['project_id'],str(args['start_frame']),
        str(args['end_frame_exclusive']),args['preset'],args['expected_revision']]
    return StdioServerParameters(command=sys.executable,
        args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(base),*flags],
        env={'PYTHONDONTWRITEBYTECODE':'1'})


class RenderTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.source,self.saved,self.project,self.args=fixture(self.root)
        self.dest=self.root/'mcp-render-output'

    def store(self):
        store=ApprovedRangeRenderStore(self.root,tuple(self.args.values()))
        self.addCleanup(store.close)
        return store

    def test_official_sdk_and_real_output(self):
        files=(self.saved,self.source,self.root/'media'/'native-test.json')
        old={f:f.read_bytes() for f in files}

        async def run():
            async with stdio_client(cli(self.root)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    self.assertEqual({t.name for t in (await c.list_tools()).tools},
                                     {'list_projects','get_timeline','get_timeline_guides','get_track_states','get_track_gaps','get_caption_export_diagnostics','get_clip_details','preview_split','preview_split_batch','preview_trim','preview_trim_batch','preview_reduce_edit_batch','preview_delete_clip','preview_move_clip','preview_duplicate_clip','preview_duplicate_clip_batch'})
                    try:self.assertTrue((await c.call_tool(ACTION,self.args)).is_error)
                    except MCPError:pass
            async with stdio_client(cli(self.root,self.args)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=25) as c:
                    await c.initialize()
                    listed={t.name:t for t in (await c.list_tools()).tools}
                    self.assertEqual(set(listed),{'list_projects','get_timeline','get_timeline_guides','get_track_states','get_track_gaps','get_caption_export_diagnostics','get_clip_details','preview_split','preview_split_batch','preview_trim','preview_trim_batch','preview_reduce_edit_batch','preview_delete_clip','preview_move_clip','preview_duplicate_clip','preview_duplicate_clip_batch',ACTION,STATUS})
                    self.assertFalse(listed[ACTION].annotations.read_only_hint)
                    self.assertFalse(listed[ACTION].annotations.open_world_hint)
                    async def invoke(args,code=None):
                        out=await c.call_tool(ACTION,args)
                        msg=out.model_dump_json()
                        for word in (SECRET,str(self.root),'native-test','/private/example'):
                            self.assertNotIn(word,msg)
                        if code:
                            self.assertTrue(out.is_error,out);self.assertIn(code,msg)
                        else:
                            self.assertFalse(out.is_error,out)
                        return out.structured_content
                    await invoke(self.args | {'filename':'/private/example'},'INVALID_RENDER_ARGUMENTS')
                    await invoke(self.args | {'project_id':'/private/example'},'INVALID_RENDER_ARGUMENTS')
                    await invoke(self.args | {'start_frame':29},'RENDER_NOT_APPROVED')
                    await invoke(self.args | {'expected_revision':'sha256:'+'0'*64},'RENDER_NOT_APPROVED')
                    self.saved.write_text(json.dumps(self.project|{'name':'Changed'}))
                    await invoke(self.args,'REVISION_MISMATCH')
                    self.saved.write_bytes(old[self.saved])
                    self.source.unlink()
                    await invoke(self.args,'MISSING_SOURCE')
                    self.source.write_bytes(old[self.source])
                    self.assertEqual(list(self.dest.iterdir()),[])
                    result=await invoke(self.args)
                    await invoke(self.args,'APPROVAL_ALREADY_USED')
                    return result
        result=asyncio.run(run())
        self.assertEqual(result['range']['frameCount'],15)
        out=self.dest/(result['outputId']+'.mp4')
        self.assertEqual(list(self.dest.iterdir()),[out])
        self.assertEqual(stat.S_IMODE(out.stat().st_mode),0o600)
        self.assertEqual(result['sizeBytes'],out.stat().st_size)
        self.assertEqual(old,{f:f.read_bytes() for f in files})
        obj=json.loads(subprocess.run([FFPROBE,'-v','error','-show_streams','-of','json',str(out)],
                                      capture_output=True,check=True,timeout=10).stdout)
        video=next(s for s in obj['streams'] if s['codec_type']=='video')
        audio=next(s for s in obj['streams'] if s['codec_type']=='audio')
        self.assertEqual((video['width'],video['height'],video['codec_name'],video['nb_frames']), (1280,720,'h264','15'))
        self.assertEqual(audio['codec_name'],'aac')
        self.assertEqual(float(video['duration']),.5)
        pixel=subprocess.run([FFMPEG,'-v','error','-i',str(out),'-frames:v','1','-vf','scale=1:1',
            '-pix_fmt','rgb24','-f','rawvideo','pipe:1'],capture_output=True,check=True,timeout=10).stdout
        self.assertLess(pixel[0],10)
        self.assertGreater(min(pixel[1:]),240)
        pcm=subprocess.run([FFMPEG,'-v','error','-i',str(out),'-map','0:a:0','-f','s16le','pipe:1'],
                           capture_output=True,check=True,timeout=10).stdout
        self.assertTrue(any(pcm))

    def test_link_and_scope_rejection_without_launch(self):
        store=self.store()
        moved=self.root/'unselected.mp4'
        os.replace(self.source,moved)
        for link in (lambda: self.source.symlink_to(moved), lambda: os.link(moved,self.source)):
            link()
            with patch('subprocess.Popen',side_effect=AssertionError('unexpected process')):
                with self.assertRaisesRegex(ReadFault,'^MISSING_SOURCE$'):
                    store.render_approved_range(**self.args)
            self.source.unlink()
        os.replace(moved,self.source)
        self.project['clips'][0]['lutId']='not-local'
        self.saved.write_text(json.dumps(self.project))
        self.args['expected_revision']=snapshot_revision(self.project)
        with self.assertRaisesRegex(ReadFault,'^RENDER_PROTOTYPE_SCOPE$'):
            self.store().render_approved_range(**self.args)
        self.assertEqual(list(self.dest.iterdir()),[])

    def test_actual_stage_probe_rejects_false_sidecar(self):
        row_path=self.root/'media'/'native-test.json'
        row=json.loads(row_path.read_bytes())
        row['width']=self.project['assets'][0]['width']=320
        row_path.write_text(json.dumps(row))
        self.saved.write_text(json.dumps(self.project))
        self.args['expected_revision']=snapshot_revision(self.project)
        with self.assertRaisesRegex(ReadFault,'^RENDER_SOURCE_UNSUPPORTED$'):
            self.store().render_approved_range(**self.args)
        self.assertEqual(list(self.dest.iterdir()),[])

    def test_silent_encoder_process_is_killed_without_progress(self):
        import server
        popen=subprocess.Popen
        observed=[]
        def start(cmd,*a,**kw):
            if cmd[0]==FFMPEG:
                child=popen([sys.executable,'-B','-c','import time; time.sleep(10)'],*a,**kw)
                observed.append(child)
                return child
            return popen(cmd,*a,**kw)
        started=time.monotonic()
        with patch.object(server,'ISOLATED_RENDER_WALL_SECONDS',.15),patch.object(server.subprocess,'Popen',side_effect=start):
            with self.assertRaisesRegex(ReadFault,'^LOCAL_RENDER_FAILED$'):
                self.store().render_approved_range(**self.args)
        self.assertLess(time.monotonic()-started,4)
        self.assertEqual(len(observed),1)
        self.assertEqual(observed[0].returncode,-9)
        self.assertEqual(list(self.dest.iterdir()),[])

    def test_output_directory_stays_pinned_after_name_replaced(self):
        store=self.store()
        pinned=self.root/'pinned-output'
        os.replace(self.dest,pinned)
        self.dest.mkdir(mode=0o700)
        result=store.render_approved_range(**self.args)
        self.assertEqual(list(self.dest.iterdir()),[])
        self.assertEqual([p.name for p in pinned.iterdir()],[result['outputId']+'.mp4'])

    def test_private_output_pin_and_commit_revision(self):
        store=self.store()
        self.dest.chmod(0o755)
        with self.assertRaisesRegex(ReadFault,'^RENDER_ROOT_NOT_PRIVATE$'):
            store.render_approved_range(**self.args)
        self.dest.chmod(0o700)
        moved=self.root/'original-output'
        os.replace(self.dest,moved)
        self.dest.mkdir(mode=0o700)
        real=store._encode
        def changed_during_run(project,assets,region,output):
            real(project,assets,region,output)
            self.saved.write_text(json.dumps(self.project|{'name':'changed before publishing'}))
        with patch.object(store,'_encode',side_effect=changed_during_run):
            with self.assertRaisesRegex(ReadFault,'^REVISION_MISMATCH$'):
                store.render_approved_range(**self.args)
        self.assertEqual(list(self.dest.iterdir()),[])
        self.assertEqual(list(moved.iterdir()),[])


if __name__=='__main__':
    unittest.main()
