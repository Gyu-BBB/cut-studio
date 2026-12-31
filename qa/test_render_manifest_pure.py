"""Pure checks of the durable render queue: names, conflicts, manifests, restart and retry."""
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import render_manifest as r


def app(root):
    exports=root/'exports';exports.mkdir()
    def write(path,value):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
    return SimpleNamespace(DATA=root,EXPORTS=exports,MEDIA=root/'media',APP_VERSION='test',LOCK=threading.Lock(),TASKS={},write_json=write,
                           cancel_render=lambda value:None)


def job_row(name='결과.mp4',**extra):
    return {'settings':{'exportFormat':'mp4'},'range':None,'frames':30,'name':name,**extra}


class Names(unittest.TestCase):
    def test_safe_name(self):
        self.assertEqual(r.safe_name('../비밀/파일:1','.mp4'),'_비밀_파일_1.mp4')
        self.assertEqual(r.safe_name('영상.mp4','.mp4'),'영상.mp4')
        self.assertEqual(r.safe_name('a\n b\u202e','.wav'),'a b.wav')
        self.assertLessEqual(len(r.safe_name('가'*300,'.mov').encode()),190)
        for bad in ('','...','   ',None,5):
            with self.assertRaises(ValueError):r.safe_name(bad,'.mp4')
        for text in ('../비밀/파일:1','영상.mp4','x'*400):
            once=r.safe_name(text,'.mp4');self.assertEqual(r.safe_name(once,'.mp4'),once)

    def test_numbered(self):
        self.assertEqual(r.numbered('a.b.mp4',1),'a.b.mp4');self.assertEqual(r.numbered('a.b.mp4',3),'a.b (3).mp4')

    def test_place_never_overwrites(self):
        with tempfile.TemporaryDirectory() as folder:
            folder=Path(folder);(folder/'결과.mp4').write_bytes(b'old')
            for wanted in ('결과 (2).mp4','결과 (3).mp4'):
                source=folder/'work';source.write_bytes(b'new')
                self.assertEqual(r.place(source,folder,'결과.mp4').name,wanted);self.assertFalse(source.exists())
            self.assertEqual((folder/'결과.mp4').read_bytes(),b'old')
            source.write_bytes(b'mine');r.place(source,folder,'결과.mp4',replace=True)
            self.assertEqual((folder/'결과.mp4').read_bytes(),b'mine')


class Values(unittest.TestCase):
    def test_range_and_settings(self):
        area={'startFrame':10,'endFrame':40,'label':'가'}
        self.assertEqual(r.read_range(area,40),area);self.assertIsNone(r.read_range(None,40))
        for bad in ({**area,'endFrame':41},{**area,'startFrame':40},{**area,'startFrame':1.0},{**area,'startFrame':True},{'startFrame':1,'endFrame':2}):
            with self.assertRaises(ValueError):r.read_range(bad,40)
        self.assertEqual(r.read_settings({'exportFormat':'mp4','outputFps':None}),{'exportFormat':'mp4'})
        for bad in ({'exportFormat':'hdr10SourceCopy'},{'exportFormat':'mp4','path':'/x'},{'exportFormat':'wavPcm24','measureProgramLoudness':True},[]):
            with self.assertRaises(ValueError):r.read_settings(bad)

    def test_estimate(self):
        self.assertEqual(r.estimate(0,0,5,5),(None,'none'))
        left,trust=r.estimate(50,100,110,110);self.assertAlmostEqual(left,10);self.assertEqual(trust,'high')
        self.assertAlmostEqual(r.estimate(50,100,110,114)[0],6)
        self.assertEqual(r.estimate(5,100,110,110)[1],'low');self.assertEqual(r.estimate(20,100,110,110)[1],'medium')

    def test_failure_codes(self):
        for text,code in (('av_interleaved_write_frame(): No space left on device','disk'),('내보내기 전에 누락 글꼴을 선택해 교체하세요.','font'),
                          ('Unknown encoder libx','encoder'),('FFmpeg 내보내기 실패: x','engine'),('?','other')):
            self.assertEqual(r.failure_code(text),code)

    def test_redact(self):
        text=r.redact('open /Users/kim/app/data/media/a.mp4 in /Users/kim',[('/Users/kim','~'),('/Users/kim/app/data/media','<media>')])
        self.assertEqual(text,'open <media>/a.mp4 in ~')


