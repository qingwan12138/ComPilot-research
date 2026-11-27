; ModuleID = 'dependencies/polybench-c-4.2.1-beta/stencils/jacobi-2d/jacobi-2d.c'
source_filename = "dependencies/polybench-c-4.2.1-beta/stencils/jacobi-2d/jacobi-2d.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-f80:128-n8:16:32:64-S128"
target triple = "x86_64-pc-linux-gnu"

%struct._IO_FILE = type { i32, i8*, i8*, i8*, i8*, i8*, i8*, i8*, i8*, i8*, i8*, i8*, %struct._IO_marker*, %struct._IO_FILE*, i32, i32, i64, i16, i8, [1 x i8], i8*, i64, %struct._IO_codecvt*, %struct._IO_wide_data*, %struct._IO_FILE*, i8*, i64, i32, [20 x i8] }
%struct._IO_marker = type opaque
%struct._IO_codecvt = type opaque
%struct._IO_wide_data = type opaque

@stderr = external local_unnamed_addr global %struct._IO_FILE*, align 8
@.str.1 = private unnamed_addr constant [23 x i8] c"==BEGIN DUMP_ARRAYS==\0A\00", align 1
@.str.2 = private unnamed_addr constant [15 x i8] c"begin dump: %s\00", align 1
@.str.3 = private unnamed_addr constant [2 x i8] c"A\00", align 1
@.str.5 = private unnamed_addr constant [8 x i8] c"%0.2lf \00", align 1
@.str.6 = private unnamed_addr constant [17 x i8] c"\0Aend   dump: %s\0A\00", align 1
@.str.7 = private unnamed_addr constant [23 x i8] c"==END   DUMP_ARRAYS==\0A\00", align 1

; Function Attrs: nounwind uwtable
define dso_local i32 @main(i32 noundef %0, i8** nocapture noundef readonly %1) local_unnamed_addr #0 {
  %3 = tail call i8* @polybench_alloc_data(i64 noundef 62500, i32 noundef 8) #7
  %4 = tail call i8* @polybench_alloc_data(i64 noundef 62500, i32 noundef 8) #7
  %5 = bitcast i8* %3 to [250 x double]*
  %6 = bitcast i8* %4 to [250 x double]*
  br label %7

7:                                                ; preds = %83, %2
  %8 = phi i64 [ 0, %2 ], [ %84, %83 ]
  %9 = mul nuw nsw i64 %8, 2000
  %10 = add nuw i64 %9, 2000
  %11 = trunc i64 %8 to i32
  %12 = sitofp i32 %11 to double
  %13 = getelementptr i8, i8* %4, i64 %10
  %14 = getelementptr i8, i8* %4, i64 %9
  %15 = getelementptr i8, i8* %3, i64 %10
  %16 = getelementptr i8, i8* %3, i64 %9
  %17 = icmp ult i8* %16, %13
  %18 = icmp ult i8* %14, %15
  %19 = and i1 %17, %18
  br i1 %19, label %54, label %20

20:                                               ; preds = %7
  %21 = insertelement <4 x double> poison, double %12, i64 0
  %22 = shufflevector <4 x double> %21, <4 x double> poison, <4 x i32> zeroinitializer
  br label %23

23:                                               ; preds = %23, %20
  %24 = phi i64 [ 0, %20 ], [ %51, %23 ]
  %25 = phi <4 x i32> [ <i32 0, i32 1, i32 2, i32 3>, %20 ], [ %52, %23 ]
  %26 = add <4 x i32> %25, <i32 2, i32 2, i32 2, i32 2>
  %27 = sitofp <4 x i32> %26 to <4 x double>
  %28 = call <4 x double> @llvm.fmuladd.v4f64(<4 x double> %22, <4 x double> %27, <4 x double> <double 2.000000e+00, double 2.000000e+00, double 2.000000e+00, double 2.000000e+00>)
  %29 = fdiv <4 x double> %28, <double 2.500000e+02, double 2.500000e+02, double 2.500000e+02, double 2.500000e+02>
  %30 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %8, i64 %24
  %31 = bitcast double* %30 to <4 x double>*
  store <4 x double> %29, <4 x double>* %31, align 8, !tbaa !6, !alias.scope !10, !noalias !13
  %32 = add <4 x i32> %25, <i32 3, i32 3, i32 3, i32 3>
  %33 = sitofp <4 x i32> %32 to <4 x double>
  %34 = call <4 x double> @llvm.fmuladd.v4f64(<4 x double> %22, <4 x double> %33, <4 x double> <double 3.000000e+00, double 3.000000e+00, double 3.000000e+00, double 3.000000e+00>)
  %35 = fdiv <4 x double> %34, <double 2.500000e+02, double 2.500000e+02, double 2.500000e+02, double 2.500000e+02>
  %36 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %8, i64 %24
  %37 = bitcast double* %36 to <4 x double>*
  store <4 x double> %35, <4 x double>* %37, align 8, !tbaa !6, !alias.scope !13
  %38 = or i64 %24, 4
  %39 = add <4 x i32> %25, <i32 6, i32 6, i32 6, i32 6>
  %40 = sitofp <4 x i32> %39 to <4 x double>
  %41 = call <4 x double> @llvm.fmuladd.v4f64(<4 x double> %22, <4 x double> %40, <4 x double> <double 2.000000e+00, double 2.000000e+00, double 2.000000e+00, double 2.000000e+00>)
  %42 = fdiv <4 x double> %41, <double 2.500000e+02, double 2.500000e+02, double 2.500000e+02, double 2.500000e+02>
  %43 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %8, i64 %38
  %44 = bitcast double* %43 to <4 x double>*
  store <4 x double> %42, <4 x double>* %44, align 8, !tbaa !6, !alias.scope !10, !noalias !13
  %45 = add <4 x i32> %25, <i32 7, i32 7, i32 7, i32 7>
  %46 = sitofp <4 x i32> %45 to <4 x double>
  %47 = call <4 x double> @llvm.fmuladd.v4f64(<4 x double> %22, <4 x double> %46, <4 x double> <double 3.000000e+00, double 3.000000e+00, double 3.000000e+00, double 3.000000e+00>)
  %48 = fdiv <4 x double> %47, <double 2.500000e+02, double 2.500000e+02, double 2.500000e+02, double 2.500000e+02>
  %49 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %8, i64 %38
  %50 = bitcast double* %49 to <4 x double>*
  store <4 x double> %48, <4 x double>* %50, align 8, !tbaa !6, !alias.scope !13
  %51 = add nuw nsw i64 %24, 8
  %52 = add <4 x i32> %25, <i32 8, i32 8, i32 8, i32 8>
  %53 = icmp eq i64 %51, 248
  br i1 %53, label %54, label %23, !llvm.loop !15

