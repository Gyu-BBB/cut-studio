from encode_policy import choose,check_policy,SOFTWARE_HEVC
from server import EXPORT_PROFILES

hevc=EXPORT_PROFILES['hevc'][2]
vt='hevc_videotoolbox'; sw='libx265'
def use(policy,known):
    return choose('hevc',policy,hevc,known)

assert use('auto',{vt,sw}).args==hevc
assert use('preferHardware',{vt,sw}).args==hevc
assert use('off',{vt,sw}).args==SOFTWARE_HEVC
assert use('auto',{sw}).reason=='autoSoftware'
assert use('preferHardware',{sw}).unavailable=='hardwareUnavailable'
assert use('off',{vt}).unavailable=='softwareUnavailable'
assert use('off',None).unavailable=='softwareUnverified'
assert use('auto',None).reason=='unverifiedHardware' and use('auto',None).args==hevc
assert use('auto',set()).unavailable=='noHevcPath'
h264=EXPORT_PROFILES['mp4'][2]
for policy in ('auto','off','preferHardware'):
    assert choose('mp4',policy,h264,{'libx264','h264_videotoolbox'}).args==h264
    assert choose('prores422',policy,EXPORT_PROFILES['prores422'][2],{'prores_ks','prores_videotoolbox'}).public()['path']=='software'
for invalid in ([],{},True,'softwareFallback'):
    try:check_policy(invalid)
    except ValueError:pass
    else:raise AssertionError(invalid)
assert SOFTWARE_HEVC[SOFTWARE_HEVC.index('-tag:v')+1]=='hvc1'
assert hevc[hevc.index('-allow_sw')+1]=='0'
assert '-allow_sw' not in SOFTWARE_HEVC
print('PASS acceleration profile policies and bounds; no silent codec rewrites')
