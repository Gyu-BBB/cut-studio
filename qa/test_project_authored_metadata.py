"""Deterministic authored schema/argv/readback tests; no subprocess."""
import copy,json,unittest
from pathlib import Path
import project_authored_metadata as m
import loudness_export

FIXED={'author':'합성 Author = -i /not-a-path','description':'First line\n두 번째 = ; \' "$(literal)"','copyright':'© Synthetic 2026','includeInExport':True}

class AuthoredMetadata(unittest.TestCase):
    def test_exact_sparse_and_legacy(self):
        self.assertEqual(m.selected({}),{})
        self.assertEqual(m.normalize({}),{})
        self.assertEqual(m.normalize({'author':'','includeInExport':False}),{})
        self.assertEqual(m.normalize({'author':'명시적 작성자'}),{'author':'명시적 작성자','includeInExport':False})
        self.assertEqual(m.normalize(FIXED),FIXED)
        self.assertEqual(m.normalize({'author':'A'*120,'description':'🙂'*600,'copyright':'B'*120,'includeInExport':True}),{'author':'A'*120,'description':'🙂'*600,'copyright':'B'*120,'includeInExport':True})
    def test_malformed_rejected(self):
        for bad in (None,[],{'artist':'a'},{'author':['x']},{'author':True},{'includeInExport':1},{'includeInExport':True},
                    {'author':'\x00'},{'author':'x\nY'},{'description':'text\rx'},{'description':'x\u2028y'},{'author':'x\u202ey'},
                    {'copyright':'\ud800'},{'author':' '},{'author':'a'*121},{'description':'a'*601},{'copyright':'x'*121}):
            with self.subTest(bad=repr(bad)),self.assertRaisesRegex(ValueError,m.BAD):m.normalize(bad)
    def test_argv_literal_and_opt_in(self):
        project={'projectMetadata':copy.deepcopy(FIXED)}
        expected=('-map_metadata','-1','-movflags','+use_metadata_tags','-metadata:g','author='+FIXED['author'],
                  '-metadata:g','description='+FIXED['description'],'-metadata:g','copyright='+FIXED['copyright'])
        for format_ in ('mp4','hevc','prores422','prores4444Alpha'):self.assertEqual(m.mux_args(project,format_),expected)
        for format_ in ('pngSequence','tiffSequence','wavPcm24','wavTrackStems','rec709Copy'):self.assertEqual(m.mux_args(project,format_),())
        self.assertEqual(m.mux_args({},'mp4'),())
        self.assertEqual(m.mux_args({'projectMetadata':{**FIXED,'includeInExport':False}},'mp4'),())
        with self.assertRaisesRegex(ValueError,m.SCOPE):m.require_standard(project,special=True)
        with self.assertRaisesRegex(ValueError,m.SCOPE):m.require_standard(project,isolated=True)
        self.assertEqual(project['projectMetadata'],FIXED)
    def test_exact_readback_and_failure(self):
        project={'projectMetadata':FIXED};tags={k:v for k,v in FIXED.items() if k!='includeInExport'}
        encode=lambda d:json.dumps({'format':{'tags':d}},ensure_ascii=False).encode()
        m.verify(encode(tags),project)
        for bad in (encode({'author':tags['author']}),encode({**tags,'author':'different'}),encode({**tags,'copyright':['x']}),
                    encode({**tags,'extra':'x'}),b'{"format":{"tags":{"author":"a","author":"b"}}}',b'{}',b'x'*16385):
            with self.assertRaisesRegex(ValueError,m.VERIFY):m.verify(bad,project)
        self.assertEqual(m.probe_args('/exact/probe',Path('/own/result.mov')),
                         ['/exact/probe','-v','error','-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0','-show_entries','format_tags=author,description,copyright','-of','json','/own/result.mov'])
    def test_loudness_remux_uses_same_fixed_metadata(self):
        log='{"input_i":-16,"input_tp":-4,"input_lra":1,"input_thresh":-26,"target_offset":0}'
        commands=[]
        def run(stage,args):commands.append((stage,args));return log
        loudness_export.apply('/fixed/ffmpeg',Path('/own/input.mp4'),Path('/own/output.mp4'),-16,-1,run,authored_project={'projectMetadata':FIXED})
        stages=[x[0] for x in commands];self.assertEqual(stages,['loudnessMeasure','loudnessApply','loudnessVerify'])
        args=commands[1][1];self.assertEqual(tuple(args[-11:-1]),m.mux_args({'projectMetadata':FIXED},'mp4'))
        self.assertIn('+faststart',args);self.assertIn('+use_metadata_tags',args)
        self.assertNotIn('+use_metadata_tags',commands[0][1]);self.assertNotIn('+use_metadata_tags',commands[2][1])
    def test_native_project_schema_preserves_absent_and_explicit(self):
        import server
        bare={'version':1,'id':'a'*32,'name':'Synthetic','width':720,'height':720,'fps':24,'assets':[],
              'tracks':[{'id':'v1','type':'visual','name':'V'}],'clips':[]}
        before=server.validate(bare,isolated_assets={});self.assertNotIn('projectMetadata',before)
        actual=server.validate({**bare,'projectMetadata':FIXED},isolated_assets={})
        self.assertEqual(actual,{**before,'projectMetadata':FIXED})
        self.assertEqual(server.validate(actual,isolated_assets={}),actual)
        self.assertEqual(server.validate({**bare,'projectMetadata':{}},isolated_assets={}),before)
        with self.assertRaisesRegex(ValueError,m.BAD):server.validate({**bare,'projectMetadata':{'url':'x'}},isolated_assets={})
if __name__=='__main__':unittest.main()