54:                                               ; preds = %23, %7
  %55 = phi i64 [ 0, %7 ], [ 248, %23 ]
  br label %56

56:                                               ; preds = %56, %54
  %57 = phi i64 [ %55, %54 ], [ %81, %56 ]
  %58 = trunc i64 %57 to i32
  %59 = add i32 %58, 2
  %60 = sitofp i32 %59 to double
  %61 = tail call double @llvm.fmuladd.f64(double %12, double %60, double 2.000000e+00) #7
  %62 = fdiv double %61, 2.500000e+02
  %63 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %8, i64 %57
  store double %62, double* %63, align 8, !tbaa !6
  %64 = add i32 %58, 3
  %65 = sitofp i32 %64 to double
  %66 = tail call double @llvm.fmuladd.f64(double %12, double %65, double 3.000000e+00) #7
  %67 = fdiv double %66, 2.500000e+02
  %68 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %8, i64 %57
  store double %67, double* %68, align 8, !tbaa !6
  %69 = or i64 %57, 1
  %70 = trunc i64 %69 to i32
  %71 = add i32 %70, 2
  %72 = sitofp i32 %71 to double
  %73 = tail call double @llvm.fmuladd.f64(double %12, double %72, double 2.000000e+00) #7
  %74 = fdiv double %73, 2.500000e+02
  %75 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %8, i64 %69
  store double %74, double* %75, align 8, !tbaa !6
  %76 = add i32 %70, 3
  %77 = sitofp i32 %76 to double
  %78 = tail call double @llvm.fmuladd.f64(double %12, double %77, double 3.000000e+00) #7
  %79 = fdiv double %78, 2.500000e+02
  %80 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %8, i64 %69
  store double %79, double* %80, align 8, !tbaa !6
  %81 = add nuw nsw i64 %57, 2
  %82 = icmp eq i64 %81, 250
  br i1 %82, label %83, label %56, !llvm.loop !18

83:                                               ; preds = %56
  %84 = add nuw nsw i64 %8, 1
  %85 = icmp eq i64 %84, 250
  br i1 %85, label %86, label %7, !llvm.loop !19

86:                                               ; preds = %83
  tail call void (...) @polybench_timer_start() #7
  br label %87

87:                                               ; preds = %397, %86
  %88 = phi i32 [ 0, %86 ], [ %398, %397 ]
  br label %89

89:                                               ; preds = %240, %87
  %90 = phi i64 [ %242, %240 ], [ 0, %87 ]
  %91 = phi i64 [ %93, %240 ], [ 1, %87 ]
  %92 = mul nuw nsw i64 %90, 2000
  %93 = add nuw nsw i64 %91, 1
  %94 = add nsw i64 %91, -1
  %95 = add i64 %92, 5992
  %96 = getelementptr i8, i8* %3, i64 %95
  %97 = or i64 %92, 8
  %98 = getelementptr i8, i8* %3, i64 %97
  %99 = add i64 %92, 3992
  %100 = getelementptr i8, i8* %4, i64 %99
  %101 = add i64 %92, 2008
  %102 = getelementptr i8, i8* %4, i64 %101
  %103 = icmp ult i8* %102, %96
  %104 = icmp ult i8* %98, %100
  %105 = and i1 %103, %104
  br i1 %105, label %200, label %106

