"""Independent authored xmeml linked A/V metadata only; no host/SDK/media."""
import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import exchange
import premiere_xml_linked_roundtrip as linked
import premiere_xml_roundtrip as picture
from qa import premiere_xml_comparison as cli

FPS=25
PRIVATE='/NOT-TO-BE-OPENED-PRIVATE-XML'
SOURCE_NAMES={'a':'Red-private.mp4','b':'Blue-private.mp4'}
ROWS=[('a',2,4,3),('b',8,7,4),('a',15,9,5)]


def element(parent,tag,text=None,**attrs):
    node=ET.SubElement(parent,tag,attrs)
    if text is not None:node.text=str(text)
    return node


def rate(parent):
    r=element(parent,'rate');element(r,'timebase',FPS);element(r,'ntsc','FALSE')


def settings(parent):
    s=element(parent,'samplecharacteristics');rate(s)
    for tag,value in [('width',1280),('height',720),('anamorphic','FALSE'),('pixelaspectratio','square'),('fielddominance','none')]:
        element(s,tag,value)


def audio_settings(parent):
    s=element(parent,'samplecharacteristics');element(s,'depth',16);element(s,'samplerate',48000)


def author():
    # Authored without native export/import/comparator helpers; models the
    # documented/native reciprocal link and file-ref grammar explicitly.
    root=ET.Element('xmeml',version='5');seq=element(root,'sequence',id='sequence-independent')
    element(seq,'name','private sequence');element(seq,'duration',20);rate(seq)
    tc=element(seq,'timecode');rate(tc);element(tc,'string','00:00:01:00');element(tc,'frame',25);element(tc,'displayformat','NDF')
    media=element(seq,'media');v=element(media,'video');a=element(media,'audio')
    settings(element(v,'format'));audio_settings(element(a,'format'));element(a,'numOutputChannels',2)
    full=set()
    for kind,owner,name in [('video',v,'Picture'),('audio',a,'Sound')]:
        tr=element(owner,'track');element(tr,'name',name);element(tr,'enabled','TRUE');element(tr,'locked','FALSE')
        for i,(aid,at,src,span) in enumerate(ROWS,1):
            c=element(tr,'clipitem',id=f'{kind}-{i}')
            element(c,'name',SOURCE_NAMES[aid]);element(c,'enabled','TRUE')
            element(c,'duration',50);rate(c)
            for tag,value in [('start',at),('end',at+span),('in',src),('out',src+span)]:element(c,tag,value)
            f=element(c,'file',id='file-'+aid)
            if aid not in full:
                full.add(aid);element(f,'name',SOURCE_NAMES[aid]);element(f,'pathurl',(Path(PRIVATE)/SOURCE_NAMES[aid]).as_uri())
                rate(f);element(f,'duration',50);m=element(f,'media');settings(element(m,'video'))
                au=element(m,'audio');audio_settings(au);element(au,'channelcount',2)
            st=element(c,'sourcetrack');element(st,'mediatype',kind);element(st,'trackindex',1)
            for peer in ('video','audio'):
                l=element(c,'link');element(l,'linkclipref',f'{peer}-{i}');element(l,'mediatype',peer)
                element(l,'trackindex',1);element(l,'clipindex',i)
    mark=element(seq,'marker');element(mark,'name','private cue');element(mark,'in',7);element(mark,'out',-1)
    return ET.tostring(root,encoding='unicode')


BASE=author()


def edited(change,text=BASE):
    root=ET.fromstring(text);change(root);return ET.tostring(root,encoding='unicode')


def native():
    assets={aid:(dict(id=aid,type='video',name=name,width=1280,height=720,duration=2,hasAudio=True),
                 Path(PRIVATE)/name) for aid,name in SOURCE_NAMES.items()}
    tracks=[dict(id='v',type='visual',name='Picture'),dict(id='a',type='audio',name='Sound')]
    clips=[]
    for n,(aid,at,src,span) in enumerate(ROWS,1):
        common=dict(assetId=aid,start=at/FPS,duration=span/FPS,sourceIn=src/FPS)
        clips.append(dict(common,id=f'v{n}',trackId='v',kind='video',audioDetached=True,avPeerId=f'a{n}'))
        clips.append(dict(common,id=f'a{n}',trackId='a',kind='audio',audioFromVideo=True,avOriginId=f'v{n}',avPeerId=f'v{n}'))
    p=dict(name='private sequence',width=1280,height=720,fps=25,tracks=tracks,clips=clips,
           aafTimecode={'fps':25,'startFrame':25},markers=[dict(id='m',time=7/25,name='private cue')])
    return p,assets


