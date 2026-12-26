"""Exact data-only independent synthetic approved pressure geometry oracle."""
SECRET='SYNTHETIC_CUSTOM_PRESSURE_PRIVATE'
PATH='/private/never-open-custom-pressure/graphic.png'
COLOR='#a17b5c'
FLAG='--approve-brush-pressure'
TOOL='inspect_approved_brush_pressure'
KNOTS=(10,60,90)

def doc():
    # Fixed dabs at 150,200,250,300,350 px with pressures .25,.375,.5,.625,.75.
    # Product interpolation is not used in defining the expected geometry.
    return {'id':'brush-fixture','version':1,'width':1280,'height':720,'fps':30,'name':SECRET,
        'assets':[{'id':'paint','name':SECRET,'path':PATH,'type':'image','width':1280,'height':720,'duration':5,'hasAudio':False}],
        'tracks':[{'id':'v1','type':'visual'}],'clips':[{'id':'still','kind':'image','assetId':'paint','trackId':'v1','start':0,'duration':1,'sourceIn':0,
         'brushDocument':{'version':1,'width':1280,'height':720,'strokes':[{'erase':False,'width':100,'color':COLOR,'points':[[150,150,.25],[350,150,.75]],
            'tip':{'curve':'custom','curvePoints':list(KNOTS),'hardness':1,'texture':'smooth','spacing':.5}}]}}]}

def expected():
    # Quarter-response knots .10,.60,.90. Interpolated responses are
    # .10,.35,.60,.75,.90; radius=50*(.15+.85*response).
    return {'pointCount':2,'dabCount':5,'spacingPx':50.0,'minRadiusPx':11.75,'maxRadiusPx':45.75,
        'boundsPx':[138.25,104.25,395.75,195.75],'minPressure':.25,'maxPressure':.75,
        'widthPx':100.0,'curve':'custom','curvePoints':[10,60,90],'hardness':1.0,'texture':'smooth','spacing':.5,'truncated':False}

def invalid_cases():
    result=[]
    for points in ([60,10,90],[10,60],[10,60,101],[True,60,90]):
        p=doc();p['clips'][0]['brushDocument']['strokes'][0]['tip']['curvePoints']=points
        result.append((p,'BRUSH_PRESSURE_DOCUMENT_INVALID'))
    p=doc();s=p['clips'][0]['brushDocument']['strokes'][0];s['erase']=True
    result.append((p,'BRUSH_PRESSURE_STROKE_UNSUPPORTED'))
    p=doc();p['clips'][0]['brushDocument']['strokes'][0]['tip']['bitmap']={'width':1,'height':1,'alpha':'/w=='}
    result.append((p,'BRUSH_PRESSURE_STROKE_UNSUPPORTED'))
    return result

def legacy_doc():
    p=doc();tip=p['clips'][0]['brushDocument']['strokes'][0]['tip']
    tip['curve']='firm';del tip['curvePoints'];return p

def legacy_expected():
    # At the same fixed dab coordinates the old firm response is p squared.
    g=expected();g.update(minRadiusPx=10.156,maxRadiusPx=31.406,boundsPx=[139.844,118.594,381.406,181.406],curve='firm')
    del g['curvePoints'];return g