106:                                              ; preds = %89, %106
  %107 = phi i64 [ %198, %106 ], [ 0, %89 ]
  %108 = or i64 %107, 1
  %109 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %91, i64 %108
  %110 = bitcast double* %109 to <4 x double>*
  %111 = load <4 x double>, <4 x double>* %110, align 8, !tbaa !6, !alias.scope !20
  %112 = getelementptr inbounds double, double* %109, i64 4
  %113 = bitcast double* %112 to <4 x double>*
  %114 = load <4 x double>, <4 x double>* %113, align 8, !tbaa !6, !alias.scope !20
  %115 = getelementptr inbounds double, double* %109, i64 8
  %116 = bitcast double* %115 to <4 x double>*
  %117 = load <4 x double>, <4 x double>* %116, align 8, !tbaa !6, !alias.scope !20
  %118 = getelementptr inbounds double, double* %109, i64 12
  %119 = bitcast double* %118 to <4 x double>*
  %120 = load <4 x double>, <4 x double>* %119, align 8, !tbaa !6, !alias.scope !20
  %121 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %91, i64 %107
  %122 = bitcast double* %121 to <4 x double>*
  %123 = load <4 x double>, <4 x double>* %122, align 8, !tbaa !6, !alias.scope !20
  %124 = getelementptr inbounds double, double* %121, i64 4
  %125 = bitcast double* %124 to <4 x double>*
  %126 = load <4 x double>, <4 x double>* %125, align 8, !tbaa !6, !alias.scope !20
  %127 = getelementptr inbounds double, double* %121, i64 8
  %128 = bitcast double* %127 to <4 x double>*
  %129 = load <4 x double>, <4 x double>* %128, align 8, !tbaa !6, !alias.scope !20
  %130 = getelementptr inbounds double, double* %121, i64 12
  %131 = bitcast double* %130 to <4 x double>*
  %132 = load <4 x double>, <4 x double>* %131, align 8, !tbaa !6, !alias.scope !20
  %133 = fadd <4 x double> %111, %123
  %134 = fadd <4 x double> %114, %126
  %135 = fadd <4 x double> %117, %129
  %136 = fadd <4 x double> %120, %132
  %137 = or i64 %107, 2
  %138 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %91, i64 %137
  %139 = bitcast double* %138 to <4 x double>*
  %140 = load <4 x double>, <4 x double>* %139, align 8, !tbaa !6, !alias.scope !20
  %141 = getelementptr inbounds double, double* %138, i64 4
  %142 = bitcast double* %141 to <4 x double>*
  %143 = load <4 x double>, <4 x double>* %142, align 8, !tbaa !6, !alias.scope !20
  %144 = getelementptr inbounds double, double* %138, i64 8
  %145 = bitcast double* %144 to <4 x double>*
  %146 = load <4 x double>, <4 x double>* %145, align 8, !tbaa !6, !alias.scope !20
  %147 = getelementptr inbounds double, double* %138, i64 12
  %148 = bitcast double* %147 to <4 x double>*
  %149 = load <4 x double>, <4 x double>* %148, align 8, !tbaa !6, !alias.scope !20
  %150 = fadd <4 x double> %133, %140
  %151 = fadd <4 x double> %134, %143
  %152 = fadd <4 x double> %135, %146
  %153 = fadd <4 x double> %136, %149
  %154 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %93, i64 %108
  %155 = bitcast double* %154 to <4 x double>*
  %156 = load <4 x double>, <4 x double>* %155, align 8, !tbaa !6, !alias.scope !20
  %157 = getelementptr inbounds double, double* %154, i64 4
  %158 = bitcast double* %157 to <4 x double>*
  %159 = load <4 x double>, <4 x double>* %158, align 8, !tbaa !6, !alias.scope !20
  %160 = getelementptr inbounds double, double* %154, i64 8
  %161 = bitcast double* %160 to <4 x double>*
  %162 = load <4 x double>, <4 x double>* %161, align 8, !tbaa !6, !alias.scope !20
  %163 = getelementptr inbounds double, double* %154, i64 12
  %164 = bitcast double* %163 to <4 x double>*
  %165 = load <4 x double>, <4 x double>* %164, align 8, !tbaa !6, !alias.scope !20
  %166 = fadd <4 x double> %150, %156
  %167 = fadd <4 x double> %151, %159
  %168 = fadd <4 x double> %152, %162
  %169 = fadd <4 x double> %153, %165
  %170 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %94, i64 %108
  %171 = bitcast double* %170 to <4 x double>*
  %172 = load <4 x double>, <4 x double>* %171, align 8, !tbaa !6, !alias.scope !20
  %173 = getelementptr inbounds double, double* %170, i64 4
  %174 = bitcast double* %173 to <4 x double>*
  %175 = load <4 x double>, <4 x double>* %174, align 8, !tbaa !6, !alias.scope !20
  %176 = getelementptr inbounds double, double* %170, i64 8
  %177 = bitcast double* %176 to <4 x double>*
  %178 = load <4 x double>, <4 x double>* %177, align 8, !tbaa !6, !alias.scope !20
  %179 = getelementptr inbounds double, double* %170, i64 12
  %180 = bitcast double* %179 to <4 x double>*
  %181 = load <4 x double>, <4 x double>* %180, align 8, !tbaa !6, !alias.scope !20
  %182 = fadd <4 x double> %166, %172
  %183 = fadd <4 x double> %167, %175
  %184 = fadd <4 x double> %168, %178
  %185 = fadd <4 x double> %169, %181
  %186 = fmul <4 x double> %182, <double 2.000000e-01, double 2.000000e-01, double 2.000000e-01, double 2.000000e-01>
  %187 = fmul <4 x double> %183, <double 2.000000e-01, double 2.000000e-01, double 2.000000e-01, double 2.000000e-01>
  %188 = fmul <4 x double> %184, <double 2.000000e-01, double 2.000000e-01, double 2.000000e-01, double 2.000000e-01>
  %189 = fmul <4 x double> %185, <double 2.000000e-01, double 2.000000e-01, double 2.000000e-01, double 2.000000e-01>
  %190 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %91, i64 %108
  %191 = bitcast double* %190 to <4 x double>*
  store <4 x double> %186, <4 x double>* %191, align 8, !tbaa !6, !alias.scope !23, !noalias !20
  %192 = getelementptr inbounds double, double* %190, i64 4
  %193 = bitcast double* %192 to <4 x double>*
  store <4 x double> %187, <4 x double>* %193, align 8, !tbaa !6, !alias.scope !23, !noalias !20
  %194 = getelementptr inbounds double, double* %190, i64 8
  %195 = bitcast double* %194 to <4 x double>*
  store <4 x double> %188, <4 x double>* %195, align 8, !tbaa !6, !alias.scope !23, !noalias !20
  %196 = getelementptr inbounds double, double* %190, i64 12
  %197 = bitcast double* %196 to <4 x double>*
  store <4 x double> %189, <4 x double>* %197, align 8, !tbaa !6, !alias.scope !23, !noalias !20
  %198 = add nuw i64 %107, 16
  %199 = icmp eq i64 %198, 240
  br i1 %199, label %200, label %106, !llvm.loop !25

