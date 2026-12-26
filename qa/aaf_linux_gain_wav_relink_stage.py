"""Byte-only exact official wheel staging; never import the dependency here."""
import base64,csv,hashlib,io,os,re,stat,sys,zipfile
from pathlib import Path
WHEEL_SHA='67870dcce5239f463767f7acedcfab50f0a1e193525e3b6fa0889ebbeb0c55e6'
META='pyaaf2-1.7.1.dist-info/'
PINS={'METADATA':'3974d23d929e8ba4de0ec22bbc13d90295fe17a6e22a5420dcf4b0a54cce1e7f','WHEEL':'89896fe5f5f7e7b3d0c914f6a3ab70d5b37e61c2851472aa07f2f01cee703fe8','LICENSE':'23a346d51ba7bef5d9a25fce340670126671c2ee31a0c3d26ad11ec8446600f7','top_level.txt':'54c8feb252afd874bd6e6ea697a7fec0ca5cb139c3adcd5da79a0bf085c8a500'}
PRODUCT={'aaf_export.py': 'd5789dbe89324a617955d7b8cd9f59ccf0237e9e39ea298c10dbde55e17c0705', 'aaf_inspect.py': '45b4ac58626f70a37228f9ae96cc6b736274d4b813e9123ce5add077b82dd9f4', 'aaf_gain.py': 'a95d50e8022bcf598c50ecc5ea7505f79e7261381b3e3c4e5547a8c70eba1cd9', 'aaf_stereo.py': 'd69458f52f10a61db087dc791dd9fef6a2b5d178afa657d6b2ab9749727f41d1', 'audio_copy_provenance.py': '5be8fdc30a4bd9730771c386cf7308a8d6eda4c7aab44e181b38fed7505dd078', 'aaf_relink.py': 'a71042c3cc3e673ebdc001604998be9cfc51f5f63ec5dbe0ed274f13fdd9975f', 'native_wav_clock.py': 'f329bccd0f448e0b12273cf386f4d7baca8d9fce14e0fc33d95c157ac6c6b81c'}
WITNESS_PINS={'aaf_linux_isolation.py': '6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0', 'aaf_linux_typed_audio_only_gain_witness.py': 'da1edc00eae178aeccd18dbf4e1c65f747de16ae44d375584e4c1e30561364fe', 'aaf_linux_gain_wav_relink_witness.py': '868493525ccff0213c553ade71ad6fae1b3b290679878864d94bd91a103ae8db'}
def need(v):
    if not v:raise RuntimeError('static staging refused')
def sha(b):return hashlib.sha256(b).hexdigest()
EMPTY_MEMBERS=frozenset(('aaf2/model/__init__.py','aaf2/model/ext/__init__.py'))
EMPTY_SHA='e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'
def validate_members(entries):
    need({i.filename for i in entries if i.file_size==0}==EMPTY_MEMBERS)
    need(all(not i.flag_bits&1 and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and (i.file_size==0 if i.filename in EMPTY_MEMBERS else 0<i.file_size<=512000) for i in entries))
def parse_wheel(raw):
    need(len(raw)==105656 and sha(raw)==WHEEL_SHA)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries=z.infolist();names=[i.filename for i in entries];need(len(names)==len(set(names))==37)
        validate_members(entries)
        py=[n for n in names if re.fullmatch(r'aaf2/(?:model/(?:ext/)?)?[A-Za-z0-9_]+\.py',n)]
        need(len(py)==32 and set(names)==set(py)|{META+n for n in (*PINS,'RECORD')})
        need(sum(i.file_size for i in entries if i.filename!=META+'RECORD')==501080)
        data={n:z.read(n) for n in names}
    need(all(sha(data[n])==EMPTY_SHA for n in EMPTY_MEMBERS))
    need(sum(len(data[n]) for n in py)==496961)
    need(all(sha(data[META+n])==s for n,s in PINS.items()))
    rows=list(csv.reader(io.StringIO(data.pop(META+'RECORD').decode('utf-8'))))
    need(len(rows)==37 and all(len(r)==3 for r in rows) and len({r[0] for r in rows})==37 and {r[0] for r in rows}==set(names))
    for n,h,s in rows:
        if n==META+'RECORD':need(h==s=='');continue
        need(h=='sha256='+base64.urlsafe_b64encode(hashlib.sha256(data[n]).digest()).decode().rstrip('=') and s==str(len(data[n])))
    return data
def put(path,data):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with path.open('xb') as f:f.write(data)
    path.chmod(0o400)
def main():
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REPOSITORY')=='Gyu-BBB/cut-studio' and os.environ.get('GITHUB_REF')=='refs/heads/feature/aaf-audio-only-gain-wav-relink-214')
    stage=Path(os.environ['RUNNER_TEMP'])/'cut-aaf-gain-wav-relink-214';root=Path(__file__).resolve().parents[1]
    need(stage.resolve(strict=True)==stage and stage.stat().st_uid==os.getuid() and stage.stat().st_mode&0o777==0o700)
    wheel=stage/'official.whl';need(wheel.is_file() and not wheel.is_symlink())
    data=parse_wheel(wheel.read_bytes())
    for name,pin in PRODUCT.items():
        b=(root/name).read_bytes();need(sha(b)==pin);put(stage/'app'/name,b)
    for name,pin in WITNESS_PINS.items():
        b=(root/'qa'/name).read_bytes();need(sha(b)==pin);put(stage/'app'/name,b)
    for n,b in data.items():put(stage/'sdk'/n,b)
    put(stage/'deny',b'fixed sentinel')
    wheel.unlink()
    need(set(x.name for x in stage.iterdir())=={'app','sdk','deny'})
if __name__=='__main__':main()
