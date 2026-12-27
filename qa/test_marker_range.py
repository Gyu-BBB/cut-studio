"""Prepared native planner regression, no native render/runtime."""
import copy,json,unittest
import marker_range as m

def request(fps=25):
    return {'projectId':'project','version':1,'fps':fps,
        'markers':[{'id':'c','time':20/fps},{'id':'a','time':3/fps},{'id':'b','time':9/fps}],
        'clips':[{'id':'clip','trackId':'track','start':0,'duration':20/fps,'matteTrack':None}],
        'range':{},'startId':'a','endId':'b'}

class MarkerRange(unittest.TestCase):
    def test_exact_pair_and_no_mutation(self):
        for fps in (24,25,30,50,60):
            x=request(fps);before=copy.deepcopy(x)
            out=m.plan(x)
            self.assertEqual(out,{'projectId':'project','fps':fps,'startId':'a','endId':'b','startFrame':3,'endFrameExclusive':9,'timelineEndFrame':20,'changed':True})
            self.assertEqual(x,before)
            x['range']={'in':3/fps,'out':9/fps};self.assertFalse(m.plan(x)['changed'])
            x['range']={'in':3/fps};self.assertTrue(m.plan(x)['changed'])
            x['startId']='b';x['endId']='c';self.assertEqual(m.plan(x)['endFrameExclusive'],20)
    def test_matte_exclusion_and_refusals(self):
        x=request();x['clips'][0]['duration']=15/25
        x['clips'][0]['matteTrack']='matte'
        x['clips'].append({'id':'matteClip','trackId':'matte','start':0,'duration':40/25,'matteTrack':None})
        self.assertEqual(m.plan(x)['timelineEndFrame'],15)
        for kind in ('notAdjacent','reverse','duplicateTime','duplicateId','timeline','offGrid','badVersion','badRange','badClip','badEnd','badId'):
            y=request()
            if kind=='notAdjacent':y['endId']='c'
            if kind=='reverse':y['startId'],y['endId']='b','a'
            if kind=='duplicateTime':y['markers'].append({'id':'d','time':3/25})
            if kind=='duplicateId':y['markers'].append({'id':'a','time':1/25})
            if kind=='timeline':y['clips'][0]['duration']=8/25
            if kind=='offGrid':y['markers'][1]['time']=.123
            if kind=='badVersion':y['version']=2
            if kind=='badRange':y['range']={'in':False}
            if kind=='badClip':y['clips'][0]['duration']=0
            if kind=='badEnd':y['endId']='missing'
            if kind=='badId':y['startId']='a\n'
            with self.assertRaises(ValueError,msg=kind):m.plan(y)
        for raw in (b'{"x":1,"x":2}',b'{"x":NaN}',b'x'*(m.MAX_BODY+1)):
            with self.assertRaises(ValueError):m.decode(raw)
if __name__=='__main__':unittest.main()