200:                                              ; preds = %106, %89
  %201 = phi i64 [ 1, %89 ], [ 241, %106 ]
  br label %202

202:                                              ; preds = %202, %200
  %203 = phi i64 [ %201, %200 ], [ %227, %202 ]
  %204 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %91, i64 %203
  %205 = load double, double* %204, align 8, !tbaa !6
  %206 = add nsw i64 %203, -1
  %207 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %91, i64 %206
  %208 = load double, double* %207, align 8, !tbaa !6
  %209 = fadd double %205, %208
  %210 = add nuw nsw i64 %203, 1
  %211 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %91, i64 %210
  %212 = load double, double* %211, align 8, !tbaa !6
  %213 = fadd double %209, %212
  %214 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %93, i64 %203
  %215 = load double, double* %214, align 8, !tbaa !6
  %216 = fadd double %213, %215
  %217 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %94, i64 %203
  %218 = load double, double* %217, align 8, !tbaa !6
  %219 = fadd double %216, %218
  %220 = fmul double %219, 2.000000e-01
  %221 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %91, i64 %203
  store double %220, double* %221, align 8, !tbaa !6
  %222 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %91, i64 %210
  %223 = load double, double* %222, align 8, !tbaa !6
  %224 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %91, i64 %203
  %225 = load double, double* %224, align 8, !tbaa !6
  %226 = fadd double %223, %225
  %227 = add nuw nsw i64 %203, 2
  %228 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %91, i64 %227
  %229 = load double, double* %228, align 8, !tbaa !6
  %230 = fadd double %226, %229
  %231 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %93, i64 %210
  %232 = load double, double* %231, align 8, !tbaa !6
  %233 = fadd double %230, %232
  %234 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %94, i64 %210
  %235 = load double, double* %234, align 8, !tbaa !6
  %236 = fadd double %233, %235
  %237 = fmul double %236, 2.000000e-01
  %238 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %91, i64 %210
  store double %237, double* %238, align 8, !tbaa !6
  %239 = icmp eq i64 %227, 249
  br i1 %239, label %240, label %202, !llvm.loop !26

240:                                              ; preds = %202
  %241 = icmp eq i64 %93, 249
  %242 = add i64 %90, 1
  br i1 %241, label %243, label %89, !llvm.loop !27

243:                                              ; preds = %240, %394
  %244 = phi i64 [ %396, %394 ], [ 0, %240 ]
  %245 = phi i64 [ %247, %394 ], [ 1, %240 ]
  %246 = mul nuw nsw i64 %244, 2000
  %247 = add nuw nsw i64 %245, 1
  %248 = add nsw i64 %245, -1
  %249 = add i64 %246, 5992
  %250 = getelementptr i8, i8* %4, i64 %249
  %251 = or i64 %246, 8
  %252 = getelementptr i8, i8* %4, i64 %251
  %253 = add i64 %246, 3992
  %254 = getelementptr i8, i8* %3, i64 %253
  %255 = add i64 %246, 2008
  %256 = getelementptr i8, i8* %3, i64 %255
  %257 = icmp ult i8* %256, %250
  %258 = icmp ult i8* %252, %254
  %259 = and i1 %257, %258
  br i1 %259, label %354, label %260

