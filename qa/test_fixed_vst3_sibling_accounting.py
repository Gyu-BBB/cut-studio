import dataclasses
import unittest
from qa import fixed_vst3_sibling_accounting as a

ROOT=a.Identity(42,501,100)
SERVER=a.Identity(43,501,101)
WORKER=a.Identity(44,501,102)
MEDIA=a.Identity(45,501,103)
OTHER=a.Identity(46,501,104)
OUT=a.Identity(10,501,10)
INIT=a.Identity(1,0,1)
KERNEL=a.Identity(0,0,0)


def row(pin,parent,*,group=42,session=42,rss=1024,cpu=5,nice=15,comm='test',live=True):
    return a.Row(pin,parent,group,session,rss,cpu,nice,comm,live)


BASE=(
 row(ROOT,10,rss=10*1024),
 row(SERVER,42,rss=12*1024),
 row(MEDIA,43,rss=15*1024,comm='ffmpeg'),
 row(WORKER,42,rss=20*1024),
 row(OUT,1,group=10,session=10,cpu=30,nice=0),
 row(INIT,0,group=1,session=1,cpu=1,nice=0),
 row(KERNEL,0,group=0,session=0,cpu=0,nice=0),
)
METRICS={'free_percent':80,'disk_gib':10,'stage_bytes':10,'max_file_bytes':10}


def ledger():
    s=a.Session(ROOT,10,10)
    s.bind_server(SERVER)
    s.bind_worker(WORKER)
    return s


class AccountingTests(unittest.TestCase):
    def test_aggregate_includes_supervisor_and_both_siblings(self):
        sample=ledger().measure(BASE,**METRICS)
        self.assertEqual(sample, {'outsideCPU':31,'freePercent':80,'rssMiB':57,
            'outsideWorkers':False,'childNice':15,'diskGiB':10,'stageBytes':10,'maxStageFileBytes':10})

    def test_memory_cap_applies_to_sum_not_each_root(self):
        rows=tuple(dataclasses.replace(r,rss_kib=2*1024*1024) if r.identity in (SERVER,WORKER) else r for r in BASE)
        with self.assertRaisesRegex(ValueError,'CHUNK_4K_RESOURCE_UNAVAILABLE'):
            ledger().measure(rows,**METRICS)

    def test_outside_cpu_worker_and_minimum_nice_unchanged(self):
        for patch in ({'cpu':250},{'comm':'ffmpeg'},{'comm':'ffprobe'}):
            rows=tuple(dataclasses.replace(r,**patch) if r.identity==OUT else r for r in BASE)
            with self.subTest(patch=patch),self.assertRaisesRegex(ValueError,'CHUNK_4K_RESOURCE_UNAVAILABLE'):
                ledger().measure(rows,**METRICS)
        rows=tuple(dataclasses.replace(r,nice=11) if r.identity==WORKER else r for r in BASE)
        with self.assertRaisesRegex(ValueError,'CHUNK_4K_RESOURCE_UNAVAILABLE'):
            ledger().measure(rows,**METRICS)

    def test_exact_guard_metrics_not_relaxed(self):
        for k,v in [('free_percent',44),('disk_gib',1),('stage_bytes',96*1024**2+1),('max_file_bytes',16*1024**2+1)]:
            with self.subTest(k=k),self.assertRaisesRegex(ValueError,'CHUNK_4K_RESOURCE_UNAVAILABLE'):
                ledger().measure(BASE,**{**METRICS,k:v})

    def test_unknown_direct_root_and_worker_child_refused(self):
        for extra in (row(OTHER,42),row(OTHER,44),row(OTHER,44,group=46,session=46)):
            with self.subTest(extra=extra),self.assertRaisesRegex(ValueError,'SIBLING_OWNERSHIP_UNVERIFIED'):
                ledger().measure(BASE+(extra,),**METRICS)

    def test_known_identity_generation_uid_or_session_drift_refused(self):
        for patch in ({'identity':a.Identity(44,501,999)},{'identity':a.Identity(44,502,102)},
                      {'group':44},{'session':44},{'parent':43}):
            rows=tuple(dataclasses.replace(r,**patch) if r.identity==WORKER else r for r in BASE)
            with self.subTest(patch=patch),self.assertRaisesRegex(ValueError,'SIBLING_OWNERSHIP_UNVERIFIED'):
                ledger().measure(rows,**METRICS)

    def test_escaped_server_descendant_is_not_outside(self):
        s=ledger();s.measure(BASE,**METRICS)
        for patch in ({'group':45,'session':45},{'parent':10},{'identity':a.Identity(45,501,999)}):
            rows=tuple(dataclasses.replace(r,**patch) if r.identity==MEDIA else r for r in BASE)
            with self.subTest(patch=patch),self.assertRaisesRegex(ValueError,'SIBLING_OWNERSHIP_UNVERIFIED'):
                s.measure(rows,**METRICS)

    def test_unknown_descendant_already_detached_refused(self):
        rows=BASE+(row(OTHER,43,group=46,session=46),)
        with self.assertRaisesRegex(ValueError,'SIBLING_OWNERSHIP_UNVERIFIED'):
            ledger().measure(rows,**METRICS)

    def test_duplicate_missing_or_wrong_supervisor_refused(self):
        for rows in (BASE+(BASE[0],),tuple(r for r in BASE if r.identity==ROOT),
                     tuple(dataclasses.replace(r,parent=1) if r.identity==ROOT else r for r in BASE),
                     tuple(dataclasses.replace(r,live=False) if r.identity==ROOT else r for r in BASE),
                     tuple(dataclasses.replace(r,live=False) if r.identity==SERVER else r for r in BASE)):
            with self.subTest(rows=rows),self.assertRaisesRegex(ValueError,'SIBLING_OWNERSHIP_UNVERIFIED'):
                ledger().measure(rows,**METRICS)

    def test_pinned_root_retirement_and_next_sibling(self):
        s=ledger();s.measure(BASE,**METRICS)
        with self.assertRaises(ValueError):s.retire_worker(BASE)
        without_worker=tuple(r for r in BASE if r.identity!=WORKER)
        s.retire_worker(without_worker)
        with self.assertRaises(ValueError):s.bind_worker(WORKER)
        s.bind_worker(OTHER)
        s.measure(without_worker+(row(OTHER,42),),**METRICS)
        s.retire_worker(without_worker)
        with self.assertRaises(ValueError):s.retire_server(without_worker)
        only_supervisor=tuple(r for r in without_worker if r.identity not in (SERVER,MEDIA))
        s.retire_server(only_supervisor)
        self.assertTrue(s.drained_except_supervisor(only_supervisor))
        # A same numeric PID replaced by another generation is not trusted.
        with self.assertRaises(ValueError):
            s.drained_except_supervisor(only_supervisor+(row(a.Identity(44,501,999),10,group=10,session=10),))


if __name__=='__main__':
    unittest.main()
