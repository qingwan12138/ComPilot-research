// Original PolyBench allocation, flush, timer; call an arbitrary object's Halide argv ABI.
#define POLYBENCH_TIME 1
#include "polybench.h"
#include "polybench.c"
#include "HalideRuntime.h"
#include <dlfcn.h>
#include <sched.h>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>
#include <stdexcept>
#include <filesystem>
namespace fs=std::filesystem;
using std::string;
using std::vector;
const fs::path V="/root/ComPilot-research/feasibility-v1.1/P0.5/verify";
const fs::path D="/root/autodl-tmp/ComPilot-research/feasibility-v1.1/P0.5/verify";
string canonical(string k) {
    if(k=="jacobi2d") return "jacobi-2d";
    if(k=="seidel2d") return "seidel-2d";
    if(k=="fdtd_2d") return "fdtd-2d";
    return k;
}
void *symbol(const fs::path &path,const string &name){
    void *handle=dlopen(path.c_str(),RTLD_NOW|RTLD_LOCAL);
    if(!handle) throw std::runtime_error(dlerror());
    void *fn=dlsym(handle,name.c_str());
    if(!fn) throw std::runtime_error(dlerror());
    return fn;
}
void cpu_report(const char *path,int before,int after) {
    std::ofstream f(path);
    f<<"{\"main_cpu_before\":"<<before<<",\"main_cpu_after\":"<<after<<",\"kernel_start_unix\":"<<std::fixed<<polybench_t_start<<",\"kernel_end_unix\":"<<polybench_t_end<<",\"thread_cpus_after\":{";
    bool first=true;
    for(const auto &task:fs::directory_iterator("/proc/self/task")){
        std::ifstream in(task.path()/"stat"); string line,field;
        if(!std::getline(in,line)) continue;
        auto pos=line.rfind(')'); if(pos==string::npos) continue;
        std::istringstream stat(line.substr(pos+2));
        for(int n=3;n<=39;n++) stat>>field;
        if(!stat) continue;
        if(!first) f<<",";
        first=false; f<<"\""<<task.path().filename().string()<<"\":"<<std::stoi(field);
    }
    f<<"}}\n"; f.close();
    if(!f)throw std::runtime_error("could not write CPU report");
}
int main(int argc,char **argv) try {
    if(argc<4||argc>6) throw std::runtime_error("kernel size library [--original | --export file | --roundtrip file]");
    string k=canonical(argv[1]),size=argv[2],stem,line;
    std::ifstream specs(V/"specs.tsv"); vector<vector<int>> shapes;
    while(std::getline(specs,line)){
        std::istringstream row(line); string name,s,shape; row>>name>>s>>stem;
        if(k!=name || s!=size) continue;
        while(row>>shape){
            vector<int> dims; std::istringstream shape_stream(shape); string n;
            while(std::getline(shape_stream,n,'x')) dims.push_back(std::stoi(n));
            shapes.push_back(dims);
        }
        break;
    }
    if(shapes.empty()) throw std::runtime_error("unknown kernel/size");
    vector<halide_buffer_t> bufs(shapes.size());
    vector<vector<halide_dimension_t>> dimensions(shapes.size());
    vector<double*> data; vector<size_t> bytes;
    vector<void*> args;
    for(size_t i=0;i<shapes.size();i++){
        int stride=1;
        for(auto it=shapes[i].rbegin();it!=shapes[i].rend();++it){
            dimensions[i].push_back({0,*it,stride,0}); stride*=*it;
        }
        auto *ptr=(double*)polybench_alloc_data(stride,sizeof(double));
        bytes.push_back(size_t(stride)*sizeof(double)); data.push_back(ptr);
        bufs[i].host=(uint8_t*)ptr; bufs[i].dim=dimensions[i].data();
        bufs[i].dimensions=dimensions[i].size(); bufs[i].type={halide_type_float,64,1};
        args.push_back(&bufs[i]);
    }
    string mode=argc>4?argv[4]:"";
    bool heavy=size=="LARGE" && (k=="cholesky"||k=="ludcmp");
    if(!mode.empty() && mode!="--original" && mode!="--export" && mode!="--roundtrip") throw std::runtime_error("invalid mode");
    if((mode=="--export"||mode=="--roundtrip") && argc!=6) throw std::runtime_error("missing destination");
    if((mode.empty() || mode=="--roundtrip") && heavy){
        std::ifstream input(D/"cache"/(stem+".timing.bin"),std::ios::binary);
        if(!input) throw std::runtime_error("cannot open timing cache");
        for(size_t i=0;i<data.size();i++) if(!input.read((char*)data[i],bytes[i])) throw std::runtime_error("short timing cache");
        if(input.peek()!=EOF) throw std::runtime_error("trailing cache bytes");
    } else {
        auto init=(void(*)(double**))symbol(V/"bin"/(stem+"_init.so"),"initialize");
        init(data.data());
    }
    if(mode=="--export" || mode=="--roundtrip"){
        std::ofstream out(argv[5],std::ios::binary);
        for(size_t i=0;i<data.size();i++) out.write((char*)data[i],bytes[i]);
        out.close(); if(!out) throw std::runtime_error("serialization failure"); return 0;
    }
    auto kernel=(int(*)(void**))symbol(fs::absolute(argv[3]),stem+"_argv");
    int before=sched_getcpu();
    polybench_timer_start(); int rc=kernel(args.data()); polybench_timer_stop();
    int after=sched_getcpu();
    if(const char* report=getenv("P05_CPU_REPORT")) cpu_report(report,before,after);
    if(rc)throw std::runtime_error("candidate rc "+std::to_string(rc));
    std::printf("%.6f\n",(polybench_t_end-polybench_t_start)*1000);
    for(auto p:data) free(p);
    return 0;
} catch(const std::exception &e) { std::fprintf(stderr,"%s\n",e.what()); return 2; }