260:                                              ; preds = %243, %260
  %261 = phi i64 [ %352, %260 ], [ 0, %243 ]
  %262 = or i64 %261, 1
  %263 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %245, i64 %262
  %264 = bitcast double* %263 to <4 x double>*
  %265 = load <4 x double>, <4 x double>* %264, align 8, !tbaa !6, !alias.scope !28
  %266 = getelementptr inbounds double, double* %263, i64 4
  %267 = bitcast double* %266 to <4 x double>*
  %268 = load <4 x double>, <4 x double>* %267, align 8, !tbaa !6, !alias.scope !28
  %269 = getelementptr inbounds double, double* %263, i64 8
  %270 = bitcast double* %269 to <4 x double>*
  %271 = load <4 x double>, <4 x double>* %270, align 8, !tbaa !6, !alias.scope !28
  %272 = getelementptr inbounds double, double* %263, i64 12
  %273 = bitcast double* %272 to <4 x double>*
  %274 = load <4 x double>, <4 x double>* %273, align 8, !tbaa !6, !alias.scope !28
  %275 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %245, i64 %261
  %276 = bitcast double* %275 to <4 x double>*
  %277 = load <4 x double>, <4 x double>* %276, align 8, !tbaa !6, !alias.scope !28
  %278 = getelementptr inbounds double, double* %275, i64 4
  %279 = bitcast double* %278 to <4 x double>*
  %280 = load <4 x double>, <4 x double>* %279, align 8, !tbaa !6, !alias.scope !28
  %281 = getelementptr inbounds double, double* %275, i64 8
  %282 = bitcast double* %281 to <4 x double>*
  %283 = load <4 x double>, <4 x double>* %282, align 8, !tbaa !6, !alias.scope !28
  %284 = getelementptr inbounds double, double* %275, i64 12
  %285 = bitcast double* %284 to <4 x double>*
  %286 = load <4 x double>, <4 x double>* %285, align 8, !tbaa !6, !alias.scope !28
  %287 = fadd <4 x double> %265, %277
  %288 = fadd <4 x double> %268, %280
  %289 = fadd <4 x double> %271, %283
  %290 = fadd <4 x double> %274, %286
  %291 = or i64 %261, 2
  %292 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %245, i64 %291
  %293 = bitcast double* %292 to <4 x double>*
  %294 = load <4 x double>, <4 x double>* %293, align 8, !tbaa !6, !alias.scope !28
  %295 = getelementptr inbounds double, double* %292, i64 4
  %296 = bitcast double* %295 to <4 x double>*
  %297 = load <4 x double>, <4 x double>* %296, align 8, !tbaa !6, !alias.scope !28
  %298 = getelementptr inbounds double, double* %292, i64 8
  %299 = bitcast double* %298 to <4 x double>*
  %300 = load <4 x double>, <4 x double>* %299, align 8, !tbaa !6, !alias.scope !28
  %301 = getelementptr inbounds double, double* %292, i64 12
  %302 = bitcast double* %301 to <4 x double>*
  %303 = load <4 x double>, <4 x double>* %302, align 8, !tbaa !6, !alias.scope !28
  %304 = fadd <4 x double> %287, %294
  %305 = fadd <4 x double> %288, %297
  %306 = fadd <4 x double> %289, %300
  %307 = fadd <4 x double> %290, %303
  %308 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %247, i64 %262
  %309 = bitcast double* %308 to <4 x double>*
  %310 = load <4 x double>, <4 x double>* %309, align 8, !tbaa !6, !alias.scope !28
  %311 = getelementptr inbounds double, double* %308, i64 4
  %312 = bitcast double* %311 to <4 x double>*
  %313 = load <4 x double>, <4 x double>* %312, align 8, !tbaa !6, !alias.scope !28
  %314 = getelementptr inbounds double, double* %308, i64 8
  %315 = bitcast double* %314 to <4 x double>*
  %316 = load <4 x double>, <4 x double>* %315, align 8, !tbaa !6, !alias.scope !28
  %317 = getelementptr inbounds double, double* %308, i64 12
  %318 = bitcast double* %317 to <4 x double>*
  %319 = load <4 x double>, <4 x double>* %318, align 8, !tbaa !6, !alias.scope !28
  %320 = fadd <4 x double> %304, %310
  %321 = fadd <4 x double> %305, %313
  %322 = fadd <4 x double> %306, %316
  %323 = fadd <4 x double> %307, %319
  %324 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %248, i64 %262
  %325 = bitcast double* %324 to <4 x double>*
  %326 = load <4 x double>, <4 x double>* %325, align 8, !tbaa !6, !alias.scope !28
  %327 = getelementptr inbounds double, double* %324, i64 4
  %328 = bitcast double* %327 to <4 x double>*
  %329 = load <4 x double>, <4 x double>* %328, align 8, !tbaa !6, !alias.scope !28
  %330 = getelementptr inbounds double, double* %324, i64 8
  %331 = bitcast double* %330 to <4 x double>*
  %332 = load <4 x double>, <4 x double>* %331, align 8, !tbaa !6, !alias.scope !28
  %333 = getelementptr inbounds double, double* %324, i64 12
  %334 = bitcast double* %333 to <4 x double>*
  %335 = load <4 x double>, <4 x double>* %334, align 8, !tbaa !6, !alias.scope !28
  %336 = fadd <4 x double> %320, %326
  %337 = fadd <4 x double> %321, %329
  %338 = fadd <4 x double> %322, %332
  %339 = fadd <4 x double> %323, %335
  %340 = fmul <4 x double> %336, <double 2.000000e-01, double 2.000000e-01, double 2.000000e-01, double 2.000000e-01>
  %341 = fmul <4 x double> %337, <double 2.000000e-01, double 2.000000e-01, double 2.000000e-01, double 2.000000e-01>
  %342 = fmul <4 x double> %338, <double 2.000000e-01, double 2.000000e-01, double 2.000000e-01, double 2.000000e-01>
  %343 = fmul <4 x double> %339, <double 2.000000e-01, double 2.000000e-01, double 2.000000e-01, double 2.000000e-01>
  %344 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %245, i64 %262
  %345 = bitcast double* %344 to <4 x double>*
  store <4 x double> %340, <4 x double>* %345, align 8, !tbaa !6, !alias.scope !31, !noalias !28
  %346 = getelementptr inbounds double, double* %344, i64 4
  %347 = bitcast double* %346 to <4 x double>*
  store <4 x double> %341, <4 x double>* %347, align 8, !tbaa !6, !alias.scope !31, !noalias !28
  %348 = getelementptr inbounds double, double* %344, i64 8
  %349 = bitcast double* %348 to <4 x double>*
  store <4 x double> %342, <4 x double>* %349, align 8, !tbaa !6, !alias.scope !31, !noalias !28
  %350 = getelementptr inbounds double, double* %344, i64 12
  %351 = bitcast double* %350 to <4 x double>*
  store <4 x double> %343, <4 x double>* %351, align 8, !tbaa !6, !alias.scope !31, !noalias !28
  %352 = add nuw i64 %261, 16
  %353 = icmp eq i64 %352, 240
  br i1 %353, label %354, label %260, !llvm.loop !33

