"""Read generated FFmpeg build configuration, never execute or build it.

A positive header match is a preliminary VideoToolbox/LGPL-oriented candidate,
not an executable capability check, licensing result, or current editor profile.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys

# Upstream n7.1.6 generated config.h and config_components.h contract.
MAX_HEADER=2*1024**2
VERSION='7.1.6'
FORMAT='cut-studio-ffmpeg-arm64-candidate-config-v1'
CONFIGURE_ARGS=(
    '--prefix=/opt/cut-studio-offline-ffmpeg','--arch=aarch64','--target-os=darwin',
    '--cc=/usr/bin/clang','--disable-autodetect','--disable-gpl','--disable-version3',
    '--disable-nonfree','--disable-network','--disable-static','--enable-shared',
    '--disable-ffplay','--disable-doc','--enable-pthreads','--enable-zlib',
    '--enable-videotoolbox','--install-name-dir=@rpath',
    '--extra-ldflags=-Wl,-rpath,@executable_path/../lib',
)
BASE_ON=('ARCH_AARCH64','CONFIG_SHARED','CONFIG_FFMPEG','CONFIG_FFPROBE',
         'CONFIG_VIDEOTOOLBOX','CONFIG_ZLIB','HAVE_PTHREADS')
BASE_OFF=('ARCH_X86_64','CONFIG_STATIC','CONFIG_GPL','CONFIG_GPLV3','CONFIG_NONFREE',
          'CONFIG_LGPLV3','CONFIG_VERSION3','CONFIG_AUTODETECT','CONFIG_NETWORK','CONFIG_FFPLAY',
          'CONFIG_LIBX264','CONFIG_LIBX265','CONFIG_LIBFDK_AAC','CONFIG_FREI0R','CONFIG_LIBVIDSTAB',
          'CONFIG_LIBRUBBERBAND')
COMPONENTS_ON=('H264_VIDEOTOOLBOX_ENCODER','HEVC_VIDEOTOOLBOX_ENCODER','H264_DECODER',
               'HEVC_DECODER','AAC_ENCODER','AAC_DECODER','PRORES_KS_ENCODER','PCM_S24LE_ENCODER',
               'PNG_ENCODER','PNG_DECODER','MOV_DEMUXER','MOV_MUXER','MP4_MUXER','WAV_MUXER',
               'IMAGE2_MUXER','IMAGE2_DEMUXER',
               'FILE_PROTOCOL','PIPE_PROTOCOL','LAVFI_INDEV','SCALE_FILTER','OVERLAY_FILTER')
COMPONENTS_OFF=('LIBX264_ENCODER','LIBX264RGB_ENCODER','LIBX265_ENCODER','LIBFDK_AAC_ENCODER')
# These remain real application migration work even if the proposed build has
# the named hardware encoder. They are not alternatives substituted by this tool.
LEGACY_REQUIREMENTS={
    'launch_mp4_proxy_and_approved_preset':('LIBX264_ENCODER',),
    'fractional_rec709_and_strict_copy':('LIBX264_ENCODER',),
    'software_hevc_hdr10_crop':('LIBX265_ENCODER',),
    'rendered_titles':('DRAWTEXT_FILTER',),
    'pq_hlg_to_sdr':('ZSCALE_FILTER','TONEMAP_FILTER'),
}
DEFINE=re.compile(r'^\s*#\s*define\s+([A-Z][A-Z0-9_]*)(?:\s+(.*))?$')


def read_header(path):
    p=Path(path)
    if not p.is_absolute() or p!=p.resolve(strict=True):
        raise ValueError('canonical generated header required')
    with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW),'rb') as f:
        before=os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0<before.st_size<=MAX_HEADER:
            raise ValueError('bounded regular header required')
        data=f.read(MAX_HEADER+1)
        after=os.fstat(f.fileno())
        if len(data)!=before.st_size or (before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(
                after.st_size,after.st_mtime_ns,after.st_ctime_ns):
            raise ValueError('generated header changed')
    return data.decode('utf-8','strict')


def macros(header,required_guard):
    values={}
    # Literal object-like #defines only; never preprocess/include/evaluate files.
    for line in header.splitlines():
        match=DEFINE.fullmatch(line)
        if not match:continue
        key,value=match.groups()
        if key in values:raise ValueError('duplicate macro in generated header')
        values[key]=(value or '').strip()
    if values.get(required_guard)!='':
        raise ValueError('unexpected generated header guard')
    return values


def inspect(config,components):
    base=macros(config,'FFMPEG_CONFIG_H')
    comp=macros(components,'FFMPEG_CONFIG_COMPONENTS_H')
    def state(key,table):
        value=table.get(key)
        return {'0':False,'1':True}.get(value)
    mismatches=[]
    for keys,want in ((BASE_ON,True),(BASE_OFF,False)):
        for key in keys:
            if state(key,base) is not want:mismatches.append(key)
    for keys,want in ((COMPONENTS_ON,True),(COMPONENTS_OFF,False)):
        for key in keys:
            if state('CONFIG_'+key,comp) is not want:mismatches.append('CONFIG_'+key)
    if base.get('OS_NAME')!='darwin':mismatches.append('OS_NAME')
    if base.get('FFMPEG_LICENSE')!='"LGPL version 2.1 or later"':mismatches.append('FFMPEG_LICENSE')
    # This first-stage minimal candidate intentionally enables no third-party
    # lib* build options. Do not accidentally accept a font/zimg/etc bundle
    # without exact component provenance and additional review.
    external=sorted(key for key,value in base.items() if key.startswith('CONFIG_LIB') and value=='1')
    if external:mismatches.extend(external)
    legacy={group:{key:state('CONFIG_'+key,comp) for key in keys}
            for group,keys in LEGACY_REQUIREMENTS.items()}
    return {'format':FORMAT,'headerContractMatches':not mismatches,
            'mismatchedOrMissingMacros':sorted(set(mismatches)),
            'declaredLegacyCapabilities':legacy,
            'currentLauncherRequiredEncoderListed':legacy['launch_mp4_proxy_and_approved_preset']['LIBX264_ENCODER'],
            'existingRendererMigrationRequired':True,'existingLauncherCompatibilityVerified':False,
            'runtimeExecuted':False,'binaryLinkageVerified':False,'configurationProvenanceVerified':False,
            'independentRuntimeVerified':False,'redistributionRightsVerified':False}


def plan():
    return {'format':FORMAT,'ffmpegVersion':VERSION,
            'sourceUrl':'https://ffmpeg.org/releases/ffmpeg-7.1.6.tar.xz',
            'pgpSignatureUrl':'https://ffmpeg.org/releases/ffmpeg-7.1.6.tar.xz.asc',
            'pqSignatureUrl':'https://ffmpeg.org/releases/ffmpeg-7.1.6.tar.xz.pq.asc',
            'sourceHashRequiredAfterSignatureVerification':True,'configureArgv':list(CONFIGURE_ARGS),
            'buildExecuted':False,'independentRuntimeVerified':False,'redistributionRightsVerified':False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    ops=p.add_subparsers(dest='op',required=True)
    ops.add_parser('plan')
    check=ops.add_parser('check-headers')
    check.add_argument('config_h');check.add_argument('config_components_h')
    args=p.parse_args(argv)
    try:result=plan() if args.op=='plan' else inspect(read_header(args.config_h),read_header(args.config_components_h))
    except (ValueError,OSError,UnicodeError) as exc:
        print(json.dumps({'format':FORMAT,'status':'blocked','reason':str(exc)}));return 1
    print(json.dumps(result,indent=2))
    return 0 if args.op=='plan' or result['headerContractMatches'] else 1

if __name__=='__main__':sys.exit(main())
