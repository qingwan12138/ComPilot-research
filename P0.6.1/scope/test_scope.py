"""Synthetic trees exercise branch ownership independently of program names."""
import unittest
from tiralib.tiramisu.tiramisu_tree import TiramisuTree
from scope_summary import scope_prompt


def make(rows):
    iterators = {}
    computations = {}
    ids = {}
    paths = {}
    for name,parent,comps in rows:
        paths[name] = paths.get(parent,[]) + [name]
        iterators[name] = dict(parent_iterator=parent,child_iterators=[],computations_list=comps,
                               lower_bound=0,upper_bound=32)
        if parent:
            iterators[parent]["child_iterators"].append(name)
        if comps:
            ids[f"comp{len(ids):02d}"] = comps
        for c in comps:
            computations[c] = dict(absolute_order=len(computations), iterators=paths[name])
    tree = TiramisuTree.from_annotations(dict(iterators=iterators,computations=computations))
    return tree,ids


class OwnershipTests(unittest.TestCase):
    def test_branch(self):
        tree,ids = make([("i",None,["x"]),("j","i",["y","z"]),("k","j",["a"]),("s","i",["b"])])
        text = scope_prompt(tree,ids)
        self.assertEqual(text,scope_prompt(tree,dict(reversed(list(ids.items())))))
        self.assertIn("L0 i[x,L0] parent=forest shared=comp00,comp01,comp02,comp03\n",text)
        self.assertIn("L1 j[y,L1] parent=i[x,L0] shared=comp01,comp02\n",text)
        self.assertIn("under i[x,L0]: j[y,L1]=comp01,comp02 | s[b,L1]=comp03",text)

    def test_multiple_roots(self):
        tree,ids=make([("p",None,["u"]),("q",None,[]),("r","q",["v"])])
        self.assertIn("under forest: p[u,L0]=comp00 | q[v,L0]=comp01",scope_prompt(tree,ids))

    def test_unbranched(self):
        tree,ids=make([("p",None,[]),("q","p",["u"])])
        text=scope_prompt(tree,ids)
        self.assertNotIn("Mutually exclusive",text)
        self.assertIn("L0 p[u,L0] parent=forest shared=comp00",text)
        self.assertIn("L1 q[u,L1] parent=p[u,L0] shared=comp00",text)


if __name__ == "__main__":
    unittest.main(verbosity=2)