354:                                              ; preds = %260, %243
  %355 = phi i64 [ 1, %243 ], [ 241, %260 ]
  br label %356

356:                                              ; preds = %356, %354
  %357 = phi i64 [ %355, %354 ], [ %381, %356 ]
  %358 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %245, i64 %357
  %359 = load double, double* %358, align 8, !tbaa !6
  %360 = add nsw i64 %357, -1
  %361 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %245, i64 %360
  %362 = load double, double* %361, align 8, !tbaa !6
  %363 = fadd double %359, %362
  %364 = add nuw nsw i64 %357, 1
  %365 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %245, i64 %364
  %366 = load double, double* %365, align 8, !tbaa !6
  %367 = fadd double %363, %366
  %368 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %247, i64 %357
  %369 = load double, double* %368, align 8, !tbaa !6
  %370 = fadd double %367, %369
  %371 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %248, i64 %357
  %372 = load double, double* %371, align 8, !tbaa !6
  %373 = fadd double %370, %372
  %374 = fmul double %373, 2.000000e-01
  %375 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %245, i64 %357
  store double %374, double* %375, align 8, !tbaa !6
  %376 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %245, i64 %364
  %377 = load double, double* %376, align 8, !tbaa !6
  %378 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %245, i64 %357
  %379 = load double, double* %378, align 8, !tbaa !6
  %380 = fadd double %377, %379
  %381 = add nuw nsw i64 %357, 2
  %382 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %245, i64 %381
  %383 = load double, double* %382, align 8, !tbaa !6
  %384 = fadd double %380, %383
  %385 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %247, i64 %364
  %386 = load double, double* %385, align 8, !tbaa !6
  %387 = fadd double %384, %386
  %388 = getelementptr inbounds [250 x double], [250 x double]* %6, i64 %248, i64 %364
  %389 = load double, double* %388, align 8, !tbaa !6
  %390 = fadd double %387, %389
  %391 = fmul double %390, 2.000000e-01
  %392 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %245, i64 %364
  store double %391, double* %392, align 8, !tbaa !6
  %393 = icmp eq i64 %381, 249
  br i1 %393, label %394, label %356, !llvm.loop !34

394:                                              ; preds = %356
  %395 = icmp eq i64 %247, 249
  %396 = add i64 %244, 1
  br i1 %395, label %397, label %243, !llvm.loop !35

397:                                              ; preds = %394
  %398 = add nuw nsw i32 %88, 1
  %399 = icmp eq i32 %398, 100
  br i1 %399, label %400, label %87, !llvm.loop !36

400:                                              ; preds = %397
  tail call void (...) @polybench_timer_stop() #7
  tail call void (...) @polybench_timer_print() #7
  %401 = icmp sgt i32 %0, 42
  br i1 %401, label %402, label %438

402:                                              ; preds = %400
  %403 = load i8*, i8** %1, align 8, !tbaa !37
  %404 = load i8, i8* %403, align 1
  %405 = icmp eq i8 %404, 0
  br i1 %405, label %406, label %438

406:                                              ; preds = %402
  %407 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !37
  %408 = tail call i64 @fwrite(i8* getelementptr inbounds ([23 x i8], [23 x i8]* @.str.1, i64 0, i64 0), i64 22, i64 1, %struct._IO_FILE* %407) #8
  %409 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !37
  %410 = tail call i32 (%struct._IO_FILE*, i8*, ...) @fprintf(%struct._IO_FILE* noundef %409, i8* noundef getelementptr inbounds ([15 x i8], [15 x i8]* @.str.2, i64 0, i64 0), i8* noundef getelementptr inbounds ([2 x i8], [2 x i8]* @.str.3, i64 0, i64 0)) #8
  br label %411

411:                                              ; preds = %430, %406
  %412 = phi i64 [ 0, %406 ], [ %431, %430 ]
  %413 = mul nuw nsw i64 %412, 250
  br label %414

414:                                              ; preds = %423, %411
  %415 = phi i64 [ 0, %411 ], [ %428, %423 ]
  %416 = add nuw nsw i64 %415, %413
  %417 = trunc i64 %416 to i32
  %418 = urem i32 %417, 20
  %419 = icmp eq i32 %418, 0
  br i1 %419, label %420, label %423

420:                                              ; preds = %414
  %421 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !37
  %422 = tail call i32 @fputc(i32 10, %struct._IO_FILE* %421) #7
  br label %423

423:                                              ; preds = %420, %414
  %424 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !37
  %425 = getelementptr inbounds [250 x double], [250 x double]* %5, i64 %412, i64 %415
  %426 = load double, double* %425, align 8, !tbaa !6
  %427 = tail call i32 (%struct._IO_FILE*, i8*, ...) @fprintf(%struct._IO_FILE* noundef %424, i8* noundef getelementptr inbounds ([8 x i8], [8 x i8]* @.str.5, i64 0, i64 0), double noundef %426) #8
  %428 = add nuw nsw i64 %415, 1
  %429 = icmp eq i64 %428, 250
  br i1 %429, label %430, label %414, !llvm.loop !39

