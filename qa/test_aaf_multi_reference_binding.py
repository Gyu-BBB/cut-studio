"""Multi-original private AAF reference retention; typed synthetic metadata only."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

import aaf_export
import aaf_inspect
import aaf_relink
import mcp_approved_aaf_export
import mcp_approved_aaf_import
from mcp_read_store import ReadFault

PREFIX='urn:smpte:umid:060a2b34.01010101.01010f00.13000000.060e2b34.7f7f2a80.4fa5c20f.'
REFS={'video':[
    dict(masterId=PREFIX+'00002001',sourceId=PREFIX+'00002002',masterSlot=7,sourceSlot=11,span=25),
    dict(masterId=PREFIX+'00002003',sourceId=PREFIX+'00002004',masterSlot=17,sourceSlot=19,span=40)],
      'audio':[
    dict(masterId=PREFIX+'00002005',sourceId=PREFIX+'00002006',masterSlot=9,sourceSlot=13,span=48000),
    dict(masterId=PREFIX+'00002007',sourceId=PREFIX+'00002008',masterSlot=23,sourceSlot=29,span=76800)]}
ORIGIN=500
LENGTH=21
ROWS={'video':((1,1,3),(6,2,3),(11,3,3),(16,4,3)),
      'audio':((0,1,3),(6,2,3),(12,3,3),(18,4,3))}

# Independent typed AAF author; it does not call Cut Studio's exporter.
AUTHOR = """
import json,sys,aaf2
from aaf2.mobid import MobID
assert aaf2.__version__=='1.7.1'
refs=json.loads(sys.argv[2]);rows=json.loads(sys.argv[3]);origin=int(sys.argv[4]);length=int(sys.argv[5])
with aaf2.open(sys.argv[1],'w') as f:
    comp=f.create.CompositionMob('Synthetic multi-original references');f.content.mobs.append(comp)
    for kind,medium,clock,slot in (('video','Picture',25,21),('audio','Sound',48000,22)):
        masters=[];unit=clock//25
        for ref in refs[kind]:
            source=f.create.SourceMob('Offline '+kind);source.mob_id=MobID(ref['sourceId'])
            source.descriptor=f.create.ImportDescriptor();ss=source.create_timeline_slot(clock,ref['sourceSlot'])
            ss.segment=f.create.Filler(medium,ref['span']);f.content.mobs.append(source)
            master=f.create.MasterMob('Offline master '+kind);master.mob_id=MobID(ref['masterId'])
            ms=master.create_timeline_slot(clock,ref['masterSlot'])
            ms.segment=source.create_source_clip(ref['sourceSlot'],start=0,length=ref['span']);f.content.mobs.append(master)
            masters.append(master)
        lane=comp.create_timeline_slot(clock,slot);seq=f.create.Sequence(media_kind=medium);lane.segment=seq
        cursor=0
        for index,(at,src,span) in enumerate(rows[kind]):
            if at>cursor:seq.components.append(f.create.Filler(medium,(at-cursor)*unit))
            ref_index=index%len(masters);master=masters[ref_index];ref=refs[kind][ref_index]
            seq.components.append(master.create_source_clip(ref['masterSlot'],start=src*unit,length=span*unit))
            cursor=at+span
        seq.length=cursor*unit
    tc=comp.create_timeline_slot(25,23);tc.segment=f.create.Timecode(25,False,length);tc.segment.start=origin
