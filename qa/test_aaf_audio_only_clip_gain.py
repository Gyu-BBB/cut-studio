"""Independent bounded AS-01 audio-only clip gain graph/plan tests; no SDK/I/O."""
import contextlib,copy,hashlib,json,sys,types,unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

import aaf_export,aaf_inspect,aaf_relink
from qa.test_aaf_audio_only_two_source import (
    author,assets,validate,raw_project,expected as plain_expected,CUTS,TOTALS,SOURCE_IDS,U,SENTINEL,WriteMob,WriteSequence)
from qa.test_aaf_slot_state_loss import Fields

# Independent AS-01 §12.17 and pyaaf2 model declarations, not product constants.
OP='9d2ea894-0968-11d3-8a38-0050040ef7d2'
AMP='e4962321-2267-11d3-8a4c-0050040ef7d2'
RATIONAL='03010100-0000-0000-060e-2b3401040101'
GAINS=(0,500000,2000000,None)
class Definition(Fields):
    base_keys=('ObjClass','Identification','Name','Type')
class Op(Fields):
    base_keys=('ObjClass','Identification','Name','DataDefinition','IsTimeWarp','NumberInputs','Bypass','ParametersDefined')
    def __getitem__(self,k):return types.SimpleNamespace(value=self.props[k])
class Constant(Fields):
    base_keys=('ObjClass','Definition','Value')
    def __getitem__(self,k):
        assert k=='Value'
        return types.SimpleNamespace(data=b'v'*25,typedef=types.SimpleNamespace(decode_typedef=lambda _:types.SimpleNamespace(auid=RATIONAL)))
class Group(Fields):base_keys=('ObjClass','DataDefinition','Length','Operation','InputSegments','Parameters')

def gain_project():
    p=raw_project()
    for c,g in zip(p['clips'],GAINS,strict=True):
        if g is not None:c['volume']=g/1000000
    return p

def expected():
    p=plain_expected();p['audioOnlyGain']=True
    for row,g in zip(p['tracks']['audio']['cuts'],GAINS,strict=True):
        if g is not None:row.append(g)
    return p

def independently_authored():
    mod,comp,masters,sources,seq,objects=author()
    mod.components.OperationGroup=Group;mod.misc=types.SimpleNamespace(ConstantValue=Constant)
    decl=Definition(auid=AMP,typedef=types.SimpleNamespace(auid=RATIONAL),name='Amplitude multiplier')
    # The known standard Bypass/IsTimeWarp fields are already listed in keys.
    operation=Op(auid=OP,media_kind='Sound',number_inputs=1,parameters=[decl],name='Mono Audio Gain')
    operation.props.update(IsTimeWarp=False,Bypass=1)
    for i,g in zip([1,3,5,7],GAINS,strict=True):
        if g is None:continue
        cut=seq.components[i]
        param=Constant(parameterdef=decl,value=Fraction(g,1000000))
        seq.components[i]=Group(operation=operation,segments=[cut],parameters=[param],length=cut.length,media_kind='Sound')
    return mod,comp,seq

def inspected(mod,allow=True):
    with patch.dict(sys.modules,{'aaf2':mod}):
        return aaf_inspect.offline_document(mod,Path('/not-opened'),bindings=True,audio_only_gain=allow)

