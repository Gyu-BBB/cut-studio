"""Data-only declared ARM64 macOS deployment floor, not a runtime test.

All bytes and their independent operator-approved digests are supplied to
this pure module. No inspection subprocess, filesystem or native import.
"""
import hashlib
import json
import re

FORMAT='cut-studio.macos-arm64-deployment-observation-v1'
MAX_MANIFEST=16*1024**2
MAX_REPORT=32*1024**2
MAX_LISTING=256*1024
MAX_ARTIFACTS=20000
ERROR='Unverified macOS deployment target evidence.'


def need(ok):
    if not ok:raise ValueError(ERROR)


def digest(raw):return hashlib.sha256(raw).hexdigest()


def unique(rows):
    result={}
    for k,v in rows:
        need(k not in result)
        result[k]=v
    return result


def read_data(raw,pin,limit):
    need(type(raw) is bytes and 0<len(raw)<=limit and type(pin) is str
         and re.fullmatch(r'[0-9a-f]{64}',pin) is not None and digest(raw)==pin)
    try:return json.loads(raw.decode('utf8'),object_pairs_hook=unique,
                          parse_constant=lambda _:need(False))
    except (UnicodeError,ValueError,TypeError,RecursionError) as exc:raise ValueError(ERROR) from exc


def version(value):
    need(type(value) is str and re.fullmatch(r'(?:[1-9][0-9]?)(?:\.(?:0|[1-9][0-9]?)){1,2}',value) is not None)
    parts=tuple(map(int,value.split('.')))
    need(parts[0]>=10)
    return parts+(0,)*(3-len(parts))


def display(v):return '.'.join(map(str,v))


def minimum(listing):
    """Only exact 64-bit ARM64 otool listing observations supplied by caller.

    Architecture/binary identity must be attested by an independently
    admitted static inspector; the ASCII text is not that attestation.
    """
    need(type(listing) is str and 0<len(listing)<=MAX_LISTING and '\x00' not in listing)
    parts=re.split(r'^Load command ([0-9]+)[ \t]*$',listing,flags=re.M)
    need(len(parts)>=3 and len(parts)%2==1 and parts[0].strip().endswith(':'))
    targets=[]
    for index in range(1,len(parts),2):
        need(parts[index]==str((index-1)//2))
        fragment=parts[index+1]
        def field(key,pattern):
            # Count every occurrence before extracting the one exact value.
            # Otherwise a malformed duplicate is silently ignored by findall.
            lines=[line for line in fragment.splitlines()
                   if re.match(r'[ \t]*'+key+r'(?=[ \t]|$)',line)]
            need(len(lines)==1)
            match=re.fullmatch(r'[ \t]*'+key+r'[ \t]+('+pattern+r')[ \t]*',lines[0])
            need(match is not None)
            return match[1]
        command=field('cmd',r'LC_\w+')
        if command=='LC_BUILD_VERSION':
            platform=field('platform',r'\S+')
            minos=field('minos',r'\S+')
            need(platform in ('MACOS','macos','1'))
            targets.append(version(minos))
        elif command=='LC_VERSION_MIN_MACOSX':
            targets.append(version(field('version',r'\S+')))
        elif command.startswith('LC_VERSION_MIN_'):
            need(False)
    need(len(targets)==1)
    return targets[0]


def review(manifest_raw,manifest_sha,report_raw,report_sha,destination):
    """Project the deployment floor from an independently validated manifest.

    Only its artifact identity/kind and three required entrypoint references
    matter here. Component declarations, system roots and additional entry
    scope are deliberately outside this projection. This cannot replace the
    actual runtime manifest validator or supply execution/inspection authority.
    """
    manifest=read_data(manifest_raw,manifest_sha,MAX_MANIFEST)
    report=read_data(report_raw,report_sha,MAX_REPORT)
    need(type(manifest) is dict and set(manifest)=={'format','files','entries','components','system_roots'}
         and manifest['format']=='cut-studio.arm64-runtime-manifest-v1')
    files=manifest['files'];need(type(files) is dict and 1<=len(files)<=MAX_ARTIFACTS)
    binary={}
    for name,row in files.items():
        need(type(name) is str and 0<len(name)<=1024 and not name.startswith('/')
             and not any(x in ('','.','..') for x in name.split('/')) and '\\' not in name
             and not any(ord(c)<32 for c in name) and type(row) is dict
             and set(row)=={'sha256','component','kind'}
             and type(row['sha256']) is str and re.fullmatch(r'[0-9a-f]{64}',row['sha256']) is not None
             and row['kind'] in ('mach-o','data','license','corresponding_source','build_config'))
        if row['kind']=='mach-o':binary[name]=row['sha256']
    need(binary and type(manifest['entries']) is dict)
    for role in ('python','ffmpeg','ffprobe'):
        entry=manifest['entries'].get(role)
        need(type(entry) is dict and type(entry.get('path')) is str and entry['path'] in binary)
    need(type(report) is dict and set(report)=={'format','manifestSha256','architecture','observations'}
         and report['format']==FORMAT and report['manifestSha256']==manifest_sha
         and report['architecture']=='arm64')
    observations=report['observations']
    need(type(observations) is dict and set(observations)==set(binary))
    floors=[]
    for name,row in observations.items():
        need(type(row) is dict and set(row)=={'artifactSha256','arm64LoadCommands'}
             and row['artifactSha256']==binary[name])
        floors.append(minimum(row['arm64LoadCommands']))
    floor=max(floors);target=version(destination)
    return {'format':FORMAT,'manifestSha256':manifest_sha,'observationSha256':report_sha,
            'declaredMacOSMinimum':display(floor),'destinationVersionDeclared':display(target),
            'arm64ArtifactCount':len(binary),'declaredVersionGatePassed':target>=floor,
            'artifactBytesVerified':False,'staticClosureVerified':False,'runtimeExecuted':False,
            'destinationHostMeasured':False,'independentRuntimeVerified':False,
            'cleanMacInstallVerified':False,'redistributionRightsVerified':False}