"""

# Independent typed oracle for actual exported bytes: compares each SourceClip
# against the expected reference entry for that cut, not just first-use order.
VERIFY = """
import json,sys,aaf2
assert aaf2.__version__=='1.7.1'
expected=json.loads(sys.argv[2]);origin=int(sys.argv[3]);length=int(sys.argv[4])
with aaf2.open(sys.argv[1],'r') as f:
    comp,=list(f.content.compositionmobs());picture,sound,tc=comp.slots
    expected_ids=set();assert not len(f.content.essencedata)
    for kind,lane,clock,medium in (('video',picture,25,'Picture'),('audio',sound,48000,'Sound')):
        unit=clock//25;seq=lane.segment;assert type(seq) is aaf2.components.Sequence and seq.media_kind==medium
        assert lane.origin==0 and lane.edit_rate==clock
        parts=iter(seq.components);cursor=0
        for row in expected[kind]:
            at,src,span=row['frames'];ref=row['ref']
            if at>cursor:
                gap=next(parts);assert type(gap) is aaf2.components.Filler and gap.media_kind==medium
                assert gap.length==(at-cursor)*unit
            clip=next(parts);assert type(clip) is aaf2.components.SourceClip and clip.media_kind==medium
            assert clip.start==src*unit and clip.length==span*unit and clip.slot_id==ref['masterSlot']
            master=clip.mob;assert type(master) is aaf2.mobs.MasterMob and str(master.mob_id)==ref['masterId']
            ms,=master.slots;assert ms.slot_id==ref['masterSlot'] and ms.origin==0 and ms.edit_rate==clock
            link=ms.segment;assert type(link) is aaf2.components.SourceClip and link.start==0 and link.length==ref['span']
            assert link.slot_id==ref['sourceSlot']
            source=link.mob;assert type(source) is aaf2.mobs.SourceMob and str(source.mob_id)==ref['sourceId']
            ss,=source.slots;assert ss.slot_id==ref['sourceSlot'] and ss.origin==0 and ss.edit_rate==clock
            assert type(ss.segment) is aaf2.components.Filler and ss.segment.length==ref['span'] and ss.segment.media_kind==medium
            assert type(source.descriptor) is aaf2.essence.ImportDescriptor
            loc=source.descriptor.get('Locator');assert loc is None or len(loc)==0
            expected_ids.update((ref['masterId'],ref['sourceId']));cursor=at+span
        assert next(parts,None) is None and seq.length==cursor*unit
    assert len(f.content.mobs)==len(expected_ids)+1
    assert tc.origin==0 and tc.edit_rate==25 and type(tc.segment) is aaf2.components.Timecode
    assert tc.segment.fps==25 and not tc.segment.drop and tc.segment.start==origin and tc.segment.length==length
