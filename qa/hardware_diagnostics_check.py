"""Pure fit and observation checks with no user projects."""
from unittest.mock import patch
import hardware_diagnostics as hw
from server import EXPORT_PROFILES

assert hw.parse_build('unexpected output\n') is None
assert hw.parse_build('Encoders:\n V....D libx264  H.264\n A..... aac  MPEG\n')=={'libx264'}
assert hw.media_encoder(('-c:v','hevc_videotoolbox','-allow_sw','0'))==('hevc_videotoolbox','videotoolbox-nosw')
assert hw.media_encoder(('-c:v','hevc_videotoolbox','-allow_sw','1'))==('hevc_videotoolbox','videotoolbox')
assert hw.media_encoder(('-c:v','custom'))==(None,'unknown')
with patch.object(hw,'build_encoders',return_value=None):
    result=hw.report('fake-ffmpeg',EXPORT_PROFILES,[])['profiles']
    assert result['hevc']['build']=='unknown' and not result['hevc']['completed']
with patch.object(hw,'build_encoders',return_value={'libx264','prores_ks'}):
    result=hw.report('fake-ffmpeg',EXPORT_PROFILES,[{'renderFormat':'hevc','state':'failed'}])['profiles']
    assert result['hevc']['build']=='not-listed' and result['hevc']['lastState']=='failed'
    assert not result['hevc']['completed']
with patch.object(hw,'build_encoders',return_value={'hevc_videotoolbox'}):
    for state in ('none','queued','rendering','failed','cancelled'):
        j=[] if state=='none' else [{'renderFormat':'hevc','state':state}]
        record=hw.report('fake-ffmpeg',EXPORT_PROFILES,j)['profiles']['hevc']
        assert record['build']=='listed' and record['lastState']==state and not record['completed']
    job={'renderFormat':'hevc','state':'complete','encoderPath':'videotoolbox-nosw','encoderCodec':'hevc_videotoolbox'}
    record=hw.report('fake-ffmpeg',EXPORT_PROFILES,[job,{'renderFormat':'hevc','state':'failed'}])['profiles']['hevc']
    assert record['completed'] and record['lastState']=='failed'
print('PASS encoder table missing/unknown/build presence distinct from completion and failure')