430:                                              ; preds = %423
  %431 = add nuw nsw i64 %412, 1
  %432 = icmp eq i64 %431, 250
  br i1 %432, label %433, label %411, !llvm.loop !40

433:                                              ; preds = %430
  %434 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !37
  %435 = tail call i32 (%struct._IO_FILE*, i8*, ...) @fprintf(%struct._IO_FILE* noundef %434, i8* noundef getelementptr inbounds ([17 x i8], [17 x i8]* @.str.6, i64 0, i64 0), i8* noundef getelementptr inbounds ([2 x i8], [2 x i8]* @.str.3, i64 0, i64 0)) #8
  %436 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !37
  %437 = tail call i64 @fwrite(i8* getelementptr inbounds ([23 x i8], [23 x i8]* @.str.7, i64 0, i64 0), i64 22, i64 1, %struct._IO_FILE* %436) #8
  br label %438

438:                                              ; preds = %433, %402, %400
  tail call void @free(i8* noundef nonnull %3) #7
  tail call void @free(i8* noundef %4) #7
  ret i32 0
}

declare i8* @polybench_alloc_data(i64 noundef, i32 noundef) local_unnamed_addr #1

declare void @polybench_timer_start(...) local_unnamed_addr #1

declare void @polybench_timer_stop(...) local_unnamed_addr #1

declare void @polybench_timer_print(...) local_unnamed_addr #1

; Function Attrs: inaccessiblemem_or_argmemonly mustprogress nounwind willreturn
declare void @free(i8* nocapture noundef) local_unnamed_addr #2

; Function Attrs: mustprogress nofree nosync nounwind readnone speculatable willreturn
declare double @llvm.fmuladd.f64(double, double, double) #3

; Function Attrs: nofree nounwind
declare noundef i32 @fprintf(%struct._IO_FILE* nocapture noundef, i8* nocapture noundef readonly, ...) local_unnamed_addr #4

; Function Attrs: nofree nounwind
declare noundef i64 @fwrite(i8* nocapture noundef, i64 noundef, i64 noundef, %struct._IO_FILE* nocapture noundef) local_unnamed_addr #5

; Function Attrs: nofree nounwind
declare noundef i32 @fputc(i32 noundef, %struct._IO_FILE* nocapture noundef) local_unnamed_addr #5

; Function Attrs: nofree nosync nounwind readnone speculatable willreturn
declare <4 x double> @llvm.fmuladd.v4f64(<4 x double>, <4 x double>, <4 x double>) #6

