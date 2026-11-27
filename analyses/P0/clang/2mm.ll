; ModuleID = 'dependencies/polybench-c-4.2.1-beta/linear-algebra/kernels/2mm/2mm.c'
source_filename = "dependencies/polybench-c-4.2.1-beta/linear-algebra/kernels/2mm/2mm.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-f80:128-n8:16:32:64-S128"
target triple = "x86_64-pc-linux-gnu"

%struct._IO_FILE = type { i32, i8*, i8*, i8*, i8*, i8*, i8*, i8*, i8*, i8*, i8*, i8*, %struct._IO_marker*, %struct._IO_FILE*, i32, i32, i64, i16, i8, [1 x i8], i8*, i64, %struct._IO_codecvt*, %struct._IO_wide_data*, %struct._IO_FILE*, i8*, i64, i32, [20 x i8] }
%struct._IO_marker = type opaque
%struct._IO_codecvt = type opaque
%struct._IO_wide_data = type opaque

@stderr = external local_unnamed_addr global %struct._IO_FILE*, align 8
@.str.1 = private unnamed_addr constant [23 x i8] c"==BEGIN DUMP_ARRAYS==\0A\00", align 1
@.str.2 = private unnamed_addr constant [15 x i8] c"begin dump: %s\00", align 1
@.str.3 = private unnamed_addr constant [2 x i8] c"D\00", align 1
@.str.5 = private unnamed_addr constant [8 x i8] c"%0.2lf \00", align 1
@.str.6 = private unnamed_addr constant [17 x i8] c"\0Aend   dump: %s\0A\00", align 1
@.str.7 = private unnamed_addr constant [23 x i8] c"==END   DUMP_ARRAYS==\0A\00", align 1

; Function Attrs: nounwind uwtable
define dso_local i32 @main(i32 noundef %0, i8** nocapture noundef readonly %1) local_unnamed_addr #0 {
  %3 = tail call i8* @polybench_alloc_data(i64 noundef 34200, i32 noundef 8) #6
  %4 = tail call i8* @polybench_alloc_data(i64 noundef 37800, i32 noundef 8) #6
  %5 = tail call i8* @polybench_alloc_data(i64 noundef 39900, i32 noundef 8) #6
  %6 = tail call i8* @polybench_alloc_data(i64 noundef 41800, i32 noundef 8) #6
  %7 = tail call i8* @polybench_alloc_data(i64 noundef 39600, i32 noundef 8) #6
  %8 = bitcast i8* %4 to [210 x double]*
  %9 = bitcast i8* %6 to [220 x double]*
  br label %10

10:                                               ; preds = %2, %38
  %11 = phi i64 [ 0, %2 ], [ %53, %38 ]
  %12 = insertelement <4 x i64> poison, i64 %11, i64 0
  %13 = shufflevector <4 x i64> %12, <4 x i64> poison, <4 x i32> zeroinitializer
  br label %14

14:                                               ; preds = %14, %10
  %15 = phi i64 [ 0, %10 ], [ %35, %14 ]
  %16 = phi <4 x i64> [ <i64 0, i64 1, i64 2, i64 3>, %10 ], [ %36, %14 ]
  %17 = mul nuw nsw <4 x i64> %16, %13
  %18 = trunc <4 x i64> %17 to <4 x i32>
  %19 = add <4 x i32> %18, <i32 1, i32 1, i32 1, i32 1>
  %20 = urem <4 x i32> %19, <i32 180, i32 180, i32 180, i32 180>
  %21 = sitofp <4 x i32> %20 to <4 x double>
  %22 = fdiv <4 x double> %21, <double 1.800000e+02, double 1.800000e+02, double 1.800000e+02, double 1.800000e+02>
  %23 = getelementptr inbounds [210 x double], [210 x double]* %8, i64 %11, i64 %15
  %24 = bitcast double* %23 to <4 x double>*
  store <4 x double> %22, <4 x double>* %24, align 8, !tbaa !6
  %25 = or i64 %15, 4
  %26 = add <4 x i64> %16, <i64 4, i64 4, i64 4, i64 4>
  %27 = mul nuw nsw <4 x i64> %26, %13
  %28 = trunc <4 x i64> %27 to <4 x i32>
  %29 = add <4 x i32> %28, <i32 1, i32 1, i32 1, i32 1>
  %30 = urem <4 x i32> %29, <i32 180, i32 180, i32 180, i32 180>
  %31 = sitofp <4 x i32> %30 to <4 x double>
  %32 = fdiv <4 x double> %31, <double 1.800000e+02, double 1.800000e+02, double 1.800000e+02, double 1.800000e+02>
  %33 = getelementptr inbounds [210 x double], [210 x double]* %8, i64 %11, i64 %25
  %34 = bitcast double* %33 to <4 x double>*
  store <4 x double> %32, <4 x double>* %34, align 8, !tbaa !6
  %35 = add nuw nsw i64 %15, 8
  %36 = add <4 x i64> %16, <i64 8, i64 8, i64 8, i64 8>
  %37 = icmp eq i64 %35, 208
  br i1 %37, label %38, label %14, !llvm.loop !10

