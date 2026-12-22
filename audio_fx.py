"""Bounded per-clip EQ, compressor, hard peak limiting and voice cleanup for Cut Studio."""
from __future__ import annotations
import math

DEFAULT_FREQUENCIES = (120, 1000, 5600)

def _obj(value):
    return value if isinstance(value,dict) else {}

def _bounded(value, default, lo, hi):
    if isinstance(value,bool):
        return default
    try:
        val=float(value)
    except (TypeError,ValueError,OverflowError):
        return default
    return round(max(lo,min(hi,val)), 5) if math.isfinite(val) else default

def normalize(value):
    params = _obj(value)
    eq = _obj(params.get('eq')); entries=eq.get('bands')
    entries=entries if isinstance(entries,list) else []
    bands=[]
    for index, def_frequency in enumerate(DEFAULT_FREQUENCIES):
        e = _obj(entries[index] if index < len(entries) else None)
        bands.append({'frequency':_bounded(e.get('frequency'),def_frequency,30,16000),
                      'q':_bounded(e.get('q'),1,.2,10),
                      'gain':_bounded(e.get('gain'),0,-18,18)})
    comp=_obj(params.get('compressor'));lim=_obj(params.get('limiter'))
    hum=_obj(params.get('dehum'));ess=_obj(params.get('deesser'));noise=_obj(params.get('noiseReduction'))
    return {'eq':{'enabled':eq.get('enabled') is True,'bands':bands},
            'compressor':{'enabled':comp.get('enabled') is True,
                          'threshold':_bounded(comp.get('threshold'),-18,-48,0),
                          'ratio':_bounded(comp.get('ratio'),3,1,20),
                          'attack':_bounded(comp.get('attack'),12,1,100),
                          'release':_bounded(comp.get('release'),130,20,1000)},
            'limiter':{'enabled':lim.get('enabled') is True,
                       'ceiling':_bounded(lim.get('ceiling'),-1,-18,0)},
            'noiseReduction':{'enabled':noise.get('enabled') is True,
                              'threshold':_bounded(noise.get('threshold'),-36,-55,-20),
                              'depth':_bounded(noise.get('depth'),12,3,24)},
            'dehum':{'enabled':hum.get('enabled') is True,
                     'frequency':60 if hum.get('frequency')==60 and type(hum.get('frequency')) in (int,float) else 50},
            'deesser':{'enabled':ess.get('enabled') is True,
                       'frequency':_bounded(ess.get('frequency'),6500,4500,9500),
                       'threshold':_bounded(ess.get('threshold'),-20,-36,-8),
                       'depth':_bounded(ess.get('depth'),8,1,15)}}

def filter_suffix(raw):
    """Build graph nodes from numeric allowlists only. Empty input is a bit-for-bit bypass."""
    p=normalize(raw); eq=p['eq']; comp=p['compressor']; lim=p['limiter']
    stages=[]
    hum=p['dehum'];ess=p['deesser']
    if hum['enabled']:
        stages.append(f"bandreject=f={hum['frequency']}:t=q:w=12:precision=f64")
    if ess['enabled']:
        # Audio pipeline is fixed at 48 kHz before this stage. Convert the UI dB
        # values to the detector amplitude and maximum gain ratio used by FFmpeg.
        level=10**(ess['threshold']/20)
        limit=10**(ess['depth']/20)
        center=ess['frequency']
        stages.append(f"adynamicequalizer=mode=cutabove:dfrequency={center:.5f}:dqfactor=1.5:"
                      f"tfrequency={center:.5f}:tqfactor=1.5:threshold={level:.8f}:"
                      f"attack=4:release=70:ratio=4:range={limit:.8f}:auto=off")
    noise=p['noiseReduction']
    if noise['enabled']:
        threshold=10**(noise['threshold']/20)
        minimum=10**(-noise['depth']/20)
        stages.append(f"agate=mode=downward:threshold={threshold:.8f}:range={minimum:.8f}:"
                      "ratio=2:attack=8:release=100:knee=2:detection=rms:link=maximum")
    if eq['enabled']:
        for band in eq['bands']:
            if band['gain']:
                stages.append(f"equalizer=f={band['frequency']:.5f}:t=q:w={band['q']:.5f}:g={band['gain']:.5f}")
    if comp['enabled'] and comp['ratio']>1:
        threshold=max(.00098,10**(comp['threshold']/20))
        stages.append(f"acompressor=threshold={threshold:.8f}:ratio={comp['ratio']:.5f}:attack={comp['attack']:.5f}:release={comp['release']:.5f}:makeup=1:knee=2.828427:detection=peak:link=maximum")
    if lim['enabled']:
        threshold=10**(lim['ceiling']/20)
        stages.append(f"asoftclip=type=hard:threshold={threshold:.8f}:output=1:oversample=1")
    return ''.join(','+name for name in stages)