class Durable(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.app=app(Path(self.temp.name));self.queue=r.Queue(self.app).ready();self.queue.start=lambda:None

    def tearDown(self):self.temp.cleanup()

    def batch(self,*rows,state='queued',conflict='rename'):
        snapshot=self.queue.keep_snapshot({'id':'p1','clips':[]});id_=r.uuid.uuid4().hex
        about={'id':'p1','name':'프로젝트','fps':30,'width':1280,'height':720,'revision':3,'unsaved':False}
        jobs=[{**self.queue.entry(r.uuid.uuid4().hex,snapshot,about,{},row,conflict),'state':state} for row in rows]
        value={'version':1,'id':id_,'name':'묶음','origin':'queue','created':1.0,'request':None,'jobs':jobs}
        self.queue.batches[id_]=value;self.queue.save(value);return value

    def finish(self,job,name,data=b'result'):
        (self.app.EXPORTS/name).write_bytes(data)
        job.update(state='complete',output={'filename':name,'size':len(data),'sha256':r.hashlib.sha256(data).hexdigest(),'probe':{},'problems':[]})

    def test_restart_marks_unfinished_jobs(self):
        value=self.batch(job_row(),job_row('b.mp4'),job_row('c.mp4'));value['jobs'][0]['state']='rendering';self.finish(value['jobs'][2],'c.mp4');self.queue.save(value)
        (self.queue.folder/('0'*32+'.json')).write_text('{broken',encoding='utf-8')
        again=r.Queue(self.app).ready();jobs=again.batches[value['id']]['jobs']
        self.assertEqual([j['state'] for j in jobs],['interrupted','interrupted','complete']);self.assertEqual(again.damaged,1)
        self.assertEqual([j['id'] for j in jobs],[j['id'] for j in value['jobs']])
        third=r.Queue(self.app).ready();self.assertEqual(third.batches[value['id']]['jobs'][0]['state'],'interrupted')

    def test_retry_only_failed(self):
        value=self.batch(job_row(),job_row('b.mp4'),job_row('c.mp4'));a,b,c=value['jobs']
        self.finish(a,'결과.mp4');b.update(state='failed',error={'code':'engine','message':'x'});c['state']='cancelled'
        self.assertEqual(self.queue.retry({'batch':value['id']}),1)
        self.assertEqual([j['state'] for j in value['jobs']],['complete','queued','cancelled']);self.assertIsNone(b['error'])
        self.assertEqual(self.queue.retry({'ids':[c['id']]}),1)
        with self.assertRaises(ValueError):self.queue.retry({'ids':[a['id']]})

    def test_rerun_uses_the_same_snapshot_once(self):
        value=self.batch(job_row(),job_row('b.mp4'));request={'batch':value['id'],'requestId':'a'*32}
        for job in value['jobs']:job['state']='complete'
        copy=self.queue.rerun(request);self.assertIs(self.queue.rerun(request),copy)
        self.assertEqual([j['snapshot'] for j in copy['jobs']],[j['snapshot'] for j in value['jobs']])
        self.assertFalse({j['id'] for j in copy['jobs']}&{j['id'] for j in value['jobs']})
        order=[j['seq'] for j in value['jobs']+copy['jobs']];self.assertEqual(order,sorted(set(order)))

    def test_cancel_one_leaves_the_others(self):
        value=self.batch(job_row(),job_row('b.mp4'),job_row('c.mp4'))
        self.queue.cancel({'ids':[value['jobs'][1]['id']]});self.assertEqual([j['state'] for j in value['jobs']],['queued','cancelled','queued'])

    def test_remove_keeps_the_export(self):
        value=self.batch(job_row(),job_row('b.mp4'));done,other=value['jobs'];self.finish(done,'결과.mp4')
        self.assertEqual(self.queue.remove({'batch':value['id']}),1);self.assertTrue((self.app.EXPORTS/'결과.mp4').is_file())
        self.assertTrue((self.queue.folder/'snapshots'/(other['snapshot']+'.json')).is_file())
        other['state']='cancelled';self.queue.remove({'ids':[other['id']]})
        self.assertFalse(list((self.queue.folder/'snapshots').iterdir()));self.assertNotIn(value['id'],self.queue.batches)

    def test_owner_and_result_checks(self):
        value=self.batch(job_row());job=value['jobs'][0];self.finish(job,'결과.mp4')
        self.assertIs(self.queue.owner('결과.mp4'),job);self.assertEqual(self.queue.verify(job['id']),{'ok':True})
        (self.app.EXPORTS/'결과.mp4').write_bytes(b'RESULT')
        self.assertIsNone(self.queue.owner('결과.mp4'));self.assertEqual(self.queue.verify(job['id']),{'ok':False})
        (self.app.EXPORTS/'결과.mp4').write_bytes(b'longer than before')
        with self.assertRaises(ValueError):self.queue.result_path(job['output'])
        self.assertIsNone(self.queue.owner('모르는 파일.mp4'))

    def test_changed_snapshot_is_refused(self):
        value=self.batch(job_row());job=value['jobs'][0];path=self.queue.folder/'snapshots'/(job['snapshot']+'.json')
        self.assertEqual(self.queue.snapshot(job)['id'],'p1');path.write_text('{"id":"p2"}',encoding='utf-8')
        with self.assertRaises(r.Issue) as caught:self.queue.snapshot(job)
        self.assertEqual(caught.exception.code,'snapshot')

    def test_failure_does_not_stop_the_queue(self):
        value=self.batch(job_row(),job_row('b.mp4'))
        def run(batch,job):
            if job is value['jobs'][0]:raise ValueError('FFmpeg 내보내기 실패: '+str(self.app.EXPORTS))
            self.finish(job,'b.mp4');return 'complete'
        for _ in value['jobs']:self.queue.guard(*self.queue.take()[0],run)
        first,second=value['jobs'];self.assertEqual((first['state'],second['state']),('failed','complete'))
        self.assertEqual(first['error'],{'code':'engine','message':'FFmpeg 내보내기 실패: <exports>'})
        self.assertEqual(self.queue.take(),(None,False));self.assertTrue(first['log'])

    def test_progress_only_moves_forward(self):
        value=self.batch(job_row());_,job=self.queue.take()[0];seen=[]
        for percent in (0,10,5,40,39,97):
            self.queue.stage(job,'render',percent);seen.append(self.queue.live[job['id']]['percent'])
        self.assertEqual(seen,[0,10,10,40,40,97])


if __name__=='__main__':
    result=unittest.main(exit=False,verbosity=0).result
    if result.wasSuccessful():print('PASS render manifest: names, conflicts, restart, retry, rerun, cancel and removal')
    sys.exit(not result.wasSuccessful())