38:                                               ; preds = %14
  %39 = trunc i64 %11 to i32
  %40 = mul i32 %39, 208
  %41 = or i32 %40, 1
  %42 = urem i32 %41, 180
  %43 = sitofp i32 %42 to double
  %44 = fdiv double %43, 1.800000e+02
  %45 = getelementptr inbounds [210 x double], [210 x double]* %8, i64 %11, i64 208
  store double %44, double* %45, align 8, !tbaa !6
  %46 = trunc i64 %11 to i32
  %47 = mul i32 %46, 209
  %48 = add i32 %47, 1
  %49 = urem i32 %48, 180
  %50 = sitofp i32 %49 to double
  %51 = fdiv double %50, 1.800000e+02
  %52 = getelementptr inbounds [210 x double], [210 x double]* %8, i64 %11, i64 209
  store double %51, double* %52, align 8, !tbaa !6
  %53 = add nuw nsw i64 %11, 1
  %54 = icmp eq i64 %53, 180
  br i1 %54, label %55, label %10, !llvm.loop !13

55:                                               ; preds = %38
  %56 = bitcast i8* %5 to [190 x double]*
  br label %57

57:                                               ; preds = %85, %55
  %58 = phi i64 [ %98, %85 ], [ 0, %55 ]
  %59 = insertelement <4 x i64> poison, i64 %58, i64 0
  %60 = shufflevector <4 x i64> %59, <4 x i64> poison, <4 x i32> zeroinitializer
  br label %61

61:                                               ; preds = %74, %57
  %62 = phi i64 [ 0, %57 ], [ %83, %74 ]
  %63 = phi <4 x i64> [ <i64 0, i64 1, i64 2, i64 3>, %57 ], [ %84, %74 ]
  %64 = add nuw nsw <4 x i64> %63, <i64 1, i64 1, i64 1, i64 1>
  %65 = mul nuw nsw <4 x i64> %64, %60
  %66 = trunc <4 x i64> %65 to <4 x i32>
  %67 = urem <4 x i32> %66, <i32 190, i32 190, i32 190, i32 190>
  %68 = sitofp <4 x i32> %67 to <4 x double>
  %69 = fdiv <4 x double> %68, <double 1.900000e+02, double 1.900000e+02, double 1.900000e+02, double 1.900000e+02>
  %70 = getelementptr inbounds [190 x double], [190 x double]* %56, i64 %58, i64 %62
  %71 = bitcast double* %70 to <4 x double>*
  store <4 x double> %69, <4 x double>* %71, align 8, !tbaa !6
  %72 = or i64 %62, 4
  %73 = icmp eq i64 %72, 188
  br i1 %73, label %85, label %74, !llvm.loop !14

74:                                               ; preds = %61
  %75 = add <4 x i64> %63, <i64 5, i64 5, i64 5, i64 5>
  %76 = mul nuw nsw <4 x i64> %75, %60
  %77 = trunc <4 x i64> %76 to <4 x i32>
  %78 = urem <4 x i32> %77, <i32 190, i32 190, i32 190, i32 190>
  %79 = sitofp <4 x i32> %78 to <4 x double>
  %80 = fdiv <4 x double> %79, <double 1.900000e+02, double 1.900000e+02, double 1.900000e+02, double 1.900000e+02>
  %81 = getelementptr inbounds [190 x double], [190 x double]* %56, i64 %58, i64 %72
  %82 = bitcast double* %81 to <4 x double>*
  store <4 x double> %80, <4 x double>* %82, align 8, !tbaa !6
  %83 = add nuw nsw i64 %62, 8
  %84 = add <4 x i64> %63, <i64 8, i64 8, i64 8, i64 8>
  br label %61

