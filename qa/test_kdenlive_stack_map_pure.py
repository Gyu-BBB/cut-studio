"""Round trip and loss report of the documented Kdenlive effect stack mapping."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import audio_fx
import kdenlive_stack_map as km

def group(*effects,kind='video',name='QA'):
    body=''.join(f'<effect id="{ident}">'+''.join(f'<property name="{key}">{value}</property>' for key,value in props.items())+'</effect>' for ident,props in effects)
    return f'<effectgroup id="{name}" parentIn="42"{" type=" + chr(34) + "customAudio" + chr(34) if kind=="audio" else ""}><description>x</description>{body}</effectgroup>'

ROUTE={f'av.{t}{s}':'0' for t in 'rgb' for s in 'rgb'}
SWAP={**ROUTE,'av.rb':'1','av.gg':'1','av.br':'1'}
GATE={'av.threshold':'0.0158489319246','av.range':'0.25118864315','av.ratio':'2','av.attack':'8','av.release':'100','av.knee':'2','av.detection':'1','av.link':'1'}
PRESS={'av.threshold':'0.125892541179','av.ratio':'4','av.attack':'10','av.release':'200','av.knee':'2.828427','av.detection':'0','av.link':'1','av.makeup':'1'}
VIDEO=[
    ('order',[('avfilter.hflip',{}),('avfilter.colorchannelmixer',SWAP),('avfilter.vflip',{})],['mirrorHorizontal','rgbChannelRoute','mirrorVertical']),
    ('blur',[('avfilter.gblur',{'av.sigma':'6.5','av.sigmaV':'0','av.steps':'3','av.planes':'15'})],['gaussianBlur']),
    ('two blurs with their own values',[('avfilter.gblur',{'av.sigma':'2','av.sigmaV':'9','av.steps':'3'}),('greyscale',{}),('avfilter.gblur',{'av.sigma':'12','av.sigmaV':'1.5','av.steps':'3'})],['gaussianBlur','photoGray','gaussianBlur']),
    ('lens',[('avfilter.lenscorrection',{'av.k1':'-0.17','av.k2':'0','av.cx':'0.5','av.cy':'0.5','av.i':'0','av.fc':'black@0'})],['lensWarp']),
    ('disabled threshold',[('threshold',{'midpoint':'0=90','use_alpha':'0','invert':'1','disable':'1'}),('avfilter.vflip',{'kdenlive:collapsed':'1'})],['binaryThreshold','mirrorVertical']),
]
AUDIO=[
    ('hum and volume',[('avfilter.bandreject',{'av.frequency':'60','av.width_type':'q','av.width':'12'}),('volume',{'level':'0=-6.25'})],('dehum',)),
    ('gate',[('avfilter.agate',GATE)],('noiseReduction',)),
    ('three bands',[('avfilter.equalizer',{'av.f':'90','av.t':'q','av.w':'0.7','av.g':'-4.5'}),('avfilter.equalizer',{'av.f':'1200','av.w':'2','av.g':'3'}),('avfilter.equalizer',{'av.f':'8000','av.w':'1','av.g':'6'})],('eq',)),
    ('compressor',[('avfilter.acompressor',PRESS)],('compressor',)),
    ('chain',[('avfilter.bandreject',{'av.frequency':'50','av.width':'12'}),('avfilter.agate',GATE),('avfilter.equalizer',{'av.f':'300','av.w':'1.5','av.g':'2'}),('avfilter.acompressor',{**PRESS,'disable':'1'})],('dehum','noiseReduction','eq','compressor')),
]
for name,rows,kinds in VIDEO:
    first=km.read(group(*rows))
    assert [fx['type'] for fx in first['effects']]==kinds and not first['lost'] and not first['changed'],(name,first)
    again=km.read(km.write('QA','video',first['effects']))
    assert again['effects']==first['effects'] and not again['lost'],(name,again)
    assert km.write('QA','video',again['effects'])==km.write('QA','video',first['effects'])
for name,rows,units in AUDIO:
    first=km.read(group(*rows,kind='audio'))
    assert first['kind']=='audio' and not first['lost'] and not first['changed'],(name,first)
    touched=tuple(unit for unit,value in first['audioFX'].items() if value!=audio_fx.normalize({})[unit])
    assert set(touched)==set(units),(name,touched)
    again=km.read(km.write('QA','audio',audio=first['audioFX'],volume=first['volume']))
    assert again['audioFX']==first['audioFX'] and not again['lost'],(name,again,first)
    assert (first['volume'] is None)==(again['volume'] is None) and (first['volume'] is None or abs(first['volume']-again['volume'])<1e-8)
assert km.read(group(*VIDEO[1][1]))['effects']==[{'type':'gaussianBlur','enabled':True,'x':6.5,'y':0}]
assert km.read(group(*AUDIO[0][1],kind='audio'))['audioFX']['dehum']=={'enabled':True,'frequency':60}
assert km.read(group(*AUDIO[1][1],kind='audio'))['audioFX']['noiseReduction']=={'enabled':True,'threshold':-36,'depth':12}

# What is lost is named before anything is applied or saved.
mixed=km.read(group(('avfilter.hflip',{}),('frei0r.glow',{'Blur':'0.5'}),('avfilter.gblur',{'av.sigma':'0=2;25=9'}),('avfilter.gblur',{'av.sigma':'3','av.steps':'1'}),('avfilter.gblur',{'av.sigma':'99'})))
assert [row['index'] for row in mixed['lost']]==[1,2,4] and [fx['type'] for fx in mixed['effects']]==['mirrorHorizontal','gaussianBlur']
assert mixed['effects'][1]=={'type':'gaussianBlur','enabled':True,'x':3,'y':3} and mixed['changed']==[{'index':3,'id':'avfilter.gblur','reason':'av.steps 1 → 3'}]
late=km.read(group(('avfilter.acompressor',PRESS),('avfilter.equalizer',{'av.f':'300','av.g':'2'}),kind='audio'))
assert [row['id'] for row in late['lost']]==['avfilter.equalizer']
effects=[{'type':'mirrorHorizontal','enabled':True},{'type':'chromaKey','enabled':True},{'type':'gaussianBlur','enabled':True,'x':1,'y':1,'keys':{'x':[]}}]
assert [row['ok'] for row in km.plan('video',effects)]==[True,False,False]
for call in (lambda:km.write('QA','video',effects),lambda:km.write('QA','video',effects[1:2],allow_loss=True),lambda:km.write('','video',effects[:1]),
             lambda:km.read('<!DOCTYPE x><effectgroup id="a"/>'),lambda:km.read('<effectgroup id="a"/>'),lambda:km.read('x'*(km.MAX_XML+1)),
             lambda:km.read(group(('avfilter.hflip',{})).replace('effectgroup','kdenliveclip'))):
    try:call()
    except ValueError:pass
    else:raise AssertionError('accepted')
assert 'avfilter.hflip' in km.write('QA','video',effects,allow_loss=True)
assert [row['ok'] for row in km.plan('audio',audio=audio_fx.normalize({'limiter':{'enabled':True},'deesser':{'enabled':True}}),volume=3)]==[False,False,False]
assert {row['kdenlive'] for row in km.documentation()}==set(km.SERVICES)
print('PASS kdenlive stack map: 10 round trips, loss and change reports')
