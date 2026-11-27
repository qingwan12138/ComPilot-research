"""Exercise proposal ordering without HTTP or kernel measurement."""
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main, mock
import tempfile

import formal_driver as driver
from semantics import DecisionError, DuplicateError, classify, parse_arm

def prop(dsl):
    return parse_arm("<schedule>"+dsl+"</schedule>", "Bprime")[0]

BASE = "comp00.Tile2D(L0,L1,4,8)"
TUNED = "comp00.Tile2D(L0,L1,4,16)"
EDIT = "comp00.Reverse(L0)"

class Decisions(TestCase):
    def test_bound_relations(self):
        base=prop(BASE)
        for current, dsl, sk, old, expected in [
            (None, BASE, "a", None, "NEW_SKELETON"),
            (base, TUNED, "a", "a", "TUNE_PARAMETERS"),
            (base, EDIT, "b", "a", "STRUCTURAL_MUTATE"),
            (base, "comp00.Tile2D(@i,@j,4,16)", "a", "a", "TUNE_PARAMETERS"),
        ]:
            with self.subTest(dsl=dsl):
                self.assertEqual(classify("Bprime", None, prop(dsl), current, sk, old), expected)
        for dsl in [BASE, "comp00.Tile2D(@i,@j,4,8)"]:
            with self.assertRaises(DuplicateError):
                classify("Bprime", None, prop(dsl), base, "a", "a")
        with self.assertRaises(DuplicateError):
            classify("Bprime", None, prop(EDIT), base, "b", "a", "same", "same")
        for label, dsl, sk in [("TUNE_PARAMETERS", EDIT, "b"),
                                ("NEW_SKELETON", TUNED, "a"),
                                ("STRUCTURAL_MUTATE", TUNED, "a")]:
            with self.assertRaises(DecisionError):
                classify("B",label,prop(dsl),base,sk,"a")
        for label in ("NEW_SKELETON", "STRUCTURAL_MUTATE"):
            self.assertEqual(classify("B",label,prop(EDIT),base,"b","a"),label)
        for raw in ("STOP","<schedule>STOP</schedule>"):
            p,d,_=parse_arm(raw,"Bprime")
            self.assertEqual(classify("Bprime",d,p,base,None,None),"STOP")

    def test_precheck_always_precedes_binding(self):
        backend=SimpleNamespace(p=SimpleNamespace(tree=None),ids={},
                record_reject=lambda folder,dsl,status,reason: dict(outcome=status,feedback=reason))
        state=dict(arm="B", current=None, seen=[])
        for declaration in ("TUNE_PARAMETERS", "STRUCTURAL_MUTATE", "MISSING"):
            with mock.patch.object(driver,"bind",side_effect=AssertionError("native call")) as binder, mock.patch.object(driver,"snapshot",return_value={}):
                row=driver.candidate(backend,None,"Decision: "+declaration+"\n<schedule>"+BASE+"</schedule>",state)
                self.assertEqual(row["record"]["outcome"],"decision_invalid")
                self.assertFalse(row["explicit_correct"])
                self.assertEqual(row["prefix_calls"],[])
                binder.assert_not_called()

    def test_postbind_mismatch_and_duplicate(self):
        backend=SimpleNamespace(p=SimpleNamespace(tree=None), ids={},
                record_reject=lambda folder,dsl,status,reason: dict(outcome=status,feedback=reason))
        state=dict(arm="B",current=BASE,current_skeleton=driver.digest(["tile"]),seen=[])
        for arm, label, dsl, shape, expected in [
            ("B", "TUNE_PARAMETERS", EDIT, ["reverse"], "decision_invalid"),
            ("B", "STRUCTURAL_MUTATE", TUNED, ["tile"], "decision_invalid"),
            ("Bprime", None, "comp00.Tile2D(@i,@j,4,8)", ["tile"], "duplicate")]:
            state["arm"]=arm
            wire=("Decision: "+label+"\n" if label else "")+"<schedule>"+dsl+"</schedule>"
            with mock.patch.object(driver,"bind",return_value=("native",{},[],[{"legality":True}],shape)),mock.patch.object(driver,"snapshot",return_value={}):
                row=driver.candidate(backend,None,wire,state)
                self.assertEqual(row["record"]["outcome"],expected)
                self.assertEqual(len(row["prefix_calls"]),1)

    def test_optional_declaration_has_no_effect(self):
        for tag in ("TUNE_PARAMETERS", "invented_label", "NEW_SKELETON"):
            p,d,raw=parse_arm("Decision: "+tag+"\n<schedule>"+BASE+"</schedule>", "Bprime")
            self.assertTrue(raw)
            self.assertEqual(classify("Bprime",d,p,None,"a",None),"NEW_SKELETON")
        p,d,_=parse_arm("Decision: STOP\n<schedule>"+BASE+"</schedule>", "Bprime")
        with self.assertRaises(DecisionError):
            classify("Bprime",d,p,None,"a",None)

    def test_bprime_history(self):
        state=dict(arm="Bprime",analysis="own analysis",current=None,history=[[BASE,"ran",1,1]],feedback="verified",derived_decision="TUNE_PARAMETERS",active_decision="NEW_SKELETON")
        user=driver.next_content("initial",state)
        self.assertTrue(all(tag not in user for tag in ("NEW_SKELETON","STRUCTURAL_MUTATE","TUNE_PARAMETERS")))

if __name__=="__main__":
    main()