85:                                               ; preds = %61
  %86 = trunc i64 %58 to i32
  %87 = mul i32 %86, 189
  %88 = urem i32 %87, 190
  %89 = sitofp i32 %88 to double
  %90 = fdiv double %89, 1.900000e+02
  %91 = getelementptr inbounds [190 x double], [190 x double]* %56, i64 %58, i64 188
  store double %90, double* %91, align 8, !tbaa !6
  %92 = trunc i64 %58 to i32
  %93 = mul i32 %92, 190
  %94 = urem i32 %93, 190
  %95 = sitofp i32 %94 to double
  %96 = fdiv double %95, 1.900000e+02
  %97 = getelementptr inbounds [190 x double], [190 x double]* %56, i64 %58, i64 189
  store double %96, double* %97, align 8, !tbaa !6
  %98 = add nuw nsw i64 %58, 1
  %99 = icmp eq i64 %98, 210
  br i1 %99, label %100, label %57, !llvm.loop !15

100:                                              ; preds = %85, %130
  %101 = phi i64 [ %131, %130 ], [ 0, %85 ]
  %102 = insertelement <4 x i64> poison, i64 %101, i64 0
  %103 = shufflevector <4 x i64> %102, <4 x i64> poison, <4 x i32> zeroinitializer
  br label %104

104:                                              ; preds = %118, %100
  %105 = phi i64 [ 0, %100 ], [ %128, %118 ]
  %106 = phi <4 x i64> [ <i64 0, i64 1, i64 2, i64 3>, %100 ], [ %129, %118 ]
  %107 = add nuw nsw <4 x i64> %106, <i64 3, i64 3, i64 3, i64 3>
  %108 = mul nuw nsw <4 x i64> %107, %103
  %109 = trunc <4 x i64> %108 to <4 x i32>
  %110 = add <4 x i32> %109, <i32 1, i32 1, i32 1, i32 1>
  %111 = urem <4 x i32> %110, <i32 220, i32 220, i32 220, i32 220>
  %112 = sitofp <4 x i32> %111 to <4 x double>
  %113 = fdiv <4 x double> %112, <double 2.200000e+02, double 2.200000e+02, double 2.200000e+02, double 2.200000e+02>
  %114 = getelementptr inbounds [220 x double], [220 x double]* %9, i64 %101, i64 %105
  %115 = bitcast double* %114 to <4 x double>*
  store <4 x double> %113, <4 x double>* %115, align 8, !tbaa !6
  %116 = or i64 %105, 4
  %117 = icmp eq i64 %116, 220
  br i1 %117, label %130, label %118, !llvm.loop !16

118:                                              ; preds = %104
  %119 = add <4 x i64> %106, <i64 7, i64 7, i64 7, i64 7>
  %120 = mul nuw nsw <4 x i64> %119, %103
  %121 = trunc <4 x i64> %120 to <4 x i32>
  %122 = add <4 x i32> %121, <i32 1, i32 1, i32 1, i32 1>
  %123 = urem <4 x i32> %122, <i32 220, i32 220, i32 220, i32 220>
  %124 = sitofp <4 x i32> %123 to <4 x double>
  %125 = fdiv <4 x double> %124, <double 2.200000e+02, double 2.200000e+02, double 2.200000e+02, double 2.200000e+02>
  %126 = getelementptr inbounds [220 x double], [220 x double]* %9, i64 %101, i64 %116
  %127 = bitcast double* %126 to <4 x double>*
  store <4 x double> %125, <4 x double>* %127, align 8, !tbaa !6
  %128 = add nuw nsw i64 %105, 8
  %129 = add <4 x i64> %106, <i64 8, i64 8, i64 8, i64 8>
  br label %104

130:                                              ; preds = %104
  %131 = add nuw nsw i64 %101, 1
  %132 = icmp eq i64 %131, 190
  br i1 %132, label %133, label %100, !llvm.loop !17

133:                                              ; preds = %130
  %134 = bitcast i8* %7 to [220 x double]*
  br label %135

135:                                              ; preds = %163, %133
  %136 = phi i64 [ %164, %163 ], [ 0, %133 ]
  %137 = insertelement <4 x i64> poison, i64 %136, i64 0
  %138 = shufflevector <4 x i64> %137, <4 x i64> poison, <4 x i32> zeroinitializer
  br label %139

