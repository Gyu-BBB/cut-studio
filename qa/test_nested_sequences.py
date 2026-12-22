import copy
import json
import random
import unittest
from dataclasses import FrozenInstanceError

import nested_sequences as ns


def cut(id_, asset, start, source, length):
    return dict(id=id_,kind='media',assetId=asset,startFrame=start,sourceFrame=source,lengthFrames=length)


def link(id_, child, start, source, length):
    return dict(id=id_,kind='sequence',sequenceId=child,startFrame=start,sourceFrame=source,lengthFrames=length)


def lane(id_, duration, *items):
    return dict(id=id_,durationFrames=duration,items=list(items))


def document(*nodes, root='root'):
    return dict(version=1,fps=30,rootId=root,nodes=list(nodes))


class NestedSequenceTests(unittest.TestCase):
    def setUp(self):
        self.media=dict(a=200,b=200)
        self.root=lane('root',40,cut('intro','a',0,10,4),
                       link('left','child',5,2,9),link('right','child',20,0,10))
        self.child=lane('child',12,cut('base','b',1,7,4),link('inner','grand',6,3,4))
        self.grand=lane('grand',8,cut('g1','a',2,30,3),cut('g2','b',6,50,2))
        self.raw=document(self.root,self.child,self.grand)

    def test_exact_boundaries_gaps_absolute_offsets_and_instance_paths(self):
        graph=ns.parse_json(json.dumps(self.raw).encode(),self.media)
        self.assertEqual(ns.resolve(graph),(
            ns.Leaf('a',0,10,4,('intro',)),
            ns.Leaf('b',5,8,3,('left','base')),
            ns.Leaf('a',9,31,2,('left','inner','g1')),
            ns.Leaf('b',12,50,1,('left','inner','g2')),
            ns.Leaf('b',21,7,4,('right','base')),
            ns.Leaf('a',26,31,2,('right','inner','g1')),
            ns.Leaf('b',29,50,1,('right','inner','g2')),
        ))
        self.assertEqual(ns.resolve(graph,10,21),(
            ns.Leaf('a',10,32,1,('left','inner','g1')),
            ns.Leaf('b',12,50,1,('left','inner','g2')),
        ))
        self.assertEqual(ns.resolve(graph,13,21),())
        for a,b in ((-1,5),(1,1),(None,5),(0,41),(True,5),(40,None)):
            with self.subTest(a=a,b=b),self.assertRaises(ValueError):ns.resolve(graph,a,b)

    def test_shared_child_edit_updates_both_instances_without_touching_parent_or_original(self):
        graph=ns.parse(self.raw,self.media)
        before=graph.document()
        revised=ns.replace_child(graph,lane('grand',8,cut('g1','b',2,80,3),cut('g2','b',6,50,2)),
                                 graph.revision,self.media)
        self.assertEqual(revised.nodes['root'],graph.nodes['root'])
        self.assertNotEqual(revised.revision,graph.revision)
        changed=[s for s in ns.resolve(revised) if s.instance_path[-1]=='g1']
        self.assertEqual([(s.asset_id,s.start_frame,s.source_frame) for s in changed],[('b',9,81),('b',26,81)])
        with self.assertRaisesRegex(ValueError,ns.STALE):
            ns.replace_child(revised,self.grand,graph.revision,self.media)
        with self.assertRaisesRegex(ValueError,ns.BOUNDS):
            ns.replace_child(graph,lane('child',8,cut('new','a',0,0,8)),graph.revision,self.media)
        with self.assertRaisesRegex(ValueError,ns.LINK):
            ns.replace_child(graph,self.root,graph.revision,self.media)
        self.assertEqual(graph.document(),before)
        self.raw['nodes'][0]['items'][1]['sourceFrame']=0
        candidate=graph.document();candidate['nodes'][2]['items'][1]['sequenceId']='different-child'
        self.assertEqual(graph.document(),before)
        with self.assertRaises(TypeError):graph.nodes['other']=graph.nodes['root']
        with self.assertRaises(FrozenInstanceError):graph.nodes['root'].duration=1

    def test_parser_fails_closed_on_cycles_unknown_refs_and_external_data(self):
        docs=(
            document(lane('root',8,link('self','root',0,0,8))),
            document(lane('root',8,link('child','child',0,0,8)),lane('child',8,link('loop','root',0,0,8))),
            document(lane('root',8,link('bad','absent',0,0,8))),
            document(lane('root',8),lane('detached',8)),
            document(lane('root',8,cut('bad','../data',0,0,8))),
            document(lane('root',8,{**cut('a','a',0,0,8),'path':'/local/media.png'})),
            document(lane('root',8,cut('x','a',0,193,8))),
            document(lane('root',8,cut('repeat','a',0,0,3),cut('repeat','b',4,0,3))),
            document(lane('root',8,cut('a','a',0,0,4),cut('b','b',3,0,4))),
            document(lane('root',8,cut('a','a',True,0,3))),
        )
        for raw in docs:
            with self.subTest(raw=raw),self.assertRaises(ValueError):ns.parse(raw,self.media)
        for raw in (b'{"version":1,"version":2}',b'{"number":NaN}',b'['*4000+b']'*4000,b'\xff',b' '* (ns.MAX_BYTES+1)):
            with self.subTest(n=len(raw)),self.assertRaises(ValueError):ns.parse_json(raw,self.media)

    def test_depth_and_shared_expansion_have_hard_limits(self):
        too_deep=[lane('root',1,link('l','a',0,0,1)),
                  lane('a',1,link('l','b',0,0,1)),lane('b',1,link('l','c',0,0,1)),
                  lane('c',1,link('l','d',0,0,1)),lane('d',1,cut('media','a',0,0,1))]
        with self.assertRaisesRegex(ValueError,ns.LIMIT):ns.parse(document(*too_deep),self.media)
        def fan(id_,child,step):
            return lane(id_,6*step,*(link('l'+str(i),child,i*step,0,step) for i in range(6)))
        shared=document(fan('root','s1',36),fan('s1','s2',6),fan('s2','leaf',1),lane('leaf',1,cut('media','a',0,0,1)))
        with self.assertRaisesRegex(ValueError,ns.LIMIT):ns.parse(shared,self.media)

    def test_flattened_projection_matches_per_frame_reference(self):
        # Independently calculate per-frame addresses using direct lookup,
        # not the resolver's intersection arithmetic.
        rng=random.Random(1843)
        for _ in range(60):
            child=lane('child',15,cut('c1','a',1,rng.randrange(30),5),cut('c2','b',8,rng.randrange(30),4))
            root=lane('root',30,link('u','child',2,rng.randrange(8),7),link('v','child',15,rng.randrange(8),7))
            doc=document(root,child)
            g=ns.parse(doc,self.media)
            first,last=sorted(rng.sample(range(31),2))
            resolved={}
            for leaf in ns.resolve(g,first,last):
                for offset in range(leaf.length_frames):
                    t=leaf.start_frame+offset
                    self.assertNotIn(t,resolved)
                    resolved[t]=(leaf.asset_id,leaf.source_frame+offset,leaf.instance_path)
            reference={}
            for t in range(first,last):
                p=next((item for item in root['items'] if item['startFrame']<=t<item['startFrame']+item['lengthFrames']),None)
                if p is None:continue
                local=p['sourceFrame']+t-p['startFrame']
                q=next((item for item in child['items'] if item['startFrame']<=local<item['startFrame']+item['lengthFrames']),None)
                if q is None:continue
                reference[t]=(q['assetId'],q['sourceFrame']+local-q['startFrame'],(p['id'],q['id']))
            self.assertEqual(resolved,reference)

    def test_reordering_nonoverlapping_items_has_same_revision(self):
        g=ns.parse(self.raw,self.media)
        rev=copy.deepcopy(self.raw);rev['nodes'].reverse()
        for node in rev['nodes']:node['items'].reverse()
        self.assertEqual(ns.parse(rev,self.media).revision,g.revision)