attributes #0 = { nounwind uwtable "frame-pointer"="none" "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="sapphirerapids" "target-features"="+64bit,+adx,+aes,+amx-bf16,+amx-int8,+amx-tile,+avx,+avx2,+avx512bf16,+avx512bitalg,+avx512bw,+avx512cd,+avx512dq,+avx512f,+avx512fp16,+avx512ifma,+avx512vbmi,+avx512vbmi2,+avx512vl,+avx512vnni,+avx512vpopcntdq,+avxvnni,+bmi,+bmi2,+cldemote,+clflushopt,+clwb,+cmov,+crc32,+cx16,+cx8,+enqcmd,+f16c,+fma,+fsgsbase,+fxsr,+gfni,+invpcid,+lzcnt,+mmx,+movbe,+movdir64b,+movdiri,+pclmul,+pconfig,+pku,+popcnt,+prfchw,+ptwrite,+rdpid,+rdrnd,+rdseed,+sahf,+serialize,+sgx,+sha,+shstk,+sse,+sse2,+sse3,+sse4.1,+sse4.2,+ssse3,+tsxldtrk,+uintr,+vaes,+vpclmulqdq,+waitpkg,+wbnoinvd,+x87,+xsave,+xsavec,+xsaveopt,+xsaves,-avx512er,-avx512pf,-avx512vp2intersect,-clzero,-fma4,-hreset,-kl,-lwp,-mwaitx,-prefetchwt1,-rtm,-sse4a,-tbm,-widekl,-xop" }
attributes #1 = { "frame-pointer"="none" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="sapphirerapids" "target-features"="+64bit,+adx,+aes,+amx-bf16,+amx-int8,+amx-tile,+avx,+avx2,+avx512bf16,+avx512bitalg,+avx512bw,+avx512cd,+avx512dq,+avx512f,+avx512fp16,+avx512ifma,+avx512vbmi,+avx512vbmi2,+avx512vl,+avx512vnni,+avx512vpopcntdq,+avxvnni,+bmi,+bmi2,+cldemote,+clflushopt,+clwb,+cmov,+crc32,+cx16,+cx8,+enqcmd,+f16c,+fma,+fsgsbase,+fxsr,+gfni,+invpcid,+lzcnt,+mmx,+movbe,+movdir64b,+movdiri,+pclmul,+pconfig,+pku,+popcnt,+prfchw,+ptwrite,+rdpid,+rdrnd,+rdseed,+sahf,+serialize,+sgx,+sha,+shstk,+sse,+sse2,+sse3,+sse4.1,+sse4.2,+ssse3,+tsxldtrk,+uintr,+vaes,+vpclmulqdq,+waitpkg,+wbnoinvd,+x87,+xsave,+xsavec,+xsaveopt,+xsaves,-avx512er,-avx512pf,-avx512vp2intersect,-clzero,-fma4,-hreset,-kl,-lwp,-mwaitx,-prefetchwt1,-rtm,-sse4a,-tbm,-widekl,-xop" }
attributes #2 = { inaccessiblemem_or_argmemonly mustprogress nounwind willreturn "frame-pointer"="none" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="sapphirerapids" "target-features"="+64bit,+adx,+aes,+amx-bf16,+amx-int8,+amx-tile,+avx,+avx2,+avx512bf16,+avx512bitalg,+avx512bw,+avx512cd,+avx512dq,+avx512f,+avx512fp16,+avx512ifma,+avx512vbmi,+avx512vbmi2,+avx512vl,+avx512vnni,+avx512vpopcntdq,+avxvnni,+bmi,+bmi2,+cldemote,+clflushopt,+clwb,+cmov,+crc32,+cx16,+cx8,+enqcmd,+f16c,+fma,+fsgsbase,+fxsr,+gfni,+invpcid,+lzcnt,+mmx,+movbe,+movdir64b,+movdiri,+pclmul,+pconfig,+pku,+popcnt,+prfchw,+ptwrite,+rdpid,+rdrnd,+rdseed,+sahf,+serialize,+sgx,+sha,+shstk,+sse,+sse2,+sse3,+sse4.1,+sse4.2,+ssse3,+tsxldtrk,+uintr,+vaes,+vpclmulqdq,+waitpkg,+wbnoinvd,+x87,+xsave,+xsavec,+xsaveopt,+xsaves,-avx512er,-avx512pf,-avx512vp2intersect,-clzero,-fma4,-hreset,-kl,-lwp,-mwaitx,-prefetchwt1,-rtm,-sse4a,-tbm,-widekl,-xop" }
attributes #3 = { mustprogress nofree nosync nounwind readnone speculatable willreturn }
attributes #4 = { nofree nounwind "frame-pointer"="none" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="sapphirerapids" "target-features"="+64bit,+adx,+aes,+amx-bf16,+amx-int8,+amx-tile,+avx,+avx2,+avx512bf16,+avx512bitalg,+avx512bw,+avx512cd,+avx512dq,+avx512f,+avx512fp16,+avx512ifma,+avx512vbmi,+avx512vbmi2,+avx512vl,+avx512vnni,+avx512vpopcntdq,+avxvnni,+bmi,+bmi2,+cldemote,+clflushopt,+clwb,+cmov,+crc32,+cx16,+cx8,+enqcmd,+f16c,+fma,+fsgsbase,+fxsr,+gfni,+invpcid,+lzcnt,+mmx,+movbe,+movdir64b,+movdiri,+pclmul,+pconfig,+pku,+popcnt,+prfchw,+ptwrite,+rdpid,+rdrnd,+rdseed,+sahf,+serialize,+sgx,+sha,+shstk,+sse,+sse2,+sse3,+sse4.1,+sse4.2,+ssse3,+tsxldtrk,+uintr,+vaes,+vpclmulqdq,+waitpkg,+wbnoinvd,+x87,+xsave,+xsavec,+xsaveopt,+xsaves,-avx512er,-avx512pf,-avx512vp2intersect,-clzero,-fma4,-hreset,-kl,-lwp,-mwaitx,-prefetchwt1,-rtm,-sse4a,-tbm,-widekl,-xop" }
attributes #5 = { nofree nounwind }
attributes #6 = { nofree nosync nounwind readnone speculatable willreturn }
attributes #7 = { nounwind }
attributes #8 = { cold nounwind }

!llvm.module.flags = !{!0, !1, !2, !3, !4}
!llvm.ident = !{!5}
!nvvm.annotations = !{}

!0 = !{i32 1, !"wchar_size", i32 4}
!1 = !{i32 7, !"openmp", i32 50}
!2 = !{i32 7, !"PIC Level", i32 2}
!3 = !{i32 7, !"PIE Level", i32 2}
!4 = !{i32 7, !"uwtable", i32 1}
!5 = !{!"Ubuntu clang version 14.0.0-1ubuntu1.1"}
!6 = !{!7, !7, i64 0}
!7 = !{!"double", !8, i64 0}
!8 = !{!"omnipotent char", !9, i64 0}
!9 = !{!"Simple C/C++ TBAA"}
!10 = !{!11}
!11 = distinct !{!11, !12}
!12 = distinct !{!12, !"LVerDomain"}
!13 = !{!14}
!14 = distinct !{!14, !12}
!15 = distinct !{!15, !16, !17}
!16 = !{!"llvm.loop.mustprogress"}
!17 = !{!"llvm.loop.isvectorized", i32 1}
!18 = distinct !{!18, !16, !17}
!19 = distinct !{!19, !16}
!20 = !{!21}
!21 = distinct !{!21, !22}
!22 = distinct !{!22, !"LVerDomain"}
!23 = !{!24}
!24 = distinct !{!24, !22}
!25 = distinct !{!25, !16, !17}
!26 = distinct !{!26, !16, !17}
!27 = distinct !{!27, !16}
!28 = !{!29}
!29 = distinct !{!29, !30}
!30 = distinct !{!30, !"LVerDomain"}
!31 = !{!32}
!32 = distinct !{!32, !30}
!33 = distinct !{!33, !16, !17}
!34 = distinct !{!34, !16, !17}
!35 = distinct !{!35, !16}
!36 = distinct !{!36, !16}
!37 = !{!38, !38, i64 0}
!38 = !{!"any pointer", !8, i64 0}
!39 = distinct !{!39, !16}
!40 = distinct !{!40, !16}
