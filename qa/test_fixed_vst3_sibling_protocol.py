import dataclasses
import unittest
from qa import fixed_vst3_sibling_protocol as p


SOURCE_ID='a'*32
PRIOR_ID='b'*32
REPLAY_ID='c'*32
BASE=1_000_000
CAPS=tuple(p.Capability(bytes([2*i+1])*32,bytes([2*i+2])*32) for i in range(4))
CLEAN=p.Cleanup(True,True,True,True,0)
GOOD=p.ServerVerification(PRIOR_ID,p.OUTPUT,p.OUTPUT_BYTES,p.STATE,True,True,True,True,True)


def state():
    return p.Slots(CAPS,SOURCE_ID,p.SOURCE,BASE)


def accept(s,now):
    raw=p.request_frame(CAPS[s.slot],s.slot,s.expected_pin())
    s.authorize(raw,now)
    s.mark_launch(now+1)
    return raw


def complete(s,now,verification=GOOD):
    accept(s,now)
    t=s.terminate(CLEAN,now+2)
    assert s.consume_terminal(t,now+3)=='verify-only'
    s.confirm_copy(verification,now+4)


class SlotTests(unittest.TestCase):
    def test_exact_sequence(self):
        s=state()
        complete(s,BASE+1)
        self.assertEqual(s.prior,PRIOR_ID)
        self.assertEqual(s.expected_pin(),p.approval_pin(SOURCE_ID,PRIOR_ID))
        complete(s,BASE+10,dataclasses.replace(GOOD,asset=REPLAY_ID))
        accept(s,BASE+20)
        result=s.terminate(dataclasses.replace(CLEAN,return_code=73),BASE+22)
        self.assertEqual(s.consume_terminal(result,BASE+23),'refused')
        accept(s,BASE+30)
        end=s.deadline
        result=s.terminate(dataclasses.replace(CLEAN,return_code=-9,deadline_kill=True),end)
        self.assertEqual(s.consume_terminal(result,end+1),'refused')
        self.assertEqual((s.slot,s.phase),(4,'closed'))
        with self.assertRaises(ValueError):
            s.authorize(b'',end+2)

    def test_fixed_native_digest(self):
        # Canonical fixture digest was independently computed from the held
        # candidate exact receipt/selection and synthetic input/output pins.
        self.assertEqual(p.approval_pin(SOURCE_ID).hex(),'5abfb484d567175136e48eeab22f7a9fd807a772dfd91e52acd2c57a8b3418e8')
        self.assertEqual(p.approval_pin(SOURCE_ID,PRIOR_ID).hex(),'9e80913cb8309c627f647bbda63e0c2c21ada1836dbb62087b433237761af88a')
        self.assertNotEqual(p.approval_pin(SOURCE_ID),p.approval_pin(SOURCE_ID,PRIOR_ID))

    def test_invalid_control_frames_do_not_consume_slot(self):
        s=state()
        good=p.request_frame(CAPS[0],0,s.expected_pin())
        invalid=(good[:-1],good+b'0',good[:-1]+bytes([good[-1]^1]),
                 p.request_frame(CAPS[1],0,s.expected_pin()),
                 p.request_frame(CAPS[0],1,s.expected_pin()),
                 p.request_frame(CAPS[0],0,b'x'*32))
        for i,raw in enumerate(invalid):
            with self.subTest(i=i),self.assertRaises(ValueError):
                s.authorize(raw,BASE+1)
            self.assertEqual((s.slot,s.phase),(0,'idle'))
        self.assertEqual(s.authorize(good,BASE+2),'normal')
        with self.assertRaises(ValueError):
            s.authorize(good,BASE+3)

    def test_no_activation_if_auth_pin_receipt_nonce_wrong_even_valid_mac(self):
        for field in ('receipt','nonce','magic'):
            s=state()
            vals=[p.REQ_MAGIC,0,CAPS[0].nonce,p.RECEIPT,s.expected_pin()]
            index={'receipt':3,'nonce':2,'magic':0}[field]
            vals[index]=b'x'*len(vals[index])
            body=p.REQUEST.pack(*vals)
            with self.subTest(field=field),self.assertRaises(ValueError):
                s.authorize(body+p.mac(CAPS[0],body),BASE+1)
            self.assertEqual(s.phase,'idle')

    def test_bad_capability_or_fixture_source(self):
        with self.assertRaises(ValueError):
            p.Capability(bytes(32),b'a'*32)
        with self.assertRaises(ValueError):
            p.Capability(b'a'*32,b'a'*32)
        with self.assertRaises(ValueError):
            p.Slots((CAPS[0],)*4,SOURCE_ID,p.SOURCE,BASE)
        with self.assertRaises(ValueError):
            p.Slots(CAPS,'../asset',p.SOURCE,BASE)
        with self.assertRaises(ValueError):
            p.Slots(CAPS,SOURCE_ID,b'x'*32,BASE)
        self.assertNotIn(CAPS[0].key.hex(),repr(CAPS[0]))

    def test_invalid_launch_deadline_closes(self):
        s=state()
        s.authorize(p.request_frame(CAPS[0],0,s.expected_pin()),BASE)
        with self.assertRaises(ValueError):
            s.mark_launch(s.deadline)
        self.assertEqual(s.phase,'closed')
        with self.assertRaises(ValueError):
            s.mark_launch(s.deadline-1)

    def test_failed_or_untrusted_terminal_never_unlocks_verification(self):
        for variant in (dataclasses.replace(CLEAN,group_drained=False),
                        dataclasses.replace(CLEAN,artifact_pins_unchanged=False),
                        dataclasses.replace(CLEAN,private_stage_removed=False),
                        dataclasses.replace(CLEAN,return_code=True)):
            s=state();accept(s,BASE+1)
            with self.assertRaises(ValueError):
                s.terminate(variant,BASE+4)
            self.assertEqual(s.phase,'closed')
        for variant in (dataclasses.replace(CLEAN,stderr_empty=False),
                        dataclasses.replace(CLEAN,return_code=73),
                        dataclasses.replace(CLEAN,deadline_kill=True)):
            s=state();accept(s,BASE+1)
            frame=s.terminate(variant,BASE+4)
            self.assertEqual(s.phase,'closed')
            with self.assertRaises(ValueError):
                s.consume_terminal(frame,BASE+5)

    def test_terminal_tamper_replay_and_late_delivery_refuse(self):
        for mode in ('bad-mac','wrong-slot','late','rollback'):
            s=state();accept(s,BASE+1)
            frame=s.terminate(CLEAN,BASE+3)
            now=BASE+4
            if mode=='bad-mac': frame=frame[:-1]+bytes([frame[-1]^1])
            if mode=='wrong-slot': frame=p.terminal_frame(CAPS[0],1,p.OK,s.pin)
            if mode=='late': now=s.deadline
            if mode=='rollback': now=BASE
            with self.subTest(mode=mode),self.assertRaises(ValueError):
                s.consume_terminal(frame,now)
            self.assertEqual(s.phase,'closed')
        s=state();accept(s,BASE+1)
        frame=s.terminate(CLEAN,BASE+3)
        self.assertEqual(s.consume_terminal(frame,BASE+4),'verify-only')
        with self.assertRaises(ValueError):s.consume_terminal(frame,BASE+5)
        s.confirm_copy(GOOD,BASE+6)
        with self.assertRaises(ValueError):s.consume_terminal(frame,BASE+7)

    def test_terminal_is_not_publication_approval(self):
        for field,value in [('asset',SOURCE_ID),('pcm_sha',b'x'*32),('output_bytes',p.OUTPUT_BYTES-1),
                            ('dual_state',b'x'*16),('eof',False),('exact_pcm',False),('source_unchanged',False),
                            ('approval_reverified',False),('client_copy_verified',False)]:
            s=state();accept(s,BASE+1)
            frame=s.terminate(CLEAN,BASE+3)
            self.assertEqual(s.consume_terminal(frame,BASE+4),'verify-only')
            with self.subTest(field=field),self.assertRaises(ValueError):
                s.confirm_copy(dataclasses.replace(GOOD,**{field:value}),BASE+5)
            self.assertEqual(s.phase,'closed')
            self.assertIsNone(s.prior)

    def test_timeout_result_does_not_extend_deadline_or_retry(self):
        for early,late in ((True,False),(False,True)):
            s=state()
            complete(s,BASE+1)
            complete(s,BASE+10,dataclasses.replace(GOOD,asset=REPLAY_ID))
            accept(s,BASE+20)
            t=s.terminate(dataclasses.replace(CLEAN,return_code=73),BASE+22)
            s.consume_terminal(t,BASE+23)
            accept(s,BASE+30)
            now=s.deadline-1 if early else s.deadline+p.TIMEOUT_CLEANUP_NS
            t=s.terminate(dataclasses.replace(CLEAN,return_code=-9,deadline_kill=True),now)
            self.assertEqual(s.phase,'closed')
            with self.assertRaises(ValueError):s.consume_terminal(t,now)

    def test_outer_wall_and_clock_not_bool(self):
        with self.assertRaises(ValueError):p.Slots(CAPS,SOURCE_ID,p.SOURCE,True)
        s=state()
        with self.assertRaises(ValueError):
            s.authorize(p.request_frame(CAPS[0],0,s.expected_pin()),s.wall_deadline)
        with self.assertRaises(ValueError):
            s.authorize(p.request_frame(CAPS[0],0,s.expected_pin()),BASE-1)


if __name__=='__main__':
    unittest.main()
