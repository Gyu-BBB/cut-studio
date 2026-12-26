"""Pure independent synthetic declaration / native persistence validation; no I/O."""
import copy
import json
import unittest
from unittest.mock import patch

from mogrt_inspect import inspect
from qa.test_mogrt_inspect import container, samples


class MogrtNativeDraftData(unittest.TestCase):
    def test_independent_source_archive_and_native_json_roundtrip(self):
        import server
        fixture = samples()
        fixture['clientControls'].append({
            'type': 6, 'id': 'second',
            'uiName': {'strDB': [{'localeString': 'en_US', 'str': 'Second'}]},
            'value': {'strDB': [{'localeString': 'en_US', 'str': 'Source B'}]},
        })
        archive = container(fixture)
        pristine = bytes(archive)
        declarations = inspect(archive)
        self.assertEqual([c['value'] for c in declarations['controls'] if c['kind']=='text'],
                         ['Hello', 'Source B'])
        # Independently expected native draft fields (matching the JS planner
        # contract). These are user overrides, not declarations or AE fidelity.
        rows = [
            dict(text='한글\n편집', color='#ee6611', fontSize=16, start=2, duration=2),
            dict(text='B edited', color='#001122', fontSize=123, start=4, duration=5),
        ]
        track='1'*32
        raw=dict(version=1, id='2'*32, name='Draft', width=1280, height=720,
                 fps=30, tracks=[dict(id=track,type='visual',name='Titles')],
                 assets=[], clips=[dict(row,kind='text',trackId=track,id=str(i+3)*32,
                                  fontFamily='Apple SD Gothic Neo') for i,row in enumerate(rows)])
        before=copy.deepcopy(raw)
        with patch.object(server,'read_asset',side_effect=AssertionError('unexpected source read')):
            validated=server.validate(raw,isolated_assets={})
            reopened=server.validate(json.loads(json.dumps(validated,ensure_ascii=False)),isolated_assets={})
        for result in (validated,reopened):
            self.assertEqual([{k:c[k] for k in rows[0]} for c in result['clips']], rows)
            self.assertTrue(all(c['fontFamily']=='Apple SD Gothic Neo' for c in result['clips']))
            self.assertEqual(result['assets'],[])
        self.assertEqual(raw,before)
        self.assertEqual(archive,pristine)
        self.assertEqual(inspect(archive),declarations)
