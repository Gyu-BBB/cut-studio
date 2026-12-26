"""Static-only, official wheel hashes/RECORD; no wheel code executed on host."""
import base64,csv,hashlib,io,json,os,re,stat,sys,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from psd_linux_elf import elf,closure
from psb_bottom_linux_product_pins import PINS
WHEELS={
'psd_tools-1.29.0-cp313-abi3-manylinux_2_24_aarch64.manylinux_2_28_aarch64.whl':(912918,'898b4521a19d71e6d4eeadfc72168858b98be698c3c9677244343b6cf6db7799','psd_tools-1.29.0.dist-info',('psd_tools','psd_tools.libs')),
'attrs-26.1.0-py3-none-any.whl':(67548,'c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309','attrs-26.1.0.dist-info',('attrs','attr')),
'pillow-13.0.0-cp313-cp313-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl':(6515908,'19b66ca0a4d25cc0200b381ce824c7ea090db61427315e73cfb05dbf1b35c369','pillow-13.0.0.dist-info',('PIL','pillow.libs')),
'numpy-2.5.5-cp313-cp313-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl':(15278148,'ae2b8285d0b4eed24739c3ca9ec0fa424a0247489c01e1d5fe2815a599e11d33','numpy-2.5.5.dist-info',('numpy','numpy.libs')),
}
def need(v):
    if not v:raise RuntimeError('static PSD stage refused')
def sha(b):return hashlib.sha256(b).hexdigest()
def path_ok(n):
    return (0<len(n)<=512 and re.fullmatch(r'[A-Za-z0-9_.+/-]+',n) and all(x not in ('','.','..') for x in n.split('/')))
DIR_PINS={
'psd_tools-1.29.0.dist-info':(7,'f795d0932ebb554251aa4f43b306c9257975807534f2570848e69968e24217c2'),
'attrs-26.1.0.dist-info':(0,'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
'pillow-13.0.0.dist-info':(5,'25cd52a3416827d6f24ebf7044b92777cf1484a606dce44502add3b04c98ea8a'),
'numpy-2.5.5.dist-info':(118,'30ef3042dec9656dcbfc0326c4518232cefe4c16b30c82be254f7d3926ca34a1'),
}
def validate_directory_inventory(entries,pin):
    dirs=[i for i in entries if i.is_dir()]
    need(all(path_ok(i.filename[:-1]) and i.create_system==3 and i.external_attr>>16==0o40755 and i.file_size==i.compress_size==i.CRC==i.flag_bits==i.compress_type==0 for i in dirs))
    names=[i.filename for i in dirs]
    need(len(names)==len(set(names)) and (len(names),sha('\n'.join(sorted(names)).encode('ascii')))==pin)
    # Directory declarations have no RECORD row and are never read or
    # extracted. Only regular RECORD-bound files reach the selected stage.
    files=[i for i in entries if not i.is_dir()]
    need(not {n[:-1] for n in names}&{i.filename for i in files})
    return files
def selected(n,dist,roots):
    if n.startswith(dist+'/'):return n.split('/',1)[1] in ('METADATA','WHEEL','LICENSE','LICENSE.txt','COPYING','top_level.txt') or n.startswith(dist+'/licenses/')
    r,tail=n.split('/',1)
    if r not in roots or 'tests' in tail.split('/') or '__pycache__' in tail.split('/'):return False
    return n.endswith(('.py','.pyi','py.typed')) or re.search(r'\.so(?:\.[A-Za-z0-9_.+-]+)*$',n) is not None
def wheel(raw,spec):
    size,pin,dist,roots=spec;need(len(raw)==size and sha(raw)==pin)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        rows=z.infolist();all_names=[i.filename for i in rows];need(1<=len(all_names)<=4000 and len(set(all_names))==len(all_names))
        rows=validate_directory_inventory(rows,DIR_PINS[dist]);names=[i.filename for i in rows]
        need(all(path_ok(i.filename) and not i.flag_bits&1 and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) and 0<=i.file_size<=64*1024**2 for i in rows))
        need(sum(i.file_size for i in rows)<=180*1024**2)
        record=dist+'/RECORD';need(record in names and dist+'/METADATA' in names and dist+'/WHEEL' in names)
        parsed=list(csv.reader(io.StringIO(z.read(record).decode('utf-8'))))
        need(len(parsed)==len(names) and all(len(l)==3 for l in parsed) and {l[0] for l in parsed}==set(names) and len({l[0] for l in parsed})==len(parsed))
        keep={}
        for n,h,s in parsed:
            if n==record:need(h==s=='');continue
            b=z.read(n)
            need(h=='sha256='+base64.urlsafe_b64encode(hashlib.sha256(b).digest()).decode().rstrip('=') and s==str(len(b)))
            need(n.split('/')[0] in (*roots,dist,dist.replace('.dist-info','.data')))
            # No Python startup hooks, executable scripts, test payload or
            # development artifacts are placed into runtime search paths.
            if selected(n,dist,roots):keep[n]=b
            elif n.endswith(('.pth','.pyc','.pyo')):raise RuntimeError('startup payload refused')
        return keep