class AudioOnlyClipGain(unittest.TestCase):
    def test_opt_in_plan_exact_and_legacy_default_unchanged(self):
        raw=gain_project();before=copy.deepcopy(raw)
        self.assertEqual(aaf_export.ready(raw,validate,audio_only=True,audio_only_gain=True),expected());self.assertEqual(raw,before)
        self.assertEqual(aaf_export.ready(raw_project(),validate,audio_only=True),plain_expected())
        for opts in ({'audio_only':True},{'audio_only_gain':True},{'audio_only':True,'audio_only_gain':True,'paired_stereo':True}):
            with self.assertRaises(aaf_export.ExportError):aaf_export.ready(raw,validate,**opts)
        for mutate in (lambda p:p['clips'][0].update(volume=True),lambda p:p['clips'][0].update(volume=.1234567),
                       lambda p:p['clips'][0].update(volume=2.1),lambda p:p['clips'][0].update(audioFadeIn=.04),
                       lambda p:p['clips'][0].update(audioFX={'gain':1}),lambda p:p['tracks'][0].update(audioGainDb=1),
                       lambda p:p['clips'][2].update(sourceIn=50/25),lambda p:[c.update(volume=1) for c in p['clips']]):
            p=gain_project();mutate(p)
            with self.assertRaises(aaf_export.ExportError):aaf_export.ready(p,validate,audio_only=True,audio_only_gain=True)
        for mutate in (lambda p:p.pop('audioOnlyGain'),lambda p:p.update(audioOnlyGain=False),
                       lambda p:p['tracks']['audio']['cuts'][0].__setitem__(4,True),lambda p:p['tracks']['audio']['cuts'][0].__setitem__(4,1000000),
                       lambda p:p['tracks']['audio']['cuts'][0].__setitem__(4,2000001),lambda p:p['tracks']['audio'].update(trackGainPpm=1000000),
                       lambda p:p['tracks']['audio']['cuts'][2].__setitem__(1,999999),lambda p:[r.pop() for r in p['tracks']['audio']['cuts'] if len(r)==5]):
            p=expected();mutate(p)
            with self.assertRaises(aaf_export.ExportError):aaf_export.check_audio_only_plan(p)
    def test_independent_graph_relink_edit_reexport_exact_handles(self):
        mod,_,_=independently_authored();report=inspected(mod)
        self.assertTrue(report['audioOnly'] and report['audioOnlyGain'])
        self.assertEqual((report['fps'],report['length'],report['compositionStartFrame']),(25,20,375))
        cuts=report['tracks']['audio']['cuts']
        self.assertEqual([(c['offset'],c['sourceStart'],c['length'],c['sourceKey'],c.get('linearGainPpm')) for c in cuts],
                         [(a*U,b*U,d*U,'audio-'+str(i+1),g) for (a,b,d,i),g in zip(CUTS,GAINS,strict=True)])
        self.assertEqual(report['tracks']['audio']['sources'],[{'key':'audio-1','sourceTotal':TOTALS[0]},{'key':'audio-2','sourceTotal':TOTALS[1]}])
        self.assertNotIn('referenceBindings',report)
        with self.assertRaises(aaf_inspect.InspectorError):inspected(mod,False)
        plain=author()[0]
        with self.assertRaises(aaf_inspect.InspectorError):inspected(plain,True)
        def parse(raw,offline=False,bindings=False,audio_only_gain=False):
            self.assertEqual(raw,SENTINEL);self.assertTrue(offline and audio_only_gain);return report
        rev=hashlib.sha256(SENTINEL).hexdigest();mapping={'audio-1':SOURCE_IDS[0],'audio-2':SOURCE_IDS[1]}
        with patch.object(aaf_inspect,'inspect',side_effect=parse):
            checked=aaf_relink.check(SENTINEL,audio_only_gain=True);self.assertEqual(checked['revision'],rev)
            p=aaf_relink.relink(SENTINEL,'','','1280x720',rev,assets().__getitem__,validate,source_map=json.dumps(mapping),audio_only_gain=True)
        self.assertEqual([c['volume'] for c in p['clips']],[0,.5,2,1])
        self.assertEqual(aaf_export.ready(p,validate,audio_only=True,audio_only_gain=True),expected())
        p['clips'][1].update(volume=.75,sourceIn=3/25)
        plan=aaf_export.ready(validate(p),validate,audio_only=True,audio_only_gain=True)
        want=expected();want['tracks']['audio']['cuts'][1][1]=3*U;want['tracks']['audio']['cuts'][1][4]=750000
        self.assertEqual(plan,want)
    def test_refuses_noncanonical_gain_and_authored_loss(self):
        for change in (lambda g:g.props.update(Rendering=object()),lambda g:g.props.update(KLVData=[1]),
                       lambda g:g.props.update(BypassOverride=1),lambda g:g.operation.props.update(OperationCategory=1),
                       lambda g:g.operation.props.update(DegradeTo=[]),lambda g:setattr(g.operation,'auid','foreign'),
                       lambda g:setattr(g.operation,'name','other'),lambda g:g.operation.parameters[0].props.update(DisplayUnits='dB'),
                       lambda g:g.parameters[0].props.update(Interpolation='linear'),lambda g:setattr(g.parameters[0],'value',Fraction(1,3)),
                       lambda g:setattr(g.parameters[0],'value',Fraction(1)),lambda g:setattr(g,'length',g.length-1),
                       lambda g:g.segments[0].props.update(FadeInLength=1)):
            mod,_,seq=independently_authored();change(seq.components[1])
            with self.assertRaises(aaf_inspect.InspectorError):inspected(mod)
    def test_route_and_worker_opt_in_and_no_new_mcp_mode(self):
        root=Path(__file__).resolve().parents[1];src=(root/'server.py').read_text()
        route=src.split("if self.path=='/api/exchange/aaf/export-offline':",1)[1].split("if self.path in ('/api/exchange/mogrt/inspect'",1)[0]
        self.assertIn("'audioOnlyGain'",route);self.assertIn("audio_only_gain':True} if raw.get('audioOnlyGain')",route)
        self.assertIn("X-AAF-Audio-Only-Gain",route);self.assertIn("gain_mode not in (None,'1')",route)
        self.assertIn('aaf_relink.check(data,**gain_options)',route);self.assertIn("source_map=self.headers.get('X-AAF-Sources'),**gain_options",route)
        worker=(root/'aaf_inspect.py').read_text()
        for flag in ('--offline-audio-only-gain','--offline-audio-only-gain-bindings'):self.assertIn(flag,worker)
        self.assertNotIn('audio_only_gain',(root/'mcp_approved_aaf_export.py').read_text())
        self.assertNotIn('audio_only_gain',(root/'mcp_approved_aaf_import.py').read_text())

    def test_actual_product_writer_wrap_declarations_on_independent_adapter(self):
        records=[]
        class DefinitionWriter:
            def __init__(self,ident,name,typedef=None):self.auid=str(ident);self.name=name;self.typedef=typedef
        class OpWriter(DefinitionWriter):
            def __init__(self,ident,name):super().__init__(ident,name);self.props={};self.parameters=[]
            def __getitem__(self,key):
                class P:
                    @property
                    def value(inner):return self.props[key]
                    @value.setter
                    def value(inner,v):self.props[key]=v
                return P()
        defs={};dictionary=types.SimpleNamespace(lookup_operationdef=lambda k:defs.get(str(k)),register_def=lambda d:defs.__setitem__(d.auid,d))
        def group(key,length,kind):return types.SimpleNamespace(kind='gain',operation=str(key),length=length,media_kind=kind,segments=[],parameters=[])
        make=types.SimpleNamespace(CompositionMob=lambda n:WriteMob('composition',n),MasterMob=lambda n:WriteMob('master',n),
            SourceMob=lambda n:WriteMob('source',n),ImportDescriptor=lambda:types.SimpleNamespace(kind='offline'),
            Filler=lambda k,n:types.SimpleNamespace(kind='filler',media_kind=k,length=n),Sequence=lambda media_kind:WriteSequence(media_kind),
            Timecode=lambda fps,drop,length:types.SimpleNamespace(kind='timecode',fps=fps,drop=drop,length=length),
            ParameterDef=DefinitionWriter,OperationDef=OpWriter,OperationGroup=group,ConstantValue=lambda key,value:types.SimpleNamespace(parameter=str(key),value=value))
        file=types.SimpleNamespace(create=make,dictionary=dictionary,content=types.SimpleNamespace(mobs=records))
        adapter=types.SimpleNamespace(open=lambda target,mode:contextlib.nullcontext(file));mod=types.ModuleType('aaf2.auid');mod.AUID=str
        with patch.dict(sys.modules,{'aaf2.auid':mod}):aaf_export.write(adapter,expected(),Path('/not-opened'))
        self.assertEqual(set(defs),{OP,AMP});self.assertEqual(defs[AMP].typedef,'Rational')
        self.assertEqual((defs[OP].number_inputs,defs[OP].media_kind,defs[OP].props),(1,'Sound',{'IsTimeWarp':False,'Bypass':1}))
        sound=records[0].slots[0].segment
        for entry,(at,src,span,index),gain in zip([p for p in sound.components if p.kind!='filler'],CUTS,GAINS,strict=True):
            if gain is not None:
                self.assertEqual((entry.operation,entry.media_kind,entry.length),(OP,'Sound',span*U));param,=entry.parameters
                self.assertEqual((param.parameter,param.value),(AMP,Fraction(gain,1000000)));entry,=entry.segments
            self.assertIs(entry.mob,records[2+2*index]);self.assertEqual((entry.start,entry.length),(src*U,span*U))
        self.assertEqual(sound.length,20*U)
if __name__=='__main__':unittest.main()
