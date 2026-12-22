import copy
import json
import unittest
import nested_timeline as nt


def fixture():
    p={'id':'parent-owned','fps':30,'tracks':[{'id':'v','type':'visual'},{'id':'voice','type':'audio'}],
       'assets':[{'id':i,'type':'image'} for i in ('red','green','blue','intro')]+[{'id':'voice','type':'audio'}],
       'clips':[{'id':'intro','trackId':'v','assetId':'intro','kind':'image','start':0,'duration':2/30},
                {'id':'voice','trackId':'voice','assetId':'voice','kind':'audio','start':0,'duration':1}]}
    def item(i,kind,ref,start,duration,source=0):
        return {'id':i,'kind':kind,('assetId' if kind=='media' else 'sequenceId'):ref,
                'startFrame':start,'lengthFrames':duration,'sourceFrame':source}
    d={'version':1,'projectId':'parent-owned','fps':30,'trackId':'v',
       'children':[{'id':'child','durationFrames':8,
                   'items':[item('one','media','red',0,3),item('two','media','green',4,4)]}],
       'instances':[item('left','sequence','child',2,6,2),item('right','sequence','child',10,3,4)]}
    return p,d,{'red','green','blue','intro'}


class NestedTimelineTests(unittest.TestCase):
    def test_parent_trims_existing_audio_and_exact_projection(self):
        p,d,c=fixture()
        canonical=copy.deepcopy(p)
        n=nt.parse(p,d,c)
        self.assertEqual([(i.start_frame,i.source_frame,i.length_frames) for i in n.placements],[(2,2,6),(10,4,3)])
        expected={2:'red',4:'green',5:'green',6:'green',7:'green',10:'green',11:'green',12:'green'}
        transient=nt.project_for_render(p,n,c)
        derived={}
        for clip in transient['clips'][2:]:
            for delta in range(round(clip['duration']*30)):
                derived[round(clip['start']*30)+delta]=clip['assetId']
        self.assertEqual(derived,expected)
        for f in range(16):
            leaf=n.frame(f)
            self.assertEqual(leaf.asset_id if leaf else None,expected.get(f))
        self.assertEqual(transient['clips'][:2],p['clips'])
        transient['clips'][1]['duration']=.05
        self.assertEqual(p,canonical)
        self.assertEqual(n.document(),d)

    def test_reopen_and_child_revision_updates_linked_windows(self):
        p,d,c=fixture()
        before=nt.parse(p,d,c)
        child=copy.deepcopy(d['children'][0]);child['items'][1]['assetId']='blue'
        after=nt.replace_child(p,before,child,before.revision,c)
        reopened=nt.parse(p,json.loads(json.dumps(after.document())),c)
        self.assertEqual(reopened.revision,after.revision)
        self.assertNotEqual(after.revision,before.revision)
        self.assertEqual(after.placements,before.placements)
        for t in (4,7,10,12):
            self.assertEqual(before.frame(t).asset_id,'green')
            self.assertEqual(reopened.frame(t).asset_id,'blue')
        snapshots=[nt.project_for_render(p,g,c)['clips'] for g in (before,reopened)]
        self.assertEqual([c['id'] for c in snapshots[0]],[c['id'] for c in snapshots[1]])
        with self.assertRaisesRegex(ValueError,'바뀌'):
            nt.replace_child(p,reopened,child,before.revision,c)

    def test_fail_closed_on_ownership_bounds_and_conflicts(self):
        for mode in ('wrong-owner','wrong-fps','wrong-track','unowned','unverified','old-id','old-overlap','between-instances'):
            p,d,c=fixture()
            if mode=='wrong-owner':d['projectId']='other'
            if mode=='wrong-fps':d['fps']=25
            if mode=='wrong-track':d['trackId']='voice'
            if mode=='unowned':p['assets'].pop(0)
            if mode=='unverified':c.remove('red')
            if mode=='old-id':d['instances'][0]['id']='intro'
            if mode=='old-overlap':p['clips'][0]['duration']=3/30
            if mode=='between-instances':d['instances'][1]['startFrame']=7
            with self.subTest(mode=mode),self.assertRaises(ValueError):nt.parse(p,d,c)

    def test_render_rechecks_live_timeline_and_refuses_unrepresented_tail(self):
        p,d,c=fixture()
        n=nt.parse(p,d,c)
        p['clips'][0]['duration']=3/30
        with self.assertRaises(ValueError):nt.project_for_render(p,n,c)
        p,d,c=fixture()
        p['clips'].pop()
        d['instances'][-1]['sourceFrame']=0
        d['instances'][-1]['lengthFrames']=4
        n=nt.parse(p,d,c)
        with self.assertRaisesRegex(ValueError,'범위'):nt.project_for_render(p,n,c)


if __name__=='__main__':unittest.main()
