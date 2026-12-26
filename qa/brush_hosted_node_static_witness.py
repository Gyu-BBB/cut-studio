"""One fixed signed public archive; no member is materialized or executed."""
import hashlib
import json
import os
from pathlib import Path
import sys

APP=Path('/app')
ARCHIVES=Path('/sdk')
STD=['/usr/local/lib/python313.zip','/usr/local/lib/python3.13','/usr/local/lib/python3.13/lib-dynload']
PINS={'brush_private_node_admission.py':'346a4b91ee7a2eff1ce6ed213a72e4cb4ac934cd8f2f9057c61c533d59f07ca9',
      'psd_linux_isolation.py':'6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0'}
METADATA={'SHASUMS256.txt.asc':(3449,'c72c1756262c6a8e044c73da5773727c8a693a5d30122216afd2e13ffee52e18'),
          '5BE8A3F6C8A5C01D106C0AD820B1A390B168D356.asc':(924,'5115095e2f8010c75da052ecb1cfb3af630e084f0f8daa93a863557b01b0f90a')}
NAME='node-v24.24.0-darwin-arm64.tar.gz'
ARCHIVE_SHA='a729e07b7a04780eaf657544ab0a6d6c25a64a06f835cbc4caf50d9fe4126e14'
SIGNER='5BE8A3F6C8A5C01D106C0AD820B1A390B168D356'
def need(ok):
    if not ok:raise RuntimeError('hosted static archive witness refused')
def sha(b):return hashlib.sha256(b).hexdigest()
def metadata(bodies):
    need(type(bodies) is dict and set(bodies)==set(METADATA))
    for n,(size,pin) in METADATA.items():
        need(type(bodies[n]) is bytes and len(bodies[n])==size and sha(bodies[n])==pin)
    raw=bodies['SHASUMS256.txt.asc']
    need(raw.startswith(b'-----BEGIN PGP SIGNED MESSAGE-----'))
    signed=raw.split(b'-----BEGIN PGP SIGNATURE-----')
    need(len(signed)==2 and signed[1].rstrip().endswith(b'-----END PGP SIGNATURE-----'))
    rows=[l for l in signed[0].splitlines() if l.endswith(b' '+NAME.encode('ascii'))]
    need(len(rows)==1 and rows[0].split()==[ARCHIVE_SHA.encode('ascii'),NAME.encode('ascii')])
def main():
    need(sys.path==STD and set(os.listdir(APP))==set(PINS)|{'brush_hosted_node_static_witness.py'})
    for n,h in PINS.items():need(sha((APP/n).read_bytes())==h)
    sys.path.insert(0,str(APP))
    from psd_linux_isolation import confine
    guard=confine();need(all(guard.values()))
    need(set(os.listdir(ARCHIVES))==set(METADATA)|{NAME})
    metadata({n:(ARCHIVES/n).read_bytes() for n in METADATA})
    import brush_private_node_admission as parser
    need(parser.ARCHIVE_NAME==NAME and parser.ARCHIVE_SHA==ARCHIVE_SHA
         and parser.SIGNED_METADATA_SHA==METADATA['SHASUMS256.txt.asc'][1] and parser.SIGNER==SIGNER)
    receipt=parser.inspect(parser.capture(ARCHIVES/NAME))
    need(receipt['archiveStaticAdmission'] is True and receipt['archiveSha256']==ARCHIVE_SHA)
    for key in ('codeSignatureVerified','dependencyClosureVerified','executableWritten','runtimeInstalled',
                'runtimeExecuted','runtimeReady','sdkExecuted','productPathChanged'):
        need(receipt[key] is False)
    need(not list(Path('/scratch').iterdir()))
    print(json.dumps({'schema':'cut-studio.hosted-brush-node-static-witness.v1','guard':guard,
        'signedMetadataPinsExact':True,'previousIndependentRawGPGVerified':True,
        'currentGPGVerificationPerformed':False,'metadataKeySha256':METADATA[SIGNER+'.asc'][1],
        'staticAdmission':receipt,'archiveArtifactPublished':False,'localMacPayload':False},sort_keys=True),flush=True)
if __name__=='__main__':main()
