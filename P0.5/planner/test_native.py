"""Native prefix-tree tests on LARGE GEMM; no execution or model service."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from protocol import ROOT,parse_reply,write
from binding import bind, BindingError, visible

def main():
    disk=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5/planner')
    disk.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=disk) as temp:
        os.chdir(temp)
        import compilot_utils as cu
        from tiralib.config import BaseConfig
        from tiralib.tiramisu import TiramisuProgram
        BaseConfig.base_config.workspace=temp
        src,=(ROOT/'dependencies/polybench-tiramisu').rglob('function_gemm_LARGE_generator.cpp')
        p=TiramisuProgram.init_server(src.read_text(),load_annotations=True,load_tree=True)
        _,_,ids=cu.annots_to_c_prog(p.annotations,True)
        evidence=[]
        def check(text):
            s,state,steps,calls,shape=bind(p,ids,parse_reply(text))
            assert len(calls)==len(steps)
            evidence.append(dict(text=text,canonical=str(s),shape=shape,steps=steps,calls=calls))
            return steps,state
        tiled,state=check('comp01.Tile2D(L1,L2,16,16)')
        inner=tiled[0]['bindings'][0]['role']+'.inner'
        t,state=check('comp01.Tile2D(L1,L2,16,16)+comp01.Unroll(@'+inner+',4)')
        assert t[1]['bindings'][0]['level']==3
        t,state=check('comp01.Interchange(L1,L2)+comp01.Unroll(@'+tiled[0]['bindings'][0]['role']+',4)')
        assert t[1]['bindings'][0]['level']==2
        assert t[0]['after']['comp01']['C_out']['levels'][1]['role']==tiled[0]['bindings'][1]['role']
        try:
            bind(p,ids,parse_reply('comp01.Tile2D(L1,L2,16,16)+comp99.Unroll(L7,4)'))
        except BindingError as err:
            assert err.outcome=='rebind_required'
            assert 'comp01' in str(err) and 'L4' in str(err)
            evidence.append(dict(error=str(err),steps=err.steps,calls=err.calls))
        else:
            raise AssertionError('unknown ID accepted')
        try:
            bind(p,ids,parse_reply('comp01.Parallelize(L1)'))
        except BindingError as err:
            assert err.outcome=='illegal' and err.calls[-1]['legality'] is False
            evidence.append(dict(error=str(err),steps=err.steps,calls=err.calls))
        else:
            raise AssertionError('reduction parallelized')
        write(ROOT/'P0.5/planner/native-test-evidence.json',evidence)
        os.chdir(disk)
    print('PASS actual LARGE GEMM prefix AST, tile/interchange lineage, failure state, native illegal')

if __name__=='__main__':
    main()

