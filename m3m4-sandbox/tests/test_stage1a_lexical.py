import json
from pathlib import Path
import unittest
from unittest.mock import patch

from phase2_stage1a import lexical
from scripts.replay_stage1a_lexical import archive_stages

ROOT = Path(__file__).resolve().parents[1]
IDS = tuple(f"comp{i:02d}" for i in range(6))


def parse(raw, **kwargs):
    return lexical.parse_reply(raw, enabled=True, computation_ids=IDS, **kwargs)


class LexicalTests(unittest.TestCase):
    def test_disabled_verbatim(self):
        raw = " \r\nNEW_SKELETON\r\n<schedule>comp00.Reverse(L0)</schedule>  "
        with patch.object(lexical.protocol, "parse_reply", wraps=lexical.protocol.parse_reply) as parser:
            result = lexical.parse_reply(raw)
            parser.assert_called_once_with(raw)
        self.assertEqual(result.proposal.decision, "NEW_SKELETON")

    def test_stage0_exact(self):
        audit = json.loads(next(ROOT.glob("phase1-*/reports/*stage0*.json")).read_text(encoding="utf8"))
        recovered = 0
        for row in audit["lexical"]["rows"]:
            with self.subTest(run=row["run"], p=row["p"]):
                if "normalized" in row:
                    result = parse(row["raw"], finish_reason=row["finish_reason"])
                    self.assertEqual(result.canonical_schedule, row["normalized"])
                    self.assertEqual(result.status, "LEXICALLY_RECOVERED")
                    self.assertEqual(parse(result.canonical_schedule).canonical_schedule, result.canonical_schedule)
                    recovered += 1
                else:
                    with self.assertRaises(ValueError):
                        parse(row["raw"], finish_reason=row["finish_reason"])
        self.assertEqual(recovered, 53)

    def test_controls(self):
        a = "comp01.Parallelize(L0)"
        for body in (a + "</schedule><schedule>" + a, "comp01.Fuse(L0)", "comp01.Parallelize(L3)",
                     "comp01.Tile2D(L0,L1,4)", "comp01.Merge(L0)", "comp91.Parallelize(L0)",
                     a + "+", a + "+Reverse(L1)", a + "..."):
            with self.subTest(body=body), self.assertRaises(ValueError):
                parse("<schedule>" + body + "</schedule>")
        with self.assertRaises(ValueError):
            parse("<schedule>" + a + "</schedule>", finish_reason="length")

    def test_decisions_and_ambiguity(self):
        body = "comp01.Parallelize(L0);comp01.Reverse(L1)"
        self.assertEqual(parse("STRUCTURAL_MUTATE\n<schedule>" + body + "</schedule>").proposal.decision,
                         "STRUCTURAL_MUTATE")
        for outside in ("STOP\n", "NEW_SKELETON\nTUNE_PARAMETERS\n", "another: comp01.Reverse(L1)\n"):
            with self.assertRaises(ValueError):
                parse(outside + "<schedule>" + body + "</schedule>")


    def test_receipt_binding_and_native_are_separate(self):
        rows = json.loads(next(ROOT.glob("phase1-*/reports/*stage0*.json")).read_text(encoding="utf8"))["lexical"]
        statuses = set()
        for row in rows["rows"]:
            if "normalized" not in row:
                continue
            server = rows["server_sha256"][row["run"]]
            result = parse(row["raw"])
            stages = archive_stages(result, run=row["run"], proposal_id=row["p"], server_sha256=server)
            statuses.add(stages[-1])
            mismatched = archive_stages(result, run=row["run"], proposal_id=row["p"], server_sha256="0"*64)
            self.assertEqual(mismatched, ("LEXICALLY_RECOVERED",))
        self.assertEqual(statuses, {"LEXICALLY_RECOVERED", "BINDING_ACCEPTED", "NATIVELY_CERTIFIED"})


    def test_authenticated_runtime_receipts(self):
        import hashlib
        from dataclasses import asdict

        digest = "c" * 64
        scope = lexical.ReceiptContext("3mm", "MEDIUM", digest, digest, digest, digest, "host", "/bin/server")
        result = parse("comp01.Reverse(L0);comp01.Reverse(L1)")
        steps, calls = [], []
        for i, a in enumerate(result.proposal.actions, 1):
            native = "+".join(k.render() for k in result.proposal.actions[:i])
            calls.append(dict(operation="legality", schedule=native, legality=True, legality_dsl=native, isl_ast="AST"))
            steps.append(dict(step=i, action=a.render(), before={"n": i-1}, after={"n": i},
                              canonical_prefix=native, witness_ast="AST", native_call_indices=[i-1],
                              bindings=[{"role": "loop"}], affected_computations=["c"], native_action=a.render()))
        receipt = dict(context=asdict(scope), proposal_dsl=result.canonical_schedule, steps=steps, calls=calls,
                       canonical=native)
        def stages(trusted=None):
            blob = json.dumps(receipt).encode()
            return lexical.receipt_stages(result, expected_context=scope, receipt_bytes=blob,
                                          trusted_sha256=trusted or hashlib.sha256(blob).hexdigest())
        self.assertEqual(stages()[-1], "BINDING_ACCEPTED")
        receipt["native_process"] = dict(argv=["/bin/server", "legality", native], rc=0,
                                         stdout='{"success":1,"legality":1}', server_sha256=digest)
        self.assertEqual(stages()[-1], "NATIVELY_CERTIFIED")
        receipt["native_process"]["argv"][-1] = "foreign"
        self.assertEqual(stages()[-1], "BINDING_ACCEPTED")
        self.assertEqual(stages("0"*64)[-1], "LEXICALLY_RECOVERED")
        receipt["context"]["kernel"] = "foreign"
        self.assertEqual(stages()[-1], "LEXICALLY_RECOVERED")
        receipt["context"]["kernel"] = "3mm"
        receipt["proposal_dsl"] = "comp01.Reverse(L0)"
        self.assertEqual(stages()[-1], "LEXICALLY_RECOVERED")
        receipt["proposal_dsl"] = result.canonical_schedule
        calls[0]["legality"] = False
        self.assertEqual(stages()[-1], "LEXICALLY_RECOVERED")
        calls[0]["legality"] = True
        for key, value in (("status", "FAILED"), ("finish_reason", "length"), ("truncated", True)):
            receipt[key] = value
            self.assertEqual(stages()[-1], "LEXICALLY_RECOVERED")
            del receipt[key]
        steps.pop()
        self.assertEqual(stages()[-1], "LEXICALLY_RECOVERED")