class LinkedAvComparison(unittest.TestCase):
    def test_independent_document_matches_native_export_and_import_links(self):
        p,assets=native()
        xml=exchange.export_xml(p,assets.__getitem__,verified_channels={'a':2,'b':2})
        self.assertEqual(xml['omittedItems'],{})
        with patch('builtins.open',side_effect=AssertionError('no file access')):
            self.assertEqual(linked.project(BASE),linked.project(xml['xml']))
            result=linked.compare(BASE,xml['xml'])
        self.assertTrue(result['allComparedMetadataMatches'])
        self.assertTrue(result['reciprocalLinkGraphVerified'])
        self.assertEqual(result['beforeLinkedPairs'],3)
        for name in (PRIVATE,*SOURCE_NAMES.values(),'private sequence','private cue'):
            self.assertNotIn(name,json.dumps(result))
        for k in ('hostRunVerified','actualRenderParityVerified','mediaOpened','pathsReturned','projectModified'):
            self.assertIs(result[k],False)
        got=exchange.import_xml({'xml':BASE,'assetIds':list(assets),'preserveLinkedAudio':True},
                assets.__getitem__,lambda p:p,lambda aid,fps:2)
        self.assertEqual(got['ignoredFeatures'],0)
        clips={c['id']:c for c in got['project']['clips']}
        for c in (v for v in clips.values() if v['kind']=='video'):
            peer=clips[c['avPeerId']]
            self.assertTrue(c['audioDetached'] and peer['audioFromVideo'])
            self.assertEqual((peer['avPeerId'],peer['avOriginId']),(c['id'],c['id']))
            self.assertEqual(tuple(c[k] for k in ('assetId','start','duration','sourceIn')),
                             tuple(peer[k] for k in ('assetId','start','duration','sourceIn')))
        self.assertEqual(len(clips),6)
        with self.assertRaises(ValueError):picture.compare(BASE,BASE)

    def test_semantic_host_id_rewrite_and_file_definition_order(self):
        def change(root):
            root.set('version','4')
            for c in root.iter('clipitem'):c.set('id','host-'+c.get('id'))
            for edge in root.iter('linkclipref'):edge.text='host-'+edge.text
            for f in root.iter('file'):
                f.set('id','host-'+f.get('id'))
                if f.find('pathurl') is not None:f.find('pathurl').text=f.findtext('pathurl').replace('file:///','file://localhost/')
            files=[f for f in root.iter('file') if f.get('id')=='host-file-a']
            for child in list(files[0]):files[0].remove(child);files[-1].append(child)
            # Reciprocal edge order is not semantically significant.
            for c in root.iter('clipitem'):
                edges=c.findall('link')
                for edge in edges:c.remove(edge)
                for edge in reversed(edges):c.append(edge)
        self.assertTrue(linked.compare(BASE,edited(change))['allComparedMetadataMatches'])

    def test_authored_project_wrapper_label_is_compared_privately(self):
        def wrapped(name):
            root=ET.fromstring(BASE);sequence=root.find('sequence');root.remove(sequence)
            wrapper=element(root,'project',id='project-independent')
            if name is not None:element(wrapper,'name',name)
            element(wrapper,'children').append(sequence)
            return ET.tostring(root,encoding='unicode')
        name='private authored project wrapper'
        canonical=wrapped(None);named=wrapped(name)
        self.assertTrue(linked.compare(BASE,canonical)['allComparedMetadataMatches'])
        self.assertTrue(linked.compare(named,named)['projectWrapperLabelMatches'])
        for a,b in ((BASE,named),(named,canonical),(named,wrapped(name+' changed'))):
            report=linked.compare(a,b)
            self.assertFalse(report['projectWrapperLabelMatches'])
            self.assertFalse(report['allComparedMetadataMatches'])
            self.assertTrue(report['sequenceFormatMatches'])
            self.assertNotIn(name,json.dumps(report))
        # Invalid blank names are outside the inherited XML grammar.
        with self.assertRaises(ValueError):linked.compare(BASE,wrapped(' '))

    def test_valid_changes_detected_without_paths_or_labels(self):
        def pair_trim(root):
            for kind in ('video','audio'):
                c=root.find(f'./sequence/media/{kind}/track/clipitem')
                c.find('in').text='5';c.find('out').text='8'
        changed=linked.compare(BASE,edited(pair_trim))
        self.assertFalse(changed['audioCutTimingMatches']);self.assertFalse(changed['pictureCutTimingMatches'])
        self.assertFalse(changed['linkedPairTimingMatches']);self.assertFalse(changed['allComparedMetadataMatches'])
        uri=edited(lambda r:setattr(r.find('.//file/pathurl'),'text','file:///different/location.mp4'))
        moved=linked.compare(BASE,uri)
        self.assertFalse(moved['pictureSourceAssignmentsMatch']);self.assertFalse(moved['audioSourceAssignmentsMatch'])
        self.assertFalse(moved['sourceMetadataMatches']);self.assertNotIn('/different/',json.dumps(moved))
        def set_(path,value):return lambda root:setattr(root.find(path),'text',value)
        for field,change in [
            ('audioSourceAssignmentsMatch',set_('./sequence/media/audio/track/clipitem/name','other private label')),
            ('trackLayoutMatches',set_('./sequence/media/audio/track/enabled','FALSE')),
            ('pointMarkersMatch',set_('.//marker/name','changed private cue')),
            ('sourceMetadataMatches',set_('.//file/media/audio/channelcount','1')),
            ('sequenceFormatMatches',set_('./sequence/name','changed sequence'))]:
            with self.subTest(field=field):
                report=linked.compare(BASE,edited(change));self.assertFalse(report[field])
                self.assertFalse(report['allComparedMetadataMatches'])
                self.assertNotIn(PRIVATE,json.dumps(report))

    def test_contradictory_link_timing_and_unsupported_metadata_refused(self):
        def set_(path,value):return lambda root:setattr(root.find(path),'text',value)
        def add(path,tag):return lambda root:ET.SubElement(root.find(path),tag)
        prefix='./sequence/media/audio/track/clipitem'
        def unlink(r):c=r.find(prefix);c.remove(c.findall('link')[0])
        def duplicate(r):c=r.find(prefix);c.append(copy.deepcopy(c.find('link')))
        def separate_clock(r):
            c=r.find(prefix);c.find('start').text='3';c.find('end').text='6'
        def different_source(r):r.find(prefix+'/file').set('id','file-b')
        for fn in (unlink,duplicate,separate_clock,different_source,
                   set_(prefix+'/link/linkclipref','video-3'),set_(prefix+'/link/clipindex','3'),
                   set_(prefix+'/link/trackindex','2'),set_(prefix+'/sourcetrack/mediatype','video'),
                   add(prefix,'filter'),add(prefix,'transitionitem'),add(prefix,'clipitem'),
                   add(prefix+'/file','pathurl'),set_('.//file/media/audio/channelcount','6'),
                   set_('.//file/media/audio/samplecharacteristics/samplerate','44100'),
                   set_('.//file/pathurl','https://never.invalid/clip.mp4'),
                   set_('.//file/pathurl','file:///hidden/%2e%2e/private.mp4'),
                   set_('./sequence/duration','21')):
            with self.subTest(fn=fn):
                with self.assertRaises(ValueError):linked.compare(BASE,edited(fn))
        for bad in ('<!DOCTYPE xmeml SYSTEM "https://never.invalid/x">'+BASE,
                    '<!DOCTYPE xmeml [<!ENTITY a SYSTEM "file:///private">]>'+BASE):
            with self.assertRaises(ValueError):linked.compare(BASE,bad)

    def test_explicit_cli_selected_scope_and_private_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=Path(tmp)/'before.xml';b=Path(tmp)/'after.xml';a.write_text(BASE);b.write_text(BASE)
            out=io.StringIO();err=io.StringIO()
            with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
                self.assertEqual(cli.main(['--linked-av',str(a),str(b)]),0)
            result=json.loads(out.getvalue());self.assertTrue(result['allComparedMetadataMatches'])
            self.assertNotIn(str(a),out.getvalue())
            with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli.main([str(a),str(b)]),2)


if __name__=='__main__':unittest.main()
