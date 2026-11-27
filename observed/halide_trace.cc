#include <Halide.h>
#include <dlfcn.h>
#include <fstream>
#include <stdexcept>
void Halide::Module::compile(const std::map<Halide::OutputFileType, std::string>& outputs) const {
    using Map = std::map<Halide::OutputFileType,std::string>;
    using Compile = void (*)(const Halide::Module*, const Map&);
    auto next = reinterpret_cast<Compile>(dlsym(RTLD_NEXT, "_ZNK6Halide6Module7compileERKSt3mapINS_14OutputFileTypeENSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEESt4lessIS2_ESaISt4pairIKS2_S8_EEE"));
    if (!next) throw std::runtime_error("Halide trace symbol missing");
    auto extra=outputs;
    auto file=outputs.find(Halide::OutputFileType::object);
    if(file!=outputs.end()){
        std::ofstream(file->second+".target") << target().to_string() << "\n";
        extra[Halide::OutputFileType::llvm_assembly]=file->second+".ll";
        extra[Halide::OutputFileType::assembly]=file->second+".s";
        extra[Halide::OutputFileType::stmt]=file->second+".stmt";
    }
    next(this, extra);
}
