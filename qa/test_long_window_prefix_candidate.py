"""Pure synthetic certificate metadata only; no actual media or benchmark."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from qa import long_chunk_plan as q
from qa import long_window_prefix_candidate as candidate
from qa.test_long_chunk_plan import make_plan, record


def record_row(r):
    return [r.binding,r.index,r.source_start_frame,r.source_sha256,r.file_sha256,
            r.size,list(r.stream),r.video_digest]


def pins(plan, records):
    """Independent byte oracle: every SHA hashes the whole joined canonical
    ledger prefix. It never uses candidate's incremental hasher or repeated
    costly semantic validation of already checked prefixes.
    """
    rows=[]
    raw_pins=[]
    initial=q.encode(plan,q.initial(plan))
    prior=q.digest(initial)
    header=initial[:-2]
    for i, rec in enumerate(records):
        row=record_row(rec)
        rows.append(q.canonical(row))
        nxt=q.digest(header+b','.join(rows)+b']}')
        raw_pins.append(q.canonical(dict(index=i,priorSha256=prior,nextSha256=nxt,record=row)))
        prior=nxt
    return raw_pins,prior


class PrefixCandidate(unittest.TestCase):
    def test_legacy_small_and_all_600_exact_hashes(self):
        p=make_plan()
        records=tuple(record(p,i,body=b'fixed synthetic certificate '+str(i).encode()) for i in range(600))
        raw,end=pins(p,records)
        with patch.object(q,'checked_record',wraps=q.checked_record) as checked:
            self.assertEqual(candidate.validate_prefix(p,iter(raw),600,end),q.Ledger(p.binding,records))
            self.assertEqual(checked.call_count,1200)  # 600 prefix + 600 final checks
        for n in (0,1,2,3,12,75,300,599,600):
            with self.subTest(n=n):
                ledger=q.Ledger(p.binding,records[:n])
                prior=q.digest(q.encode(p,ledger))
                self.assertEqual(candidate.validate_prefix(p,iter(raw[:n]),n,prior),ledger)
                if n:
                    self.assertEqual(q.decode(raw[n-1])['nextSha256'],prior)
        # Independent historical shape and checks using actual legacy append.
        ledger=q.initial(p)
        for i in range(12):
            nxt=q.append(p,ledger,records[i])
            expected=dict(index=i,priorSha256=q.digest(q.encode(p,ledger)),
                          nextSha256=q.digest(q.encode(p,nxt)),record=record_row(records[i]))
            self.assertEqual(q.canonical(expected),raw[i])
            ledger=nxt

    def test_tamper_order_bad_types_and_noncanonical_bytes(self):
        p=make_plan(); rs=[record(p,i) for i in range(3)]
        raw,end=pins(p,rs)
        changes=[raw[:2],raw+[raw[-1]],[raw[1],raw[0],raw[2]],
                 [raw[0]+b' ',*raw[1:]],[b'x'*(candidate.PIN_CAP+1),*raw[1:]],
                 [b'{"index":0,"index":0}',*raw[1:]],[b'{"index":NaN}',*raw[1:]]]
        for field,value in (('index',True),('index',1),('priorSha256','0'*64),
                            ('nextSha256','0'*64),('unknown',0),('record',[1,2])):
            pin=q.decode(raw[0]);pin[field]=value
            changes.append([q.canonical(pin),*raw[1:]])
        for changed in changes:
            with self.subTest(changed=lengths(changed)),self.assertRaises(ValueError):
                candidate.validate_prefix(p,iter(changed),3,end)
        for count,sha in ((True,end),(601,end),(3,'0'*64),(3,'x'),(2,end)):
            with self.subTest(count=count),self.assertRaises(ValueError):
                candidate.validate_prefix(p,iter(raw),count,sha)

    def test_independent_prior_next_anchor_and_coherent_replacement(self):
        p=make_plan(); rs=[record(p,i) for i in range(3)]
        raw,end=pins(p,rs)
        prior=q.digest(q.encode(p,q.Ledger(p.binding,tuple(rs[:2]))))
        self.assertEqual(candidate.validate_prefix(p,raw[:2],2,prior).records,tuple(rs[:2]))
        self.assertEqual(candidate.validate_prefix(p,raw,3,end).records,tuple(rs))
        with self.assertRaises(ValueError):candidate.validate_prefix(p,raw,3,prior)
        with self.assertRaises(ValueError):candidate.validate_prefix(p,raw[:2],2,end)
        # A fully recomputed, internally self-consistent alternate suffix
        # still cannot replace the operator's independent exact end digest.
        altered,other=pins(p,rs[:2]+[replace(rs[2],file_sha256='1'*64)])
        self.assertNotEqual(other,end)
        with self.assertRaises(ValueError):candidate.validate_prefix(p,altered,3,end)

    def test_coherent_malformed_rows_and_total_byte_limit(self):
        p=make_plan(); first=record(p,0); second=record(p,1)
        stream=list(second.stream);stream[-1]='SHA256:'+'1'*64
        for bad in (replace(first,source_start_frame=True), replace(first,source_start_frame=30),
                    replace(first,file_sha256='bad'),replace(first,video_digest='bad'),
                    replace(first,source_sha256='0'*64),replace(first,binding='0'*64),
                    replace(first,index=True),replace(first,size=True),replace(first,size=q.MAX_SEGMENT_BYTES+1),
                    replace(first,stream=('invalid',))):
            raw,end=pins(p,[bad])
            with self.assertRaises(ValueError):candidate.validate_prefix(p,raw,1,end)
        raw,end=pins(p,[first,replace(second,stream=tuple(stream))])
        with self.assertRaisesRegex(ValueError,'QA03_STREAM_CHANGED'):
            candidate.validate_prefix(p,raw,2,end)
        rs=[replace(record(p,i),size=q.MAX_SEGMENT_BYTES) for i in range(16)]
        raw,end=pins(p,rs)
        self.assertEqual(candidate.validate_prefix(p,raw,16,end).total_bytes,q.MAX_TOTAL_BYTES)
        raw,end=pins(p,rs+[record(p,16)])
        with self.assertRaisesRegex(ValueError,'QA03_TOTAL_BYTES_EXCEEDED'):
            candidate.validate_prefix(p,raw,17,end)
        # Test-only cap shrink makes the per-prefix serialization ceiling
        # reachable without creating media or changing any production value.
        raw,end=pins(p,[first,second])
        cap=len(q.encode(p,q.Ledger(p.binding,(first,second))))-1
        with patch.object(q,'MAX_LEDGER_BYTES',cap):
            with self.assertRaises(ValueError):candidate.validate_prefix(p,raw,2,end)


def lengths(rows):
    return [len(x) for x in rows]
