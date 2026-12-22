"""Optional macOS Vision evaluation, independent controls then fixed corpus."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from check_mask_csrt_consensus import controls
from check_mask_lk_consensus import NAMES, corpus


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('binary',help='locally built, QA-only Vision probe')
    parser.add_argument('corpus',nargs='*',help='optional ten frozen originals: '+' '.join(NAMES))
    args=parser.parse_args()
    assert len(args.corpus) in (0,len(NAMES))
    source=Path(__file__).with_name('mask_vision_consensus.swift')
    print(json.dumps({'sourceSha256':sha256(source.read_bytes()).hexdigest(),'controls':controls(args.binary)}),flush=True)
    if args.corpus:print(json.dumps({'totals':corpus(args.binary,args.corpus)}),flush=True)


if __name__=='__main__':main()
