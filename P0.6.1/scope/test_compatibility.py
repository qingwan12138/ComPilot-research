"""Compare actual request scopes and check unmapped descendants under shared ancestors."""
import hashlib
import json
from pathlib import Path
import subprocess
import unittest

from scope_summary import scope_prompt
from scope_summary_v1 import scope_prompt as original
from test_scope import make
from tiralib.tiramisu.tiramisu_tree import TiramisuTree

HERE=Path(__file__).resolve().parent

class Compatibility(unittest.TestCase):
    def test_unmapped_descendants(self):
        tree,_=make([("r",None,["parent"]),("p","r",["hidden"]),("q","r",["visible"])])
        ids={"comp00":["parent"],"comp01":["visible"]}
        text=scope_prompt(tree,ids)
        self.assertIn("parent=forest shared=comp00,comp01 unmapped/not selectable=hidden",text)
        self.assertIn("p[hidden,L1]=(none) unmapped/not selectable=hidden | q[visible,L1]=comp01",text)
        self.assertIn("cannot be named as a DSL action target",text)
        with self.assertRaises(ValueError):
            original(tree,ids)
        with self.assertRaises(ValueError):
            scope_prompt(tree,dict(ids,comp02=["unknown"]))

    def test_recorded_http(self):
        audit=[]
        for run in sorted((HERE.parent/"formal").glob("P061-*-LARGE-s11")):
            data=json.loads((run/"program.json").read_text())
            tree=TiramisuTree.from_annotations(data["annotations"])
            expected=scope_prompt(tree,data["ids"])
            self.assertEqual(expected.encode(),original(tree,data["ids"]).encode())
            files=sorted(run.glob("q*.json.zst"))
            self.assertTrue(files)
            for path in files:
                event=json.loads(subprocess.check_output(["/root/miniconda3/bin/zstd","-dc",str(path)]))
                texts=[m["content"] for m in event["request"]["messages"]]
                found=sum(t.count(expected) for t in texts)
                self.assertGreaterEqual(found,1,(run.name,path.name))
                audit.append(dict(run=run.name,receipt=path.name,copies=found,
                   receipt_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                   scope_sha256=hashlib.sha256(expected.encode()).hexdigest()))
        self.assertEqual(len({r["run"] for r in audit}),4)
        (HERE/"coverage"/"formal-http-audit.json").write_text(json.dumps(audit,indent=2)+"\n")
if __name__=="__main__":
    unittest.main(verbosity=2)

