"""Fixed opt-in subprocess proof of linked A/V comparison, XML only.

No host, external package, media, network or live app; exact synthetic data,
CLI and local Python. Source-only until explicitly run.
"""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

from qa.test_premiere_xml_linked_roundtrip import author,edited,PRIVATE,SOURCE_NAMES

ROOT=Path(__file__).resolve().parents[1]
PY='/opt/homebrew/bin/python3'
MODE='CUT_STUDIO_QA_PREMIERE_LINKED_XML_CLI'
MAX_OUTPUT=4096
ERROR_PREFIX='Metadata comparison unavailable, invalid or outside the supported '
COMPARISONS=('sequenceFormatMatches','sequenceDurationMatches','projectWrapperLabelMatches','trackLayoutMatches',
    'pictureCutTimingMatches','audioCutTimingMatches','pictureSourceAssignmentsMatch',
    'audioSourceAssignmentsMatch','linkedPairTimingMatches','sourceMetadataMatches','pointMarkersMatch')
NAMES=('before.xml','rewritten.xml','changed.xml','invalid.xml')


def need(ok):
    if not ok:raise ValueError('FIXED_LINKED_XML_CLI_WITNESS_REFUSED')


def fixture_bytes():
    base=author()
    def rewrite(root):
        root.set('version','4')
        for c in root.iter('clipitem'):c.set('id','cli-'+c.get('id'))
        for l in root.iter('linkclipref'):l.text='cli-'+l.text
        for f in root.iter('file'):f.set('id','cli-'+f.get('id'))
    def changed(root):
        root.find('./sequence/media/audio/track/clipitem/name').text='independent changed label'
    def invalid(root):
        c=root.find('./sequence/media/audio/track/clipitem')
        c.remove(c.findall('link')[0])
    result={k:v.encode() for k,v in zip(NAMES,(base,edited(rewrite,base),edited(changed,base),edited(invalid,base)),strict=True)}
    need(len(set(result.values()))==4 and all(0<len(b)<=64*1024 for b in result.values()))
    return result


def expected(*,changed=False):
    need(type(changed) is bool)
    checks={k:True for k in COMPARISONS}
    if changed:checks['audioSourceAssignmentsMatch']=False
    return {'kind':'premiere_xml_linked_av_metadata_comparison',
            'scope':'single_track_reciprocal_linked_av_integer_fps_ndf',
            'beforeLinkedPairs':3,'afterLinkedPairs':3,**checks,
            'reciprocalLinkGraphVerified':True,'allComparedMetadataMatches':not changed,
            'hostRunVerified':False,'actualRenderParityVerified':False,'mediaOpened':False,
            'pathsReturned':False,'projectModified':False}


def command(owned,variant):
    need(owned.is_absolute() and owned.parent==Path('/private/tmp') and
         owned.name.startswith('cut-premiere-linked-cli-'))
    fixed={'same':('rewritten.xml',True),'changed':('changed.xml',True),
           'invalid':('invalid.xml',True),'ordinary':('rewritten.xml',False),
           'symlink':('link.xml',True)}
    need(type(variant) is str and variant in fixed)
    target,linked=fixed[variant]
    return [PY,'-I','-B',str(ROOT/'qa/premiere_xml_comparison.py'),
            *(['--linked-av'] if linked else []),str(owned/'before.xml'),str(owned/target)]


def unique(items):
    result={}
    for k,v in items:
        need(k not in result);result[k]=v
    return result


def verify_output(job,variant,owned):
    need(type(job.stdout) is bytes and type(job.stderr) is bytes and
         max(len(job.stdout),len(job.stderr))<=MAX_OUTPUT)
    for text in (str(owned),str(ROOT),PRIVATE,*SOURCE_NAMES.values(),'private sequence','private cue',
                 'independent changed label'):
        need(text.encode() not in job.stdout and text.encode() not in job.stderr)
    if variant in ('same','changed'):
        changed=variant=='changed'
        need(job.returncode==(1 if changed else 0) and job.stderr==b'')
        value=json.loads(job.stdout,object_pairs_hook=unique)
        target=expected(changed=changed)
        need(type(value) is dict and value.keys()==target.keys() and
             all(type(value[k]) is type(v) and value[k]==v for k,v in target.items()))
    else:
        scope='picture-only' if variant=='ordinary' else 'linked A/V'
        need(job.returncode==2 and job.stdout==b'' and
             job.stderr==(ERROR_PREFIX+scope+' XML scope.\n').encode())