139:                                              ; preds = %152, %135
  %140 = phi i64 [ 0, %135 ], [ %161, %152 ]
  %141 = phi <4 x i64> [ <i64 0, i64 1, i64 2, i64 3>, %135 ], [ %162, %152 ]
  %142 = add nuw nsw <4 x i64> %141, <i64 2, i64 2, i64 2, i64 2>
  %143 = mul nuw nsw <4 x i64> %142, %138
  %144 = trunc <4 x i64> %143 to <4 x i32>
  %145 = urem <4 x i32> %144, <i32 210, i32 210, i32 210, i32 210>
  %146 = sitofp <4 x i32> %145 to <4 x double>
  %147 = fdiv <4 x double> %146, <double 2.100000e+02, double 2.100000e+02, double 2.100000e+02, double 2.100000e+02>
  %148 = getelementptr inbounds [220 x double], [220 x double]* %134, i64 %136, i64 %140
  %149 = bitcast double* %148 to <4 x double>*
  store <4 x double> %147, <4 x double>* %149, align 8, !tbaa !6
  %150 = or i64 %140, 4
  %151 = icmp eq i64 %150, 220
  br i1 %151, label %163, label %152, !llvm.loop !18

152:                                              ; preds = %139
  %153 = add <4 x i64> %141, <i64 6, i64 6, i64 6, i64 6>
  %154 = mul nuw nsw <4 x i64> %153, %138
  %155 = trunc <4 x i64> %154 to <4 x i32>
  %156 = urem <4 x i32> %155, <i32 210, i32 210, i32 210, i32 210>
  %157 = sitofp <4 x i32> %156 to <4 x double>
  %158 = fdiv <4 x double> %157, <double 2.100000e+02, double 2.100000e+02, double 2.100000e+02, double 2.100000e+02>
  %159 = getelementptr inbounds [220 x double], [220 x double]* %134, i64 %136, i64 %150
  %160 = bitcast double* %159 to <4 x double>*
  store <4 x double> %158, <4 x double>* %160, align 8, !tbaa !6
  %161 = add nuw nsw i64 %140, 8
  %162 = add <4 x i64> %141, <i64 8, i64 8, i64 8, i64 8>
  br label %139

163:                                              ; preds = %139
  %164 = add nuw nsw i64 %136, 1
  %165 = icmp eq i64 %164, 180
  br i1 %165, label %166, label %135, !llvm.loop !19

166:                                              ; preds = %163
  tail call void (...) @polybench_timer_start() #6
  %167 = bitcast i8* %3 to [190 x double]*
  br label %168

168:                                              ; preds = %215, %166
  %169 = phi i64 [ 0, %166 ], [ %216, %215 ]
  br label %170

170:                                              ; preds = %212, %168
  %171 = phi i64 [ 0, %168 ], [ %213, %212 ]
  %172 = getelementptr inbounds [190 x double], [190 x double]* %167, i64 %169, i64 %171
  store double 0.000000e+00, double* %172, align 8, !tbaa !6
  br label %173

