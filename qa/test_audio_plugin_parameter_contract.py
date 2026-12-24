"""Pure bounded declaration/planning tests; no worker/plugin/host execution."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

import audio_plugin_parameter_contract as contract
import fixed_vst3_local

ROOT = Path(__file__).resolve().parents[1]
INV = "0" * 64
OTHER = "1" * 64


def declaration():
    return {"schema": contract.SCHEMA, "format": "vst3", "addressScope": "global-only", "inventorySHA256": INV,
            "parameters": [
                {"id": 7, "discreteSteps": 3, "defaultIndex": 3, "readOnly": False, "automatable": False},
                {"id": 1, "discreteSteps": 0, "defaultIndex": 250000, "readOnly": False, "automatable": True},
                {"id": 0xffffffff, "discreteSteps": 0, "defaultIndex": 1000000, "readOnly": True, "automatable": False},
            ]}


class ContractQA(unittest.TestCase):
    def test_prepare_and_canonical_order(self):
        doc = declaration()
        before = copy.deepcopy(doc)
        first = contract.prepare(doc, INV)
        self.assertEqual(doc, before)
        self.assertEqual((first["parameterCount"], first["writableCount"], first["discreteParameterCount"]), (3, 2, 1))
        self.assertFalse(first["hostDiscoveryVerified"])
        self.assertFalse(first["inventoryDigestRechecked"])
        self.assertFalse(first["workerExecuted"])
        reversed_doc = copy.deepcopy(doc)
        reversed_doc["parameters"].reverse()
        self.assertEqual(contract.prepare(reversed_doc, INV), first)
        reversed_doc["format"] = "au"
        self.assertNotEqual(contract.prepare(reversed_doc, INV)["declarationSHA256"], first["declarationSHA256"])

    def test_exact_discrete_continuous_rational_and_canonical_edit_order(self):
        doc = declaration()
        digest = contract.prepare(doc, INV)["declarationSHA256"]
        edits = [{"id": 7, "valueIndex": 1}, {"id": 1, "valueIndex": 125000}]
        before = copy.deepcopy(edits)
        planned = contract.plan(doc, INV, digest, edits)
        self.assertEqual(edits, before)
        self.assertEqual(planned["changes"], [
            {"id": 1, "valueIndex": 125000, "normalizedNumerator": 1, "normalizedDenominator": 8},
            {"id": 7, "valueIndex": 1, "normalizedNumerator": 1, "normalizedDenominator": 3},
        ])
        self.assertEqual(contract.plan(doc, INV, digest, list(reversed(edits))), planned)
        self.assertFalse(planned["automationSupported"])
        self.assertFalse(planned["grantsApproval"])
        changed = contract.plan(doc, INV, digest, [{"id": 1, "valueIndex": 125001}])
        self.assertNotEqual(changed["planSHA256"], planned["planSHA256"])
        self.assertEqual(contract.plan(doc, INV, digest, [{"id": 1, "valueIndex": 0}])["changes"][0]["normalizedDenominator"], 1)
        self.assertEqual(contract.plan(doc, INV, digest, [{"id": 7, "valueIndex": 3}])["changes"][0]["normalizedNumerator"], 1)

    def test_changed_inventory_and_declaration_refused(self):
        doc = declaration()
        digest = contract.prepare(doc, INV)["declarationSHA256"]
        edits = [{"id": 1, "valueIndex": 1}]
        with self.assertRaisesRegex(ValueError, "INVENTORY_MISMATCH"):
            contract.plan(doc, OTHER, digest, edits)
        doc["parameters"][0]["defaultIndex"] = 2
        with self.assertRaisesRegex(ValueError, "DECLARATION_MISMATCH"):
            contract.plan(doc, INV, digest, edits)
        with self.assertRaises(ValueError):
            contract.plan(doc, INV, "not-a-digest", edits)

    def test_unknown_duplicate_readonly_and_non_integer_edits_refused(self):
        doc = declaration()
        digest = contract.prepare(doc, INV)["declarationSHA256"]
        for edits in (
            [{"id": 2, "valueIndex": 0}],
            [{"id": 1, "valueIndex": 0}, {"id": 1, "valueIndex": 2}],
            [{"id": 0xffffffff, "valueIndex": 0}],
            [{"id": 1, "valueIndex": -1}],
            [{"id": 1, "valueIndex": 1000001}],
            [{"id": 7, "valueIndex": 4}],
            [{"id": 7, "valueIndex": 1.0}],
            [{"id": True, "valueIndex": 0}],
            [{"id": 1, "valueIndex": True}],
            [{"id": 7, "valueIndex": 1, "frame": 0}],
            [],
        ):
            with self.subTest(edits=edits), self.assertRaises(ValueError):
                contract.plan(doc, INV, digest, edits)

    def test_declared_bounds_duplicates_type_and_json_shape(self):
        for changes in ({"id": 1}, {"id": -1}, {"id": 2**32}, {"discreteSteps": 1025},
                        {"defaultIndex": 4}, {"automatable": 1},
                        {"readOnly": True, "automatable": True},
                        {"opaqueState": "not supported"}):
            doc = declaration()
            doc["parameters"][0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                contract.prepare(doc, INV)
        doc = declaration()
        doc["addressScope"] = "per-channel"
        with self.assertRaises(ValueError):
            contract.prepare(doc, INV)
        doc = declaration()
        doc["parameters"] *= 129
        with self.assertRaises(ValueError):
            contract.prepare(doc, INV)
        for raw in (b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}', b'x'*(contract.MAX_INPUT+1)):
            with self.assertRaises(ValueError):
                contract.read_input(raw)

    def test_fixture_state_preview_exact_existing_half_and_other_authored_ordinals(self):
        states = [contract.fixture_gain_state_preview(i) for i in range(4)]
        self.assertEqual([x["stateHex"] for x in states], [(b"CSG1"+bytes((i,0,0,0))).hex() for i in range(1, 5)])
        self.assertEqual(bytes.fromhex(states[1]["stateHex"]), fixed_vst3_local.STATE)
        self.assertEqual([x["matchesExistingFixedCopyState"] for x in states], [False, True, False, False])
        self.assertEqual([x["linearGainNumerator"] for x in states], [1,2,3,4])
        for row in states:
            self.assertFalse(row["workerExecuted"])
            self.assertFalse(row["editControllerVerified"])
            self.assertFalse(row["grantsApproval"])
        for index in (True, 1.0, -1, 4):
            with self.assertRaises(ValueError):
                contract.fixture_gain_state_preview(index)

    def test_actual_cli_plan_refusal_and_fixed_preview(self):
        def invoke(*args, body=b""):
            return subprocess.run([sys.executable, "-B", str(ROOT/"audio_plugin_parameter_contract.py"), *args],
                                  input=body, capture_output=True, timeout=5, check=False)
        doc = declaration()
        result = invoke("prepare", INV, body=json.dumps(doc).encode())
        self.assertEqual(result.returncode, 0, result.stderr)
        declaration_sha = json.loads(result.stdout)["declarationSHA256"]
        body = json.dumps({"declaration": doc, "edits": [{"id":7,"valueIndex":1}]}).encode()
        planned = invoke("plan", INV, declaration_sha, body=body)
        self.assertEqual(planned.returncode, 0, planned.stderr)
        self.assertEqual(json.loads(planned.stdout)["changes"][0]["normalizedDenominator"], 3)
        malformed = invoke("plan", INV, declaration_sha, body=b'{"arbitrary":"/private/secret"}')
        self.assertEqual(malformed.returncode, 2)
        self.assertNotIn(b"/private", malformed.stdout)
        self.assertNotIn(b"/private", malformed.stderr)
        result = invoke("fixture-gain", "1")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["stateHex"], fixed_vst3_local.STATE.hex())


if __name__ == "__main__":
    unittest.main()