def put(p,b):
    p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(b)
    p.chmod(0o400)
HELPERS={'psd_linux_isolation.py': '6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0', 'psd_linux_elf.py': 'c20e1312f51b54c77ab33d3fa16ee856192247fc3e360de547d13fa7e93c21cc', 'psb_bottom_linux_product_pins.py': '08926af8be2a99f0b1567b154f689bf6f1dd33df63dc10380b45948da2cdd80e', 'psb_bottom_linux_witness.py': 'd9cf95e5d27099cbf0586970c6278b98135e092b03a677c99fd9922d742c4299', 'psd_stack_full_opacity_sdk_oracle.py': '1999748d91e4b81ad62ecce7dfebc293af4ef17357532bbee1e3ed6ccf8f8813', 'psb_ordinary_sdk_oracle.py': '96848a5bfcd35be81922b07674fd4ec161b92c7978dbdcaa11b8fa20fe028d72', 'psb_ordinary_bottom_first_wire.py': 'c16fc609c867addb58e541a2dae8373f93c204dfed194abf95c2fbc8be9b5005', 'psb_order_split_sdk_oracle.py': '207ce97521c7157a635412379fc2646dc1fd22e76bc97e4657debf9a98c145d0'}

def main():
    need(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REPOSITORY')=='Gyu-BBB/cut-studio' and os.environ.get('GITHUB_REF')=='refs/heads/feature/psb-ordinary-bottom-first-sdk-210')
    stage=Path(os.environ['RUNNER_TEMP'])/'cut-psb-bottom-external-210';root=Path(__file__).resolve().parents[1]
    need(stage.resolve(strict=True)==stage and stage.stat().st_uid==os.getuid() and stage.stat().st_mode&0o777==0o700)
    all_files={};native={}
    for filename,spec in WHEELS.items():
        p=stage/filename;need(p.is_file() and not p.is_symlink())
        files=wheel(p.read_bytes(),spec);need(not all_files.keys()&files.keys())
        for n,b in files.items():
            if re.search(r'\.so(?:\.[A-Za-z0-9_.+-]+)*$',n):native[n]=elf(b,name=n)
            else:need(not b.startswith(b'\x7fELF'))
        all_files.update(files);p.unlink()
    need(len(all_files)==620 and len(native)==47 and closure(native))
    for n,b in all_files.items():put(stage/'sdk'/n,b)
    for n,h in PINS.items():
        b=(root/n).read_bytes();need(sha(b)==h);put(stage/'app'/n,b)
    for n,h in HELPERS.items():
        b=(root/'qa'/n).read_bytes();need(sha(b)==h);put(stage/'app'/n,b)
    receipt={'files':{n:sha(b) for n,b in all_files.items()},'native':sorted(native)}
    put(stage/'app'/'sdk-receipt.json',json.dumps(receipt,sort_keys=True).encode())
    put(stage/'deny',b'fixed sentinel')
    need(set(x.name for x in stage.iterdir())=={'app','sdk','deny'})
if __name__=='__main__':main()