173:                                              ; preds = %173, %170
  %174 = phi double [ 0.000000e+00, %170 ], [ %209, %173 ]
  %175 = phi i64 [ 0, %170 ], [ %210, %173 ]
  %176 = getelementptr inbounds [210 x double], [210 x double]* %8, i64 %169, i64 %175
  %177 = load double, double* %176, align 8, !tbaa !6
  %178 = fmul double %177, 1.500000e+00
  %179 = getelementptr inbounds [190 x double], [190 x double]* %56, i64 %175, i64 %171
  %180 = load double, double* %179, align 8, !tbaa !6
  %181 = tail call double @llvm.fmuladd.f64(double %178, double %180, double %174) #6
  store double %181, double* %172, align 8, !tbaa !6
  %182 = add nuw nsw i64 %175, 1
  %183 = getelementptr inbounds [210 x double], [210 x double]* %8, i64 %169, i64 %182
  %184 = load double, double* %183, align 8, !tbaa !6
  %185 = fmul double %184, 1.500000e+00
  %186 = getelementptr inbounds [190 x double], [190 x double]* %56, i64 %182, i64 %171
  %187 = load double, double* %186, align 8, !tbaa !6
  %188 = tail call double @llvm.fmuladd.f64(double %185, double %187, double %181) #6
  store double %188, double* %172, align 8, !tbaa !6
  %189 = add nuw nsw i64 %175, 2
  %190 = getelementptr inbounds [210 x double], [210 x double]* %8, i64 %169, i64 %189
  %191 = load double, double* %190, align 8, !tbaa !6
  %192 = fmul double %191, 1.500000e+00
  %193 = getelementptr inbounds [190 x double], [190 x double]* %56, i64 %189, i64 %171
  %194 = load double, double* %193, align 8, !tbaa !6
  %195 = tail call double @llvm.fmuladd.f64(double %192, double %194, double %188) #6
  store double %195, double* %172, align 8, !tbaa !6
  %196 = add nuw nsw i64 %175, 3
  %197 = getelementptr inbounds [210 x double], [210 x double]* %8, i64 %169, i64 %196
  %198 = load double, double* %197, align 8, !tbaa !6
  %199 = fmul double %198, 1.500000e+00
  %200 = getelementptr inbounds [190 x double], [190 x double]* %56, i64 %196, i64 %171
  %201 = load double, double* %200, align 8, !tbaa !6
  %202 = tail call double @llvm.fmuladd.f64(double %199, double %201, double %195) #6
  store double %202, double* %172, align 8, !tbaa !6
  %203 = add nuw nsw i64 %175, 4
  %204 = getelementptr inbounds [210 x double], [210 x double]* %8, i64 %169, i64 %203
  %205 = load double, double* %204, align 8, !tbaa !6
  %206 = fmul double %205, 1.500000e+00
  %207 = getelementptr inbounds [190 x double], [190 x double]* %56, i64 %203, i64 %171
  %208 = load double, double* %207, align 8, !tbaa !6
  %209 = tail call double @llvm.fmuladd.f64(double %206, double %208, double %202) #6
  store double %209, double* %172, align 8, !tbaa !6
  %210 = add nuw nsw i64 %175, 5
  %211 = icmp eq i64 %210, 210
  br i1 %211, label %212, label %173, !llvm.loop !20

212:                                              ; preds = %173
  %213 = add nuw nsw i64 %171, 1
  %214 = icmp eq i64 %213, 190
  br i1 %214, label %215, label %170, !llvm.loop !21

215:                                              ; preds = %212
  %216 = add nuw nsw i64 %169, 1
  %217 = icmp eq i64 %216, 180
  br i1 %217, label %218, label %168, !llvm.loop !22

218:                                              ; preds = %215, %262
  %219 = phi i64 [ %263, %262 ], [ 0, %215 ]
  br label %220

220:                                              ; preds = %259, %218
  %221 = phi i64 [ 0, %218 ], [ %260, %259 ]
  %222 = getelementptr inbounds [220 x double], [220 x double]* %134, i64 %219, i64 %221
  %223 = load double, double* %222, align 8, !tbaa !6
  %224 = fmul double %223, 1.200000e+00
  store double %224, double* %222, align 8, !tbaa !6
  br label %225

