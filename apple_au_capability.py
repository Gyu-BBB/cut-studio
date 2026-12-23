"""Static preflight of only the app-owned fixed native Apple AU workers."""
import os
import apple_au_preflight
import apple_au_seatbelt
import apple_eq_local

MODES={'eq':('nbeq',False),'highpass':('hpas',True),'dynamics':('dcmp','dynamics')}


def report(effect):
    if type(effect) is not str or effect not in MODES:raise ValueError('Unknown fixed Apple effect')
    subtype,helper=MODES[effect]
    try:
        os.lstat(apple_eq_local.helper_profile(helper)[1])
    except FileNotFoundError:
        registration='missing'
    except OSError:
        registration='rejected'
    else:
        try:apple_eq_local.checked_worker(helper)
        except ValueError:registration='rejected'
        else:registration='verified'
    try: isolation='legacy-required' if apple_au_seatbelt.required() else 'process-only'
    except ValueError:isolation='invalid'
    prerequisites=apple_au_seatbelt.available()
    available=registration=='verified' and (isolation=='process-only' or isolation=='legacy-required' and prerequisites)
    declaration=next((row for row in apple_au_preflight.inspect()['units'] if row['subtype']==subtype),{})
    return {'effect':effect,'subtype':subtype,'manufacturer':'appl',
            'systemManifestVersion':declaration.get('manifestVersion'),
            'registration':registration,'isolationPolicy':isolation,
            'legacySandboxPrerequisitesPresent':prerequisites,'available':available,
            'workerExecuted':False,'sandboxEnforcementVerified':False,'thirdPartyHosting':False}


def eligible_source(asset):
    """Parity with native picker, metadata eligibility only; not proof of media."""
    if type(asset) is not dict or asset.get('type')!='audio' or any(asset.get(k) is not None for k in ('appleEq','appleHighpass','appleDynamics')):
        return False
    pcm=asset.get('appleEqPcmSource')
    if pcm is None:
        aaf=asset.get('aafPcmSource')
        pcm={'bits':16,'frames':aaf.get('samples') if type(aaf) is dict else None}
    meta=asset.get('sourceMetadata')
    audio=meta.get('audio') if type(meta) is dict else None
    if type(pcm) is not dict or type(audio) is not list or not audio or type(audio[0]) is not dict:return False
    bits,frames=pcm.get('bits'),pcm.get('frames')
    return (type(bits) in (int,float) and bits in (16,24) and type(frames) in (int,float) and 0<frames<=480000 and frames==int(frames)
            and audio[0].get('channels')==2)
