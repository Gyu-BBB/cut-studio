"""Fixed ordinary 48k stereo 24-bit FLAC mix profile and STREAMINFO gate."""
PRESET='flacPcm24'
CODEC=('-vn','-c:a','flac','-sample_fmt','s32','-bits_per_raw_sample','24',
       '-ar','48000','-ac','2','-compression_level','5','-f','flac')
UNAVAILABLE='FLAC 인코더를 확인하지 못해 내보내지 않았어요.'
VERIFY='FLAC 비트 깊이, 채널 또는 샘플 길이가 일치하지 않아 저장하지 않았어요.'
LOUDNESS='FLAC는 편집 믹스를 그대로 저장하므로 별도 음량 정상화를 지원하지 않아요.'


def expected_samples(ticks,fps):
    if type(ticks)is not int or type(fps)is not int or fps not in (24,25,30,50,60) or not 1<=ticks<=1800*fps:
        raise ValueError(VERIFY)
    n,remainder=divmod(ticks*48000,fps)
    if remainder:raise ValueError(VERIFY)
    return n


def verify_streaminfo(header,samples):
    # Independent native FLAC first metadata-block STREAMINFO layout:
    # sample rate 20b, channels-1 3b, bps-1 5b, total samples 36b.
    if type(header)is not bytes or len(header)!=42 or header[:4]!=b'fLaC' or header[4]&0x7f or header[5:8]!=b'\0\0\x22':
        raise ValueError(VERIFY)
    if type(samples)is not int or not 1<=samples<=86400000:raise ValueError(VERIFY)
    packed=int.from_bytes(header[18:26],'big')
    rate=packed>>44;channels=((packed>>41)&7)+1;depth=((packed>>36)&31)+1;count=packed&((1<<36)-1)
    if (rate,channels,depth,count)!=(48000,2,24,samples):raise ValueError(VERIFY)
