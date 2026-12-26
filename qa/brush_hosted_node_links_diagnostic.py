"""Distinct refusal diagnosis: inspect first symlink predicate mismatch, never admit Node."""
import hashlib,io,json,os,re,sys,tarfile
from pathlib import Path
APP=Path('/app');ARCHIVES=Path('/sdk')
STD=['/usr/local/lib/python313.zip','/usr/local/lib/python3.13','/usr/local/lib/python3.13/lib-dynload']
PINS={'brush_private_node_admission.py':'1ecf2c54bcbb3d95e39ce438d8c7885767939287ca2b8a0d9bc628d25bc9c3dc',
      'psd_linux_isolation.py':'6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0',
      'brush_hosted_node_static_witness.py':'d491cbb16a3094be2eff8446939fd02adde24c50558752f560e3075aff6088c7'}
def need(ok):
    if not ok:raise RuntimeError('hosted static symlink diagnosis refused')
def sha(b):return hashlib.sha256(b).hexdigest()
def public_field(value):
    # Only small, boring path literals from the signed public archive reach
    # logs. Anything outside these bounds has a digest only.
    need(type(value) is str and len(value)<=1024)
    if re.fullmatch(r'[A-Za-z0-9_./+-]{1,256}',value):return value
    return {'sha256':sha(value.encode('utf-8','surrogatepass'))}
def first_mismatch(raw,parser):
    need(type(raw) is bytes and 1024<=len(raw)<=parser.MAX_TAR and len(raw)%512==0)
    count=links=0
    # Read-only metadata only. No extraction, data slicing of the binary,
    # source lookup or symlink following. Stop at first nonconforming link.
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as t:
        for item in t:
            count+=1;need(count<=parser.MAX_ENTRIES)
            if not item.issym():continue
            links+=1;need(links<=64)
            name=item.name
            checks={'wireSymlinkType':item.type==tarfile.SYMTYPE,
                    'zeroSize':item.size==0,'mode0777':item.mode==0o777,
                    'nameAllowlisted':name in parser.INERT_LINKS,
                    'targetExact':name in parser.INERT_LINKS and item.linkname==parser.INERT_LINKS[name]}
            if all(checks.values()):continue
            return {'firstMismatchEntryIndex':count,'symlinksSeen':links,'properties':checks,
                    'publicArchiveSymlinkName':public_field(name),'publicArchiveSymlinkTarget':public_field(item.linkname),
                    'modeOctal':format(item.mode,'o'),'declaredSize':item.size,
                    'expectedTargetIfKnown':parser.INERT_LINKS.get(name)}
    raise RuntimeError('previous refusal not reproduced by distinct diagnostic')
def main():
    need(sys.path==STD and set(os.listdir(APP))==set(PINS)|{'brush_hosted_node_links_diagnostic.py'})
    for n,h in PINS.items():need(sha((APP/n).read_bytes())==h)
    sys.path.insert(0,str(APP))
    from psd_linux_isolation import confine
    guard=confine();need(all(guard.values()))
    from brush_hosted_node_static_witness import metadata,METADATA,NAME,ARCHIVE_SHA,SIGNER
    need(set(os.listdir(ARCHIVES))==set(METADATA)|{NAME})
    metadata({n:(ARCHIVES/n).read_bytes() for n in METADATA})
    import brush_private_node_admission as parser
    need(parser.ARCHIVE_NAME==NAME and parser.ARCHIVE_SHA==ARCHIVE_SHA and parser.SIGNER==SIGNER)
    captured=parser.capture(ARCHIVES/NAME)
    need(sha(captured)==ARCHIVE_SHA)
    diagnosis=first_mismatch(parser.inflate(captured),parser)
    need(not list(Path('/scratch').iterdir()))
    print(json.dumps({'schema':'cut-studio.hosted-node-link-refusal-diagnostic.v1','guard':guard,
        'archiveSha256':ARCHIVE_SHA,'signedMetadataPinsExact':True,'currentGPGVerificationPerformed':False,
        'diagnosis':diagnosis,'archiveStaticAdmission':False,'binaryInspected':False,
        'executableWritten':False,'runtimeInstalled':False,'runtimeExecuted':False,
        'runtimeReady':False,'sdkExecuted':False,'productPathChanged':False,'qaCompleted':False},sort_keys=True),flush=True)
if __name__=='__main__':main()