225:                                              ; preds = %225, %220
  %226 = phi double [ %224, %220 ], [ %256, %225 ]
  %227 = phi i64 [ 0, %220 ], [ %257, %225 ]
  %228 = getelementptr inbounds [190 x double], [190 x double]* %167, i64 %219, i64 %227
  %229 = load double, double* %228, align 8, !tbaa !6
  %230 = getelementptr inbounds [220 x double], [220 x double]* %9, i64 %227, i64 %221
  %231 = load double, double* %230, align 8, !tbaa !6
  %232 = tail call double @llvm.fmuladd.f64(double %229, double %231, double %226) #6
  store double %232, double* %222, align 8, !tbaa !6
  %233 = add nuw nsw i64 %227, 1
  %234 = getelementptr inbounds [190 x double], [190 x double]* %167, i64 %219, i64 %233
  %235 = load double, double* %234, align 8, !tbaa !6
  %236 = getelementptr inbounds [220 x double], [220 x double]* %9, i64 %233, i64 %221
  %237 = load double, double* %236, align 8, !tbaa !6
  %238 = tail call double @llvm.fmuladd.f64(double %235, double %237, double %232) #6
  store double %238, double* %222, align 8, !tbaa !6
  %239 = add nuw nsw i64 %227, 2
  %240 = getelementptr inbounds [190 x double], [190 x double]* %167, i64 %219, i64 %239
  %241 = load double, double* %240, align 8, !tbaa !6
  %242 = getelementptr inbounds [220 x double], [220 x double]* %9, i64 %239, i64 %221
  %243 = load double, double* %242, align 8, !tbaa !6
  %244 = tail call double @llvm.fmuladd.f64(double %241, double %243, double %238) #6
  store double %244, double* %222, align 8, !tbaa !6
  %245 = add nuw nsw i64 %227, 3
  %246 = getelementptr inbounds [190 x double], [190 x double]* %167, i64 %219, i64 %245
  %247 = load double, double* %246, align 8, !tbaa !6
  %248 = getelementptr inbounds [220 x double], [220 x double]* %9, i64 %245, i64 %221
  %249 = load double, double* %248, align 8, !tbaa !6
  %250 = tail call double @llvm.fmuladd.f64(double %247, double %249, double %244) #6
  store double %250, double* %222, align 8, !tbaa !6
  %251 = add nuw nsw i64 %227, 4
  %252 = getelementptr inbounds [190 x double], [190 x double]* %167, i64 %219, i64 %251
  %253 = load double, double* %252, align 8, !tbaa !6
  %254 = getelementptr inbounds [220 x double], [220 x double]* %9, i64 %251, i64 %221
  %255 = load double, double* %254, align 8, !tbaa !6
  %256 = tail call double @llvm.fmuladd.f64(double %253, double %255, double %250) #6
  store double %256, double* %222, align 8, !tbaa !6
  %257 = add nuw nsw i64 %227, 5
  %258 = icmp eq i64 %257, 190
  br i1 %258, label %259, label %225, !llvm.loop !23

259:                                              ; preds = %225
  %260 = add nuw nsw i64 %221, 1
  %261 = icmp eq i64 %260, 220
  br i1 %261, label %262, label %220, !llvm.loop !24

262:                                              ; preds = %259
  %263 = add nuw nsw i64 %219, 1
  %264 = icmp eq i64 %263, 180
  br i1 %264, label %265, label %218, !llvm.loop !25

265:                                              ; preds = %262
  tail call void (...) @polybench_timer_stop() #6
  tail call void (...) @polybench_timer_print() #6
  %266 = icmp sgt i32 %0, 42
  br i1 %266, label %267, label %303

267:                                              ; preds = %265
  %268 = load i8*, i8** %1, align 8, !tbaa !26
  %269 = load i8, i8* %268, align 1
  %270 = icmp eq i8 %269, 0
  br i1 %270, label %271, label %303

271:                                              ; preds = %267
  %272 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !26
  %273 = tail call i64 @fwrite(i8* getelementptr inbounds ([23 x i8], [23 x i8]* @.str.1, i64 0, i64 0), i64 22, i64 1, %struct._IO_FILE* %272) #7
  %274 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !26
  %275 = tail call i32 (%struct._IO_FILE*, i8*, ...) @fprintf(%struct._IO_FILE* noundef %274, i8* noundef getelementptr inbounds ([15 x i8], [15 x i8]* @.str.2, i64 0, i64 0), i8* noundef getelementptr inbounds ([2 x i8], [2 x i8]* @.str.3, i64 0, i64 0)) #7
  br label %276

276:                                              ; preds = %295, %271
  %277 = phi i64 [ 0, %271 ], [ %296, %295 ]
  %278 = mul nuw nsw i64 %277, 180
  br label %279

279:                                              ; preds = %288, %276
  %280 = phi i64 [ 0, %276 ], [ %293, %288 ]
  %281 = add nuw nsw i64 %280, %278
  %282 = trunc i64 %281 to i32
  %283 = urem i32 %282, 20
  %284 = icmp eq i32 %283, 0
  br i1 %284, label %285, label %288

285:                                              ; preds = %279
  %286 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !26
  %287 = tail call i32 @fputc(i32 10, %struct._IO_FILE* %286) #6
  br label %288

288:                                              ; preds = %285, %279
  %289 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !26
  %290 = getelementptr inbounds [220 x double], [220 x double]* %134, i64 %277, i64 %280
  %291 = load double, double* %290, align 8, !tbaa !6
  %292 = tail call i32 (%struct._IO_FILE*, i8*, ...) @fprintf(%struct._IO_FILE* noundef %289, i8* noundef getelementptr inbounds ([8 x i8], [8 x i8]* @.str.5, i64 0, i64 0), double noundef %291) #7
  %293 = add nuw nsw i64 %280, 1
  %294 = icmp eq i64 %293, 220
  br i1 %294, label %295, label %279, !llvm.loop !28