def private_root(path):
    s=path.stat(follow_symlinks=False)
    need(path==path.resolve(strict=True) and s.st_uid==os.geteuid() and stat.S_ISDIR(s.st_mode)
         and stat.S_IMODE(s.st_mode)==0o700)
    return s.st_dev,s.st_ino,s.st_uid


def check_files(owned,identity,fixtures):
    need(private_root(owned)==identity and {p.name for p in owned.iterdir()}==set(fixtures))
    for name,data in fixtures.items():
        p=owned/name;s=p.stat(follow_symlinks=False)
        need(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.geteuid()
             and stat.S_IMODE(s.st_mode)==0o600 and s.st_size==len(data) and p.read_bytes()==data)


def run(owned):
    identity=private_root(owned);fixtures=fixture_bytes()
    need(not list(owned.iterdir()))
    for name,data in fixtures.items():
        fd=os.open(owned/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'wb') as out:out.write(data)
    check_files(owned,identity,fixtures)
    env={'PATH':'/usr/bin:/bin','LC_ALL':'C','HOME':str(owned),'TMPDIR':str(owned)}
    for variant in ('same','changed','invalid','ordinary','symlink'):
        link=owned/'link.xml'
        if variant=='symlink':link.symlink_to('rewritten.xml')
        try:
            job=subprocess.run(command(owned,variant),cwd=owned,env=env,
                stdin=subprocess.DEVNULL,capture_output=True,timeout=5)
            verify_output(job,variant,owned)
        finally:
            if variant=='symlink':
                need(link.is_symlink() and os.readlink(link)=='rewritten.xml')
                link.unlink()
        check_files(owned,identity,fixtures)
    return {'independentFixtureFiles':4,'cliSubprocesses':5,'matchExitVerified':True,'mismatchExitVerified':True,
            'invalidRefused':True,'ordinaryModeRefused':True,'symlinkRefused':True,
            'fixtureBytesUnchanged':True,'privateLabelsAndPathsAbsent':True,
            'mediaOpened':False,'hostRunVerified':False,'actualRenderParityVerified':False,'mcpVerified':False}


def main():
    if (sys.argv[1:] or os.environ.get(MODE)!='1' or sys.platform!='darwin' or os.uname().machine!='arm64'):
        raise SystemExit('Explicit fixed linked A/V CLI witness opt-in required.')
    need(ROOT.parent==Path('/private/tmp') and ROOT.stat().st_uid==os.geteuid() and
         Path(sys.executable).resolve(strict=True)==Path(PY).resolve(strict=True) and sys.version_info[:3]==(3,13,3))
    for name in ('qa/premiere_xml_comparison.py','premiere_xml_roundtrip.py','premiere_xml_linked_roundtrip.py',
                 'qa/test_premiere_xml_linked_roundtrip.py'):
        p=ROOT/name;s=p.stat(follow_symlinks=False)
        need(p==p.resolve(strict=True) and stat.S_ISREG(s.st_mode) and s.st_nlink==1 and
             s.st_uid==os.geteuid() and not s.st_mode&0o022)
    old=os.umask(0o077)
    try:
        try:
            with tempfile.TemporaryDirectory(prefix='cut-premiere-linked-cli-',dir='/private/tmp') as d:
                result=run(Path(d))
        except (ValueError,TypeError,OSError,subprocess.SubprocessError):
            raise SystemExit('Fixed linked A/V CLI witness refused.') from None
        print(json.dumps(result,sort_keys=True))
    finally:os.umask(old)


if __name__=='__main__':main()
