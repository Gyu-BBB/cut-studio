"""Assess a bounded Premiere v5 declaration without loading any UXP runtime.

Shape reference: https://developer.adobe.com/premiere/uxp/plugins/concepts/manifest/
This is not Adobe's validation or an approval of any permission or package.
"""
import json
import re

MAX_BYTES=4096
ERROR='지원하는 Premiere UXP v5 매니페스트 JSON만 검사할 수 있어요. 플러그인은 실행하지 않아요.'
_VERSION=re.compile(r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}')
_ID=re.compile(r'[A-Za-z][A-Za-z0-9_.-]{0,63}')
_ENTRY=re.compile(r'[A-Za-z0-9_-]{1,60}\.(?:html|js)',re.ASCII)


def _pairs(pairs):
    value=dict(pairs)
    if len(value)!=len(pairs):raise ValueError(ERROR)
    return value


def _constant(_):raise ValueError(ERROR)


def _keys(value,required,optional=frozenset()):
    if type(value) is not dict or not required<=value.keys() or value.keys()-required-optional:
        raise ValueError(ERROR)


def _pattern(value,pattern):
    if type(value) is not str or not pattern.fullmatch(value):raise ValueError(ERROR)


def _label(value):
    if type(value) is dict:
        _keys(value,{'default'})
        value=value['default']
    if type(value) is not str or not 1<=len(value)<=120 or not value.isprintable():raise ValueError(ERROR)


def assess(raw):
    return _assess_host(raw,'premierepro')


def _assess_host(raw,expected_host):
    if not 0<len(raw)<=MAX_BYTES:raise ValueError(ERROR)
    try:manifest=json.loads(raw.decode('utf-8'),object_pairs_hook=_pairs,parse_constant=_constant)
    except (ValueError,RecursionError,OverflowError):raise ValueError(ERROR) from None
    _keys(manifest,{'manifestVersion','id','name','version','host','entrypoints'},{'main','requiredPermissions'})
    version=manifest['manifestVersion']
    supported=(4,5) if expected_host=='PS' else (5,)
    if type(version) is str and version in tuple(map(str,supported)):version=int(version)
    if type(version) is not int or version not in supported:raise ValueError(ERROR)
    if version==4 and 'requiredPermissions' in manifest:raise ValueError(ERROR)
    _pattern(manifest['id'],_ID);_pattern(manifest['version'],_VERSION);_label(manifest['name'])
    if 'main' in manifest:_pattern(manifest['main'],_ENTRY)
    host=manifest['host'];_keys(host,{'app','minVersion'},({'maxVersion','data'} if expected_host=='PS' else {'maxVersion'}))
    if host['app']!=expected_host:raise ValueError(ERROR)
    api_version='not_declared'
    if 'data' in host:
        _keys(host['data'],{'apiVersion'})
        declared=host['data']['apiVersion']
        if type(declared) is not int or declared not in (1,2):raise ValueError(ERROR)
        api_version=str(declared)
    _pattern(host['minVersion'],_VERSION)
    if 'maxVersion' in host:
        _pattern(host['maxVersion'],_VERSION)
        if tuple(map(int,host['maxVersion'].split('.')))<tuple(map(int,host['minVersion'].split('.'))):
            raise ValueError(ERROR)
    entries=manifest['entrypoints']
    if type(entries) is not list or not 1<=len(entries)<=4:raise ValueError(ERROR)
    counts={'panel':0,'command':0};seen=set()
    for entry in entries:
        _keys(entry,{'type','id','label'})
        if type(entry['type']) is not str or entry['type'] not in counts:raise ValueError(ERROR)
        _pattern(entry['id'],_ID);_label(entry['label'])
        if entry['id'] in seen:raise ValueError(ERROR)
        counts[entry['type']]+=1;seen.add(entry['id'])
    permissions=manifest.get('requiredPermissions',{})
    _keys(permissions,set(),{'localFileSystem','network'})
    local=permissions.get('localFileSystem','not_declared')
    if 'localFileSystem' in permissions and local not in ('plugin','request','fullAccess'):
        raise ValueError(ERROR)
    network='not_declared';domain_count=0
    if 'network' in permissions:
        net=permissions['network'];_keys(net,{'domains'})
        domains=net['domains']
        if domains=='all':network='all'
        elif (type(domains) is list and 1<=len(domains)<=8 and
              all(type(x) is str and 1<=len(x)<=120 and x.isascii() and x.isprintable() for x in domains)):
            # Intentionally no URL parsing, validation, resolution or network.
            network='listed';domain_count=len(domains)
        else:raise ValueError(ERROR)
    result={'kind':'premiere_uxp_manifest_assessment','host':expected_host,'manifestVersion':version,
            'directCompatibility':'unsupported','minimumHostVersion':host['minVersion'],
            'panelCount':counts['panel'],'commandCount':counts['command'],
            'localFilesDeclared':local,'networkDeclared':network,'listedDomainCount':domain_count,
            'alternative':'saved_native_timeline_read_only','executionAttempted':False,'permissionsGranted':False}
    if expected_host=='PS':
        result.update(kind='photoshop_uxp_manifest_assessment',apiVersionDeclared=api_version,
                      alternative='native_track_layers_manual')
    return result