295:                                              ; preds = %288
  %296 = add nuw nsw i64 %277, 1
  %297 = icmp eq i64 %296, 180
  br i1 %297, label %298, label %276, !llvm.loop !29

298:                                              ; preds = %295
  %299 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !26
  %300 = tail call i32 (%struct._IO_FILE*, i8*, ...) @fprintf(%struct._IO_FILE* noundef %299, i8* noundef getelementptr inbounds ([17 x i8], [17 x i8]* @.str.6, i64 0, i64 0), i8* noundef getelementptr inbounds ([2 x i8], [2 x i8]* @.str.3, i64 0, i64 0)) #7
  %301 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !26
  %302 = tail call i64 @fwrite(i8* getelementptr inbounds ([23 x i8], [23 x i8]* @.str.7, i64 0, i64 0), i64 22, i64 1, %struct._IO_FILE* %301) #7
  br label %303

303:                                              ; preds = %298, %267, %265
  tail call void @free(i8* noundef %3) #6
  tail call void @free(i8* noundef %4) #6
  tail call void @free(i8* noundef %5) #6
  tail call void @free(i8* noundef %6) #6
  tail call void @free(i8* noundef nonnull %7) #6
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

attributes #0 = { nounwind uwtable "frame-pointer"="none" "min-legal-vector-width"="0" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="sapphirerapids" "target-features"="+64bit,+adx,+aes,+amx-bf16,+amx-int8,+amx-tile,+avx,+avx2,+avx512bf16,+avx512bitalg,+avx512bw,+avx512cd,+avx512dq,+avx512f,+avx512fp16,+avx512ifma,+avx512vbmi,+avx512vbmi2,+avx512vl,+avx512vnni,+avx512vpopcntdq,+avxvnni,+bmi,+bmi2,+cldemote,+clflushopt,+clwb,+cmov,+crc32,+cx16,+cx8,+enqcmd,+f16c,+fma,+fsgsbase,+fxsr,+gfni,+invpcid,+lzcnt,+mmx,+movbe,+movdir64b,+movdiri,+pclmul,+pconfig,+pku,+popcnt,+prfchw,+ptwrite,+rdpid,+rdrnd,+rdseed,+sahf,+serialize,+sgx,+sha,+shstk,+sse,+sse2,+sse3,+sse4.1,+sse4.2,+ssse3,+tsxldtrk,+uintr,+vaes,+vpclmulqdq,+waitpkg,+wbnoinvd,+x87,+xsave,+xsavec,+xsaveopt,+xsaves,-avx512er,-avx512pf,-avx512vp2intersect,-clzero,-fma4,-hreset,-kl,-lwp,-mwaitx,-prefetchwt1,-rtm,-sse4a,-tbm,-widekl,-xop" }
attributes #1 = { "frame-pointer"="none" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="sapphirerapids" "target-features"="+64bit,+adx,+aes,+amx-bf16,+amx-int8,+amx-tile,+avx,+avx2,+avx512bf16,+avx512bitalg,+avx512bw,+avx512cd,+avx512dq,+avx512f,+avx512fp16,+avx512ifma,+avx512vbmi,+avx512vbmi2,+avx512vl,+avx512vnni,+avx512vpopcntdq,+avxvnni,+bmi,+bmi2,+cldemote,+clflushopt,+clwb,+cmov,+crc32,+cx16,+cx8,+enqcmd,+f16c,+fma,+fsgsbase,+fxsr,+gfni,+invpcid,+lzcnt,+mmx,+movbe,+movdir64b,+movdiri,+pclmul,+pconfig,+pku,+popcnt,+prfchw,+ptwrite,+rdpid,+rdrnd,+rdseed,+sahf,+serialize,+sgx,+sha,+shstk,+sse,+sse2,+sse3,+sse4.1,+sse4.2,+ssse3,+tsxldtrk,+uintr,+vaes,+vpclmulqdq,+waitpkg,+wbnoinvd,+x87,+xsave,+xsavec,+xsaveopt,+xsaves,-avx512er,-avx512pf,-avx512vp2intersect,-clzero,-fma4,-hreset,-kl,-lwp,-mwaitx,-prefetchwt1,-rtm,-sse4a,-tbm,-widekl,-xop" }
attributes #2 = { inaccessiblemem_or_argmemonly mustprogress nounwind willreturn "frame-pointer"="none" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="sapphirerapids" "target-features"="+64bit,+adx,+aes,+amx-bf16,+amx-int8,+amx-tile,+avx,+avx2,+avx512bf16,+avx512bitalg,+avx512bw,+avx512cd,+avx512dq,+avx512f,+avx512fp16,+avx512ifma,+avx512vbmi,+avx512vbmi2,+avx512vl,+avx512vnni,+avx512vpopcntdq,+avxvnni,+bmi,+bmi2,+cldemote,+clflushopt,+clwb,+cmov,+crc32,+cx16,+cx8,+enqcmd,+f16c,+fma,+fsgsbase,+fxsr,+gfni,+invpcid,+lzcnt,+mmx,+movbe,+movdir64b,+movdiri,+pclmul,+pconfig,+pku,+popcnt,+prfchw,+ptwrite,+rdpid,+rdrnd,+rdseed,+sahf,+serialize,+sgx,+sha,+shstk,+sse,+sse2,+sse3,+sse4.1,+sse4.2,+ssse3,+tsxldtrk,+uintr,+vaes,+vpclmulqdq,+waitpkg,+wbnoinvd,+x87,+xsave,+xsavec,+xsaveopt,+xsaves,-avx512er,-avx512pf,-avx512vp2intersect,-clzero,-fma4,-hreset,-kl,-lwp,-mwaitx,-prefetchwt1,-rtm,-sse4a,-tbm,-widekl,-xop" }
attributes #3 = { mustprogress nofree nosync nounwind readnone speculatable willreturn }
attributes #4 = { nofree nounwind "frame-pointer"="none" "no-trapping-math"="true" "stack-protector-buffer-size"="8" "target-cpu"="sapphirerapids" "target-features"="+64bit,+adx,+aes,+amx-bf16,+amx-int8,+amx-tile,+avx,+avx2,+avx512bf16,+avx512bitalg,+avx512bw,+avx512cd,+avx512dq,+avx512f,+avx512fp16,+avx512ifma,+avx512vbmi,+avx512vbmi2,+avx512vl,+avx512vnni,+avx512vpopcntdq,+avxvnni,+bmi,+bmi2,+cldemote,+clflushopt,+clwb,+cmov,+crc32,+cx16,+cx8,+enqcmd,+f16c,+fma,+fsgsbase,+fxsr,+gfni,+invpcid,+lzcnt,+mmx,+movbe,+movdir64b,+movdiri,+pclmul,+pconfig,+pku,+popcnt,+prfchw,+ptwrite,+rdpid,+rdrnd,+rdseed,+sahf,+serialize,+sgx,+sha,+shstk,+sse,+sse2,+sse3,+sse4.1,+sse4.2,+ssse3,+tsxldtrk,+uintr,+vaes,+vpclmulqdq,+waitpkg,+wbnoinvd,+x87,+xsave,+xsavec,+xsaveopt,+xsaves,-avx512er,-avx512pf,-avx512vp2intersect,-clzero,-fma4,-hreset,-kl,-lwp,-mwaitx,-prefetchwt1,-rtm,-sse4a,-tbm,-widekl,-xop" }
attributes #5 = { nofree nounwind }
attributes #6 = { nounwind }
attributes #7 = { cold nounwind }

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
!10 = distinct !{!10, !11, !12}
!11 = !{!"llvm.loop.mustprogress"}
!12 = !{!"llvm.loop.isvectorized", i32 1}
!13 = distinct !{!13, !11}
!14 = distinct !{!14, !11, !12}
!15 = distinct !{!15, !11}
!16 = distinct !{!16, !11, !12}
!17 = distinct !{!17, !11}
!18 = distinct !{!18, !11, !12}
!19 = distinct !{!19, !11}
!20 = distinct !{!20, !11}
!21 = distinct !{!21, !11}
!22 = distinct !{!22, !11}
!23 = distinct !{!23, !11}
!24 = distinct !{!24, !11}
!25 = distinct !{!25, !11}
!26 = !{!27, !27, i64 0}
!27 = !{!"any pointer", !8, i64 0}
!28 = distinct !{!28, !11}
!29 = distinct !{!29, !11}
