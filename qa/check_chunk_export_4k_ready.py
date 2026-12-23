"""Read-only preflight: exit 75 on denial, never launch a render."""
import json
import pathlib
import sys
import tempfile
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import chunk_export_resource_guard as guard

if __name__=='__main__':
    try:
        with tempfile.TemporaryDirectory(prefix='cut-chunk-ready-') as d:
            sample=guard.sample(pathlib.Path(d))
            print(json.dumps(sample),flush=True)
            guard.enforce(sample,True)
    except (ValueError,OSError):
        raise SystemExit(75)
