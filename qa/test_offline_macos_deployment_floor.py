"""Pure inert fixture evidence, no host/library/runtime reads or launches."""
import json
import unittest
from qa import offline_macos_deployment_floor as p


def encode(v):return json.dumps(v,sort_keys=True,separators=(',',':')).encode()


def modern(v='12.4',platform='MACOS'):
    return 'fixed fixture:\nLoad command 0\n cmd LC_BUILD_VERSION\n platform '+platform+'\n minos '+v+'\n sdk 15.0\nLoad command 1\n cmd LC_UUID\n'


def legacy(v='11.0'):
    return 'fixed fixture:\nLoad command 0\n cmd LC_VERSION_MIN_MACOSX\n version '+v+'\n sdk 12.0\n'


def fixture():
    files={n:{'sha256':str(i+1)*64,'component':'fixture','kind':'mach-o'} for i,n in enumerate(('bin/python','bin/ffmpeg','bin/ffprobe','lib/libx.dylib'))}
    files['license']={'sha256':'a'*64,'component':'fixture','kind':'license'}
    m={'format':'cut-studio.arm64-runtime-manifest-v1','files':files,
       'entries':{r:{'path':'bin/'+r} for r in ('python','ffmpeg','ffprobe')},'components':{},'system_roots':[]}
    o={'format':p.FORMAT,'manifestSha256':p.digest(encode(m)),'architecture':'arm64',
       'observations':{n:{'artifactSha256':v['sha256'],'arm64LoadCommands':modern('13.3.1') if n.startswith('lib') else legacy()} for n,v in files.items() if v['kind']=='mach-o'}}
    return m,o


def review(m,o,d='13.3.1'):
    a,b=encode(m),encode(o)
    return p.review(a,p.digest(a),b,p.digest(b),d)


class DeclaredFloor(unittest.TestCase):
    def test_maximum_includes_dylib_and_exact_boundary(self):
        m,o=fixture()
        for d,expected in [('13.3',False),('13.3.1',True),('14.0',True),('12.9',False)]:
            result=review(m,o,d)
            self.assertEqual(result['declaredMacOSMinimum'],'13.3.1')
            self.assertEqual(result['arm64ArtifactCount'],4)
            self.assertEqual(result['declaredVersionGatePassed'],expected)
            for key in ('artifactBytesVerified','staticClosureVerified','runtimeExecuted','destinationHostMeasured','independentRuntimeVerified','cleanMacInstallVerified','redistributionRightsVerified'):
                self.assertIs(result[key],False)

    def test_wrong_or_missing_declarations_refuse(self):
        for text in (modern(platform='IOS'),modern('13.03'),modern('13.3.256'),
                     modern().replace('minos 12.4','minos 12.4\n minos 12.5'),
                     'fixture:\nLoad command 0\n cmd LC_UUID\n',
                     modern()+legacy().split('fixture:\n')[1].replace('Load command 0','Load command 2'),
                     modern().replace('Load command 1','Load command 0'),
                     legacy().replace('MACOSX','IPHONEOS')):
            with self.subTest(text=text),self.assertRaises(ValueError):p.minimum(text)

    def test_malformed_duplicate_relevant_fields_cannot_hide(self):
        for text in (modern().replace('cmd LC_BUILD_VERSION','cmd LC_BUILD_VERSION\n cmd LC_UUID extra'),
                     modern().replace('cmd LC_BUILD_VERSION','cmd LC_BUILD_VERSION\n cmd'),
                     modern().replace('platform MACOS','platform MACOS\n platform IOS extra'),
                     modern().replace('platform MACOS','platform MACOS\n platform'),
                     modern().replace('minos 12.4','minos 12.4\n minos 99.0 extra'),
                     modern().replace('minos 12.4','minos 12.4\n minos'),
                     legacy().replace('version 11.0','version 11.0\n version 99.0 extra'),
                     legacy().replace('version 11.0','version 11.0\n version')):
            with self.subTest(text=text),self.assertRaises(ValueError):p.minimum(text)
        # Modern LC_BUILD_VERSION may include legitimate tool version lines;
        # they are not LC_VERSION_MIN_MACOSX deployment declarations.
        self.assertEqual(p.minimum(modern().replace('sdk 15.0','sdk 15.0\n tool LD\n version 1000.0')),(12,4,0))

    def test_missing_extra_and_wrong_identity_refuse(self):
        for variant in ('missing','extra','digest','arch','manifest'):
            m,o=fixture()
            if variant=='missing':del o['observations']['lib/libx.dylib']
            elif variant=='extra':o['observations']['license']=o['observations']['bin/python']
            elif variant=='digest':o['observations']['bin/python']['artifactSha256']='0'*64
            elif variant=='arch':o['architecture']='x86_64'
            else:o['manifestSha256']='0'*64
            with self.subTest(variant=variant),self.assertRaises(ValueError):review(m,o)

    def test_external_pins_and_destination_strict(self):
        m,o=fixture();a,b=encode(m),encode(o)
        for pins in (('0'*64,p.digest(b)),(p.digest(a),'0'*64)):
            with self.assertRaises(ValueError):p.review(a,pins[0],b,pins[1],'13.3')
        for d in ('13','13.03','13.3.1.0','newest',True,'9.0'):
            with self.assertRaises(ValueError):review(m,o,d)
        # Duplicate fields even when caller supplies matching hash.
        bad=b'{"format":"x","format":"y"}'
        with self.assertRaises(ValueError):p.review(a,p.digest(a),bad,p.digest(bad),'13.3')
