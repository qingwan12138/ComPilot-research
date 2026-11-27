import json,os,sys
from pathlib import Path
from protocol import ROOT,parse_reply
from binding import bind,BindingError
import compilot_utils as cu
from tiralib.config import BaseConfig
from tiralib.tiramisu import TiramisuProgram
D=Path('/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.6-final/vg')
def load(kernel):
    directory=D/('server_'+kernel)
    directory.mkdir(exist_ok=True,parents=True)
    os.chdir(directory)
    BaseConfig.base_config.workspace=str(directory)
    src=(Path(__file__).resolve().parent/'vg_fixture_generator.cpp' if kernel=='fixture' else next((ROOT/'dependencies/polybench-tiramisu').rglob('function_'+kernel+'_LARGE_generator.cpp')))
    program=TiramisuProgram.init_server(src.read_text(),load_annotations=True,load_tree=True)
    _,_,ids=cu.annots_to_c_prog(program.annotations,True)
    print(kernel,ids,flush=True)
    return program,ids

def try_one(p,ids,dsl):
    try:
        s,state,steps,calls,_=bind(p,ids,parse_reply(dsl))
        print("OK",dsl,str(s),flush=True)
        return dict(dsl=dsl,outcome="ok",schedule=str(s),steps=steps,calls=calls,state=state)
    except BindingError as e:
        print(e.outcome,dsl,str(e).splitlines()[0],flush=True)
        return dict(dsl=dsl,outcome=e.outcome,reason=str(e),steps=e.steps,calls=e.calls,state=e.state)
if __name__=="__main__":
    kernel=sys.argv[1]
    p,ids=load(kernel)
    res=[try_one(p,ids,s) for s in sys.argv[2:]]
    (D/f"probe-{kernel}.json").write_text(json.dumps(res,indent=1))