print('canonical-ok')
"""


def refs(counts=(2,2)):
    return {k:copy.deepcopy(REFS[k][:n]) for k,n in zip(('video','audio'),counts,strict=True)}


def shape(refs_):
    return {k:v[0] if len(v)==1 else v for k,v in refs_.items()}


def witnesses(refs_):
    mapping={};assets={};bindings={}
    for kind,entries in refs_.items():
        bound=[]
        for i,ref in enumerate(entries,1):
            aid=kind[0]+str(i);mapping[kind+'-'+str(i)]=aid
            asset=dict(id=aid,type=kind,duration=ref['span']/(25 if kind=='video' else 48000),hasAudio=kind=='audio')
            asset.update({'rgbVideoSource':{'fps':25,'frames':ref['span']}} if kind=='video' else {
                'aafPcmSource':{'samples':ref['span']},'aafMonoSource':True})
            assets[aid]=(asset,None)
            bound.append({**ref,'assetId':aid})
        bindings[kind]=bound
    return mapping,assets,shape(bindings)


def raw_assets(assets):return {aid:value[0] for aid,value in assets.items()}


def plan_refs(binding):
    return [{k:v for k,v in item.items() if k in aaf_export.REFERENCE_FIELDS} for item in aaf_export._references(binding)]


class ReferenceBindingPure(unittest.TestCase):
    def test_dictionary_and_exact_two_list_shapes_mixed(self):
        for counts in ((1,1),(1,2),(2,1),(2,2)):
            with self.subTest(counts=counts):
                _,assets,binding=witnesses(refs(counts))
                before=copy.deepcopy(binding)
                self.assertEqual(aaf_export.reference_binding(binding,raw_assets(assets)),before)
                self.assertEqual(binding,before)
                self.assertEqual([len(aaf_export._references(binding[k])) for k in ('video','audio')],list(counts))

    def test_malformed_list_aliases_ids_slots_span_rejected(self):
        _,assets,binding=witnesses(refs())
        mutations=(lambda b:b.update(video=b['video'][:1]),lambda b:b['video'].append(b['video'][0]),
                   lambda b:b['video'][1].update(assetId='v1'),
                   lambda b:b['audio'][0].update(assetId='v1'),
                   lambda b:b['video'][1].update(masterId=b['audio'][0]['sourceId']),
                   lambda b:b['video'][1].update(sourceId=b['video'][1]['masterId']),
                   lambda b:b['audio'][0].update(masterId='file:///not-a-reference'),
                   lambda b:b['audio'][1].update(sourceSlot=True),
                   lambda b:b['audio'][1].update(sourceSlot=65536),
                   lambda b:b['video'][1].update(span=41),
                   lambda b:b['video'][0].update(locator='forbidden'))
        for mutate in mutations:
            bad=copy.deepcopy(binding);mutate(bad)
            with self.assertRaises(ValueError):aaf_export.reference_binding(bad,raw_assets(assets))
        missing=raw_assets(assets);missing.pop('v2')
        self.assertIsNone(aaf_export.reference_binding(binding,missing))
        stereo=copy.deepcopy(raw_assets(assets));stereo['a2']['aafMonoSource']=False
        self.assertIsNone(aaf_export.reference_binding(binding,stereo))

    def test_worker_requires_complete_exact_binding_lists_and_unique_ids(self):
        _,_,binding=witnesses(refs())
        plan={'tracks':{k:{'sourceTotals':[r['span'] for r in binding[k]],
                          'cuts':[[0,0,1,0],[2,0,1,1]],
                          'referenceBindings':plan_refs(binding[k])} for k in ('video','audio')}}
        self.assertEqual(aaf_export._writer_bindings(plan),{k:plan_refs(binding[k]) for k in ('video','audio')})
        for mutate in (lambda p:p['tracks']['audio'].pop('referenceBindings'),
                       lambda p:p['tracks']['video'].update(referenceBinding=plan_refs(binding['video'])[0]),
                       lambda p:p['tracks']['video']['referenceBindings'].pop(),
                       lambda p:p['tracks']['audio']['referenceBindings'][0].update(masterId=binding['video'][0]['sourceId']),
                       lambda p:p['tracks']['audio'].update(pairedStereo=True),
                       lambda p:p['tracks']['video']['cuts'].pop(),
                       lambda p:p['tracks']['video']['cuts'][1].__setitem__(3,2),
                       lambda p:p['tracks']['audio']['cuts'][1].__setitem__(3,True)):
            bad=copy.deepcopy(plan);mutate(bad)
            with self.assertRaisesRegex(aaf_export.ExportError,'^referenceBinding$'):aaf_export._writer_bindings(bad)


    def test_worker_reference_cut_exact_selected_source_bounds_and_integer_types(self):
        _,_,binding=witnesses(refs())
        plan={'tracks':{k:{'sourceTotals':[r['span'] for r in binding[k]],
                          'cuts':[[0,0,1,0],[2,0,1,1]],
                          'referenceBindings':plan_refs(binding[k])} for k in ('video','audio')}}
        # Each lane has distinct first/second original lengths. Test the
        # smaller source independently to catch a wrong maximum-span check.
        for kind,refs_ in binding.items():
            for index,ref in enumerate(refs_):
                full=ref['span']
                exact=copy.deepcopy(plan)
                exact['tracks'][kind]['cuts'][index]=[2*index,full-1,1,index]
                self.assertEqual(aaf_export._writer_bindings(exact),
                                 {k:plan_refs(binding[k]) for k in ('video','audio')})
                for cut in ([0,full,1,index],[0,full-1,2,index],[-1,0,1,index],
                            [0,-1,1,index],[0,0,0,index],[0,0,-1,index],
                            [True,0,1,index],[0,False,1,index],[0,0,True,index],
                            ['0',0,1,index],[0,0.0,1,index],[0,None,1,index],
                            [2**31-1,0,1,index]):
                    with self.subTest(kind=kind,index=index,cut=cut):
                        bad=copy.deepcopy(plan);bad['tracks'][kind]['cuts'][index]=cut
                        # The actual writer checks before invoking the AAF
                        # library; no worker or filesystem target is opened.
                        aaf2=Mock()
                        with self.assertRaisesRegex(aaf_export.ExportError,'^referenceBinding$'):
                            aaf_export.write(aaf2,{'fps':25,**bad},'unused')
                        aaf2.open.assert_not_called()
        for totals in (None,'25',{'source':25},[25,True]):
            bad=copy.deepcopy(plan);bad['tracks']['video']['sourceTotals']=totals
            with self.assertRaisesRegex(aaf_export.ExportError,'^referenceBinding$'):
                aaf_export._writer_bindings(bad)

    def test_worker_legacy_no_reference_path_unchanged(self):
        self.assertEqual(aaf_export._writer_bindings({'tracks':{'video':{'sourceTotal':25,'cuts':[[0,0,1]]}}}),{})


@unittest.skipUnless(os.environ.get('CUT_STUDIO_AAF_PYTHON'),'isolated pinned pyaaf2 needed')
class TypedMultiReferenceBinding(unittest.TestCase):
    def worker(self,code,path,*args):
        return subprocess.run([os.environ['CUT_STUDIO_AAF_PYTHON'],'-I','-B','-c',code,str(path),*args],
                              cwd=path.parent,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},check=True,timeout=5,capture_output=True)

    def author(self,root,refs_):
        path=Path(root)/'independent.aaf'
        self.worker(AUTHOR,path,json.dumps(refs_),json.dumps(ROWS),str(ORIGIN),str(LENGTH))
        return path,path.read_bytes()

    def oracle(self,root,raw,doc,binding,name):
        path=Path(root)/(name+'.aaf');path.write_bytes(raw)
        by_asset={r['assetId']:r for lane in binding.values() for r in aaf_export._references(lane)}
        expected={k:[dict(frames=[round(c[key]*25) for key in ('start','sourceIn','duration')],ref=by_asset[c['assetId']])
                     for c in sorted(doc['clips'],key=lambda clip:clip['start']) if c['kind']==k] for k in ('video','audio')}
        self.assertEqual(self.worker(VERIFY,path,json.dumps(expected),str(ORIGIN),str(LENGTH)).stdout,b'canonical-ok\n')
        self.assertEqual(path.read_bytes(),raw)

    def test_two_originals_and_mixed_preserve_exact_manual_identity_after_cut_reorder(self):
        from server import validate
        for counts in ((2,2),(2,1),(1,2),(1,1)):
            with self.subTest(counts=counts),tempfile.TemporaryDirectory(prefix='cut-aaf-multi-reference-') as root:
                refs_=refs(counts);path,raw=self.author(root,refs_)
                mapping,assets,binding=witnesses(refs_)
                report=aaf_relink.check(raw)
                self.assertNotIn('referenceBindings',report)
                private=aaf_inspect.inspect(raw,offline=True,bindings=True)
                self.assertEqual(private['referenceBindings'],shape(refs_))
                if any(n>1 for n in counts):
                    with self.assertRaisesRegex(ReadFault,'AAF_IMPORT_SCOPE'):mcp_approved_aaf_import._scope(private)
                native=lambda d:validate(d,isolated_assets=assets)
                doc=aaf_relink.relink(raw,'','','1280x720',report['revision'],assets.__getitem__,native,source_map=json.dumps(mapping))
                self.assertEqual(doc['aafReferenceBinding'],binding)
                self.assertEqual(native(copy.deepcopy(doc))['aafReferenceBinding'],binding)
                self.assertEqual(doc['aafTimecode'],{'fps':25,'startFrame':ORIGIN})
                self.assertEqual(len(doc['clips']),8)
                # Moving the first two cuts changes source-key first-use
                # order. Reference identity must follow asset ID, not index.
                changed=copy.deepcopy(doc)
                for kind in ('video','audio'):
                    a,b,*_=sorted((c for c in changed['clips'] if c['kind']==kind),key=lambda c:c['start'])
                    a['start'],b['start']=b['start'],a['start']
                plan=aaf_export.ready(changed,native,preserve_references=True)
                for kind,count in zip(('video','audio'),counts,strict=True):
                    expected=plan_refs(binding[kind])
                    if count==2:
                        self.assertEqual(plan['tracks'][kind]['referenceBindings'],expected[::-1])
                        self.assertNotIn('referenceBinding',plan['tracks'][kind])
                    else:
                        self.assertEqual(plan['tracks'][kind]['referenceBinding'],expected[0])
                        self.assertNotIn('referenceBindings',plan['tracks'][kind])
                out=aaf_export.export(plan)
                self.oracle(root,out,changed,binding,'canonical')
                checked=aaf_inspect.inspect(out,offline=True,bindings=True)
                self.assertEqual({k:aaf_export._references(v) for k,v in checked['referenceBindings'].items()},
                                 {k:list(reversed(v)) if len(v)==2 else v for k,v in refs_.items()})
                # Unchecked/default export still creates fresh references.
                default=aaf_export.export(aaf_export.ready(changed,native))
                fresh=aaf_inspect.inspect(default,offline=True,bindings=True)['referenceBindings']
                ids=lambda values:{r[k] for lane in values.values() for r in aaf_export._references(lane) for k in ('masterId','sourceId')}
                self.assertTrue(ids(fresh).isdisjoint(ids(shape(refs_))))
                with self.assertRaisesRegex(ReadFault,'AAF_EXPORT_SCOPE'):mcp_approved_aaf_export.projection(doc,'v1','a1')
                self.assertEqual(path.read_bytes(),raw)

    def test_equal_spans_follow_explicit_manual_mapping_not_inferred_identity(self):
        from server import validate
        with tempfile.TemporaryDirectory(prefix='cut-aaf-multi-reference-equal-') as root:
            refs_=refs();refs_['video'][1]['span']=25;refs_['audio'][1]['span']=48000
            path,raw=self.author(root,refs_);report=aaf_relink.check(raw)
            _,assets,binding=witnesses(refs_);native=lambda d:validate(d,isolated_assets=assets)
            # Equal verified spans do not identify content. The user's
            # explicit mapping is authoritative, even when deliberately
            # opposite to the fixture labels.
            mapping={'video-1':'v2','video-2':'v1','audio-1':'a2','audio-2':'a1'}
            doc=aaf_relink.relink(raw,'','','1280x720',report['revision'],assets.__getitem__,native,source_map=json.dumps(mapping))
            for kind,lane in binding.items():
                lane[0]['assetId'],lane[1]['assetId']=lane[1]['assetId'],lane[0]['assetId']
                self.assertEqual(doc['aafReferenceBinding'][kind],lane)
            out=aaf_export.export(aaf_export.ready(doc,native,preserve_references=True))
            self.oracle(root,out,doc,binding,'explicit')
            self.assertEqual(path.read_bytes(),raw)

    def test_reference_preserve_rejects_missing_replaced_or_invalid_binding_and_wrong_mapping(self):
        from server import validate
        with tempfile.TemporaryDirectory(prefix='cut-aaf-multi-reference-denial-') as root:
            refs_=refs();path,raw=self.author(root,refs_);report=aaf_relink.check(raw)
            mapping,assets,binding=witnesses(refs_);native=lambda d:validate(d,isolated_assets=assets)
            doc=aaf_relink.relink(raw,'','','1280x720',report['revision'],assets.__getitem__,native,source_map=json.dumps(mapping))
            trimmed=copy.deepcopy(doc);trimmed['clips']=[c for c in trimmed['clips'] if c['assetId']!='v2']
            with self.assertRaisesRegex(aaf_export.ExportError,'^referenceBinding$'):aaf_export.ready(trimmed,native,preserve_references=True)
            replacement=copy.deepcopy(doc);replacement['assets'].append(dict(id='v3'))
            new_assets={**assets,'v3':({**assets['v2'][0],'id':'v3'},None)}
            for c in replacement['clips']:
                if c['assetId']=='v2':c['assetId']='v3'
            replace_native=lambda d:validate(d,isolated_assets=new_assets)
            with self.assertRaisesRegex(aaf_export.ExportError,'^referenceBinding$'):aaf_export.ready(replacement,replace_native,preserve_references=True)
            self.assertEqual(len(aaf_export.ready(replacement,replace_native)['tracks']['video']['cuts']),4)
            malformed=copy.deepcopy(doc);malformed['aafReferenceBinding']['video'][1]['masterId']=binding['video'][0]['masterId']
            with self.assertRaises(aaf_export.ExportError):aaf_export.ready(malformed,native,preserve_references=True)
            read=Mock(side_effect=assets.__getitem__);check=Mock()
            alias={**mapping,'video-2':'v1'}
            with self.assertRaisesRegex(aaf_inspect.InspectorError,'^selection$'):
                aaf_relink.relink(raw,'','','1280x720',report['revision'],read,check,source_map=json.dumps(alias))
            read.assert_not_called();check.assert_not_called()
            wrong={**mapping,'video-1':'v2','video-2':'v1'}
            with self.assertRaisesRegex(aaf_inspect.InspectorError,'^video$'):
                aaf_relink.relink(raw,'','','1280x720',report['revision'],read,check,source_map=json.dumps(wrong))
            check.assert_not_called()
            self.assertEqual(path.read_bytes(),raw)

    def test_reference_set_not_partially_retained_when_one_slot_is_outside_bound(self):
        from server import validate
        with tempfile.TemporaryDirectory(prefix='cut-aaf-multi-reference-unbound-') as root:
            refs_=refs();refs_['video'][1]['sourceSlot']=65536
            path,raw=self.author(root,refs_);report=aaf_relink.check(raw)
            self.assertNotIn('referenceBindings',aaf_inspect.inspect(raw,offline=True,bindings=True))
            mapping,assets,_=witnesses(refs_);native=lambda d:validate(d,isolated_assets=assets)
            doc=aaf_relink.relink(raw,'','','1280x720',report['revision'],assets.__getitem__,native,source_map=json.dumps(mapping))
            self.assertNotIn('aafReferenceBinding',doc)
            with self.assertRaisesRegex(aaf_export.ExportError,'^referenceBinding$'):aaf_export.ready(doc,native,preserve_references=True)
            self.assertEqual(path.read_bytes(),raw)


if __name__=='__main__':unittest.main()
