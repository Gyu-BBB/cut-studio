"""Operator-facing metadata report for two explicitly selected FCP 7 XML files.

No Adobe/media execution, project reads or writes, or automatic path following.
"""
import argparse
import json
import os
from pathlib import Path
import stat
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from premiere_xml_roundtrip import MAX_XML,compare


def read_xml(path):
    before=path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or not 0<before.st_size<=MAX_XML:
        raise ValueError('Unavailable.')
    sig=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_nlink)
    flags=os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_BINARY',0)
    with os.fdopen(os.open(path,flags),'rb') as f:
        if sig(os.fstat(f.fileno()))!=sig(before):raise ValueError('Changed.')
        data=f.read(MAX_XML+1)
        if len(data)!=before.st_size or sig(os.fstat(f.fileno()))!=sig(before):raise ValueError('Changed.')
    if sig(path.lstat())!=sig(before):raise ValueError('Changed.')
    return data.decode('utf-8')


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--linked-av',action='store_true',help='Compare a single reciprocal linked picture/audio lane pair; strict metadata only.')
    cli.add_argument('before',type=Path);cli.add_argument('after',type=Path)
    args=cli.parse_args(argv)
    if args.linked_av:
        from premiere_xml_linked_roundtrip import compare as selected_compare
    else:selected_compare=compare
    try:result=selected_compare(read_xml(args.before),read_xml(args.after))
    except (ValueError,TypeError,OSError,UnicodeError,RecursionError):
        print('Metadata comparison unavailable, invalid or outside the supported '+('linked A/V' if args.linked_av else 'picture-only')+' XML scope.',file=sys.stderr)
        return 2
    print(json.dumps(result,indent=2))
    return 0 if result['allComparedMetadataMatches'] else 1


if __name__=='__main__':sys.exit(main())
