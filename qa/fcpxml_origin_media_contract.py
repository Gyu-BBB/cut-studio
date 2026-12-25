"""Non-executable fixed source/probe receipt contract for native FCPXML QA.

No filesystem, process, network, media creation or runtime import. This
validates only supplied independently approved receipt *data*. It cannot
establish that a probe or source generation actually occurred.
"""
import hashlib
import json
import re

FORMAT='cut-studio.fcpxml-origin-media-contract-v1'
# Prior authorized copied-runtime manifest/receipt used for synthetic
# Kdenlive preparation. These bind context, not approval for this new media.
PLAN='919e00124830bd6055bbc80a62c441d6ae5c47e3ed5bc4bbbf662f36d1b9419c'
RUNTIME='9a72f389b865f0138504d865caf23c0e04921363d1203f9e52a9a89f74cc7be4'
NAMES=('Origin Picture.mp4','Origin Sound.wav')
CAP=64*1024
VIDEO={'codec':'h264','width':1280,'height':720,'fps':25,'timeBase':'1/25000',
       'durationTicks':100000,'frames':100,'pixelFormat':'yuv420p',
       'fieldOrder':'progressive','aspect':'1:1','color':'bt709'}
AUDIO={'codec':'pcm_s16le','sampleRate':48000,'channels':2,
       'timeBase':'1/48000','durationTicks':48000,'bytesPerSampleFrame':4}


def need(ok):
    if not ok:
        raise ValueError('FCPXML fixed source receipt refused')


def sha(value):
    return isinstance(value,str) and re.fullmatch(r'[0-9a-f]{64}',value) is not None


def unique(pairs):
    result={}
    for k,v in pairs:
        need(k not in result)
        result[k]=v
    return result


def strict_equal(left,right):
    if type(left) is not type(right):return False
    if type(right) is dict:
        return left.keys()==right.keys() and all(strict_equal(left[k],v) for k,v in right.items())
    if type(right) is list:
        return len(left)==len(right) and all(strict_equal(a,b) for a,b in zip(left,right))
    return left==right


def receipt(body, *, approved_receipt_sha, approved_tool_sha, approved_source_sha, approved_probe_sha):
    """Check bytes/digests supplied by an independent future approved actor.

    Never derive 'approved' hashes from the receipt being checked. Callers
    must independently pin exact runtime executable, source and raw probe
    report bytes. This pure function has no authority to consume files.
    """
    need(type(body) is bytes and 0<len(body)<=CAP)
    need(sha(approved_receipt_sha) and hashlib.sha256(body).hexdigest()==approved_receipt_sha)
    need(sha(approved_tool_sha))
    for pins in (approved_source_sha,approved_probe_sha):
        need(type(pins) is dict and set(pins)==set(NAMES) and all(sha(s) for s in pins.values()))
    try:r=json.loads(body.decode('utf-8'),object_pairs_hook=unique)
    except (UnicodeError,ValueError,TypeError,RecursionError) as exc:raise ValueError('FCPXML fixed source receipt refused') from exc
    need(type(r) is dict and set(r)=={'format','runtimePlanSha256','runtimeReceiptSha256','ffprobeSha256','sources'})
    need((r['format'],r['runtimePlanSha256'],r['runtimeReceiptSha256'],r['ffprobeSha256'])==(FORMAT,PLAN,RUNTIME,approved_tool_sha))
    rows=r['sources'];need(type(rows) is dict and set(rows)==set(NAMES))
    for index,name in enumerate(NAMES):
        row=rows[name]
        need(type(row) is dict and set(row)=={'sourceSha256','probeSha256','stream','spans'})
        need(row['sourceSha256']==approved_source_sha[name] and row['probeSha256']==approved_probe_sha[name])
        need(strict_equal(row['stream'],VIDEO if index==0 else AUDIO))
        spans=row['spans'];need(type(spans) is list)
        if index==0:
            # CFR display order, one exact PTS interval per independently
            # inspected frame. No nominal-rate-only acceptance.
            need(strict_equal(spans,[[i*1000,1000] for i in range(100)]))
        else:
            # Audio may have different packet sizes; exact continuous sample
            # position+duration+PCM byte count, no guessed packetization.
            need(1<=len(spans)<=2048)
            cursor=0
            for item in spans:
                need(type(item) is list and len(item)==3 and all(type(x) is int for x in item))
                pts,duration,size=item
                need(pts==cursor and 0<duration<=48000-cursor and size==4*duration)
                cursor+=duration
            need(cursor==48000)
    return {'contractValid':True,'videoFrames':100,'audioSamples':48000,
            'actualSourceVerified':False,'actualProbeVerified':False,'nativeHttpVerified':False}
