"""Pure profile/guard proof; no executable invocation."""
import copy
import unittest
from unittest.mock import patch
from pathlib import Path
import chunk_export_workbench_4k as core
import chunk_export_resource_guard as guard


class Guard(unittest.TestCase):
    def sample(self):
        return dict(outsideCPU=100,freePercent=70,rssMiB=1000,stageBytes=16*1024**2,
            maxStageFileBytes=4*1024**2,diskGiB=4,outsideWorkers=False,childNice=15)

    def test_bounds_fail_closed(self):
        for start in (True,False):
            guard.enforce(self.sample(),start)
            for key,bad in (('outsideCPU',186 if start else 201),('freePercent',64 if start else 44),
                ('rssMiB',3073),('stageBytes',guard.MAX_STAGE_BYTES+1),
                ('maxStageFileBytes',guard.MAX_STAGE_FILE_BYTES+1),('diskGiB',1.99),('outsideWorkers',True)):
                with self.subTest(start=start,key=key):
                    with self.assertRaises(ValueError):guard.enforce(self.sample()|{key:bad},start)
                    missing=self.sample();missing.pop(key)
                    with self.assertRaises(ValueError):guard.enforce(missing,start)
        with self.assertRaises(ValueError):guard.enforce(self.sample()|{'childNice':11},False)

    def test_guard_denies_before_start(self):
        with patch.object(guard,'sample',return_value=self.sample()|{'outsideCPU':201}),patch.object(guard.subprocess,'Popen') as proc:
            with self.assertRaises(ValueError):guard.checked_run(['never'],Path('/never'),10,1024)
            proc.assert_not_called()

    def test_profile_isolation_and_reset(self):
        self.assertEqual(core.PROFILE_720.name,'experimental-chunked-hevc-v1')
        self.assertEqual(core.PROFILE_4K.name,'experimental-chunked-hevc-4k-v1')
        self.assertNotEqual(core.PROFILE_720.root,core.PROFILE_4K.root)
        self.assertFalse(core.PROFILE_720.guarded);self.assertTrue(core.PROFILE_4K.guarded)
        self.assertIn('scale=1280:720:',core.PROFILE_720.filter)
        self.assertIn('scale=3840:2160:',core.PROFILE_4K.filter)
        with patch.object(core,'preflight',side_effect=lambda *a:core.CURRENT.get().name):
            self.assertEqual(core.dispatch(None,None,None,'preflight',{},None,None,profile=core.PROFILE_4K),core.PROFILE_4K.name)
        self.assertEqual(core.CURRENT.get(),core.PROFILE_720)


if __name__=='__main__':unittest.main()
