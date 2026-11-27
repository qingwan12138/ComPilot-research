; ModuleID = 'dependencies/polybench-c-4.2.1-beta/linear-algebra/blas/gemm/gemm.c'
source_filename = "dependencies/polybench-c-4.2.1-beta/linear-algebra/blas/gemm/gemm.c"
target datalayout = "e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-f80:128-n8:16:32:64-S128"
target triple = "x86_64-pc-linux-gnu"

%struct._IO_FILE = type { i32, i8*, i8*, i8*, i8*, i8*, i8*, i8*, i8*, i8*, i8*, i8*, %struct._IO_marker*, %struct._IO_FILE*, i32, i32, i64, i16, i8, [1 x i8], i8*, i64, %struct._IO_codecvt*, %struct._IO_wide_data*, %struct._IO_FILE*, i8*, i64, i32, [20 x i8] }
%struct._IO_marker = type opaque
%struct._IO_codecvt = type opaque
%struct._IO_wide_data = type opaque

@stderr = external local_unnamed_addr global %struct._IO_FILE*, align 8
@.str.1 = private unnamed_addr constant [23 x i8] c"==BEGIN DUMP_ARRAYS==\0A\00", align 1
@.str.2 = private unnamed_addr constant [15 x i8] c"begin dump: %s\00", align 1
@.str.3 = private unnamed_addr constant [2 x i8] c"C\00", align 1
@.str.5 = private unnamed_addr constant [8 x i8] c"%0.2lf \00", align 1
@.str.6 = private unnamed_addr constant [17 x i8] c"\0Aend   dump: %s\0A\00", align 1
@.str.7 = private unnamed_addr constant [23 x i8] c"==END   DUMP_ARRAYS==\0A\00", align 1

; Function Attrs: nounwind uwtable
define dso_local i32 @main(i32 noundef %0, i8** nocapture noundef readonly %1) local_unnamed_addr #0 {
  %3 = tail call i8* @polybench_alloc_data(i64 noundef 44000, i32 noundef 8) #7
  %4 = tail call i8* @polybench_alloc_data(i64 noundef 48000, i32 noundef 8) #7
  %5 = tail call i8* @polybench_alloc_data(i64 noundef 52800, i32 noundef 8) #7
  %6 = bitcast i8* %3 to [220 x double]*
  %7 = bitcast i8* %4 to [240 x double]*
  br label %8

8:                                                ; preds = %2, %37
  %9 = phi i64 [ 0, %2 ], [ %38, %37 ]
  %10 = insertelement <4 x i64> poison, i64 %9, i64 0
  %11 = shufflevector <4 x i64> %10, <4 x i64> poison, <4 x i32> zeroinitializer
  br label %12

12:                                               ; preds = %25, %8
  %13 = phi i64 [ 0, %8 ], [ %35, %25 ]
  %14 = phi <4 x i64> [ <i64 0, i64 1, i64 2, i64 3>, %8 ], [ %36, %25 ]
  %15 = mul nuw nsw <4 x i64> %14, %11
  %16 = trunc <4 x i64> %15 to <4 x i32>
  %17 = add <4 x i32> %16, <i32 1, i32 1, i32 1, i32 1>
  %18 = urem <4 x i32> %17, <i32 200, i32 200, i32 200, i32 200>
  %19 = sitofp <4 x i32> %18 to <4 x double>
  %20 = fdiv <4 x double> %19, <double 2.000000e+02, double 2.000000e+02, double 2.000000e+02, double 2.000000e+02>
  %21 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %9, i64 %13
  %22 = bitcast double* %21 to <4 x double>*
  store <4 x double> %20, <4 x double>* %22, align 8, !tbaa !6
  %23 = or i64 %13, 4
  %24 = icmp eq i64 %23, 220
  br i1 %24, label %37, label %25, !llvm.loop !10

25:                                               ; preds = %12
  %26 = add <4 x i64> %14, <i64 4, i64 4, i64 4, i64 4>
  %27 = mul nuw nsw <4 x i64> %26, %11
  %28 = trunc <4 x i64> %27 to <4 x i32>
  %29 = add <4 x i32> %28, <i32 1, i32 1, i32 1, i32 1>
  %30 = urem <4 x i32> %29, <i32 200, i32 200, i32 200, i32 200>
  %31 = sitofp <4 x i32> %30 to <4 x double>
  %32 = fdiv <4 x double> %31, <double 2.000000e+02, double 2.000000e+02, double 2.000000e+02, double 2.000000e+02>
  %33 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %9, i64 %23
  %34 = bitcast double* %33 to <4 x double>*
  store <4 x double> %32, <4 x double>* %34, align 8, !tbaa !6
  %35 = add nuw nsw i64 %13, 8
  %36 = add <4 x i64> %14, <i64 8, i64 8, i64 8, i64 8>
  br label %12

37:                                               ; preds = %12
  %38 = add nuw nsw i64 %9, 1
  %39 = icmp eq i64 %38, 200
  br i1 %39, label %40, label %8, !llvm.loop !13

40:                                               ; preds = %37, %76
  %41 = phi i64 [ %77, %76 ], [ 0, %37 ]
  %42 = insertelement <4 x i64> poison, i64 %41, i64 0
  %43 = shufflevector <4 x i64> %42, <4 x i64> poison, <4 x i32> zeroinitializer
  br label %44

44:                                               ; preds = %44, %40
  %45 = phi i64 [ 0, %40 ], [ %73, %44 ]
  %46 = phi <4 x i64> [ <i64 0, i64 1, i64 2, i64 3>, %40 ], [ %74, %44 ]
  %47 = add nuw nsw <4 x i64> %46, <i64 1, i64 1, i64 1, i64 1>
  %48 = mul nuw nsw <4 x i64> %47, %43
  %49 = trunc <4 x i64> %48 to <4 x i32>
  %50 = urem <4 x i32> %49, <i32 240, i32 240, i32 240, i32 240>
  %51 = sitofp <4 x i32> %50 to <4 x double>
  %52 = fdiv <4 x double> %51, <double 2.400000e+02, double 2.400000e+02, double 2.400000e+02, double 2.400000e+02>
  %53 = getelementptr inbounds [240 x double], [240 x double]* %7, i64 %41, i64 %45
  %54 = bitcast double* %53 to <4 x double>*
  store <4 x double> %52, <4 x double>* %54, align 8, !tbaa !6
  %55 = add nuw nsw i64 %45, 4
  %56 = add <4 x i64> %46, <i64 5, i64 5, i64 5, i64 5>
  %57 = mul nuw nsw <4 x i64> %56, %43
  %58 = trunc <4 x i64> %57 to <4 x i32>
  %59 = urem <4 x i32> %58, <i32 240, i32 240, i32 240, i32 240>
  %60 = sitofp <4 x i32> %59 to <4 x double>
  %61 = fdiv <4 x double> %60, <double 2.400000e+02, double 2.400000e+02, double 2.400000e+02, double 2.400000e+02>
  %62 = getelementptr inbounds [240 x double], [240 x double]* %7, i64 %41, i64 %55
  %63 = bitcast double* %62 to <4 x double>*
  store <4 x double> %61, <4 x double>* %63, align 8, !tbaa !6
  %64 = add nuw nsw i64 %45, 8
  %65 = add <4 x i64> %46, <i64 9, i64 9, i64 9, i64 9>
  %66 = mul nuw nsw <4 x i64> %65, %43
  %67 = trunc <4 x i64> %66 to <4 x i32>
  %68 = urem <4 x i32> %67, <i32 240, i32 240, i32 240, i32 240>
  %69 = sitofp <4 x i32> %68 to <4 x double>
  %70 = fdiv <4 x double> %69, <double 2.400000e+02, double 2.400000e+02, double 2.400000e+02, double 2.400000e+02>
  %71 = getelementptr inbounds [240 x double], [240 x double]* %7, i64 %41, i64 %64
  %72 = bitcast double* %71 to <4 x double>*
  store <4 x double> %70, <4 x double>* %72, align 8, !tbaa !6
  %73 = add nuw nsw i64 %45, 12
  %74 = add <4 x i64> %46, <i64 12, i64 12, i64 12, i64 12>
  %75 = icmp eq i64 %73, 240
  br i1 %75, label %76, label %44, !llvm.loop !14

76:                                               ; preds = %44
  %77 = add nuw nsw i64 %41, 1
  %78 = icmp eq i64 %77, 200
  br i1 %78, label %79, label %40, !llvm.loop !15

79:                                               ; preds = %76
  %80 = bitcast i8* %5 to [220 x double]*
  br label %81

81:                                               ; preds = %109, %79
  %82 = phi i64 [ %110, %109 ], [ 0, %79 ]
  %83 = insertelement <4 x i64> poison, i64 %82, i64 0
  %84 = shufflevector <4 x i64> %83, <4 x i64> poison, <4 x i32> zeroinitializer
  br label %85

85:                                               ; preds = %98, %81
  %86 = phi i64 [ 0, %81 ], [ %107, %98 ]
  %87 = phi <4 x i64> [ <i64 0, i64 1, i64 2, i64 3>, %81 ], [ %108, %98 ]
  %88 = add nuw nsw <4 x i64> %87, <i64 2, i64 2, i64 2, i64 2>
  %89 = mul nuw nsw <4 x i64> %88, %84
  %90 = trunc <4 x i64> %89 to <4 x i32>
  %91 = urem <4 x i32> %90, <i32 220, i32 220, i32 220, i32 220>
  %92 = sitofp <4 x i32> %91 to <4 x double>
  %93 = fdiv <4 x double> %92, <double 2.200000e+02, double 2.200000e+02, double 2.200000e+02, double 2.200000e+02>
  %94 = getelementptr inbounds [220 x double], [220 x double]* %80, i64 %82, i64 %86
  %95 = bitcast double* %94 to <4 x double>*
  store <4 x double> %93, <4 x double>* %95, align 8, !tbaa !6
  %96 = or i64 %86, 4
  %97 = icmp eq i64 %96, 220
  br i1 %97, label %109, label %98, !llvm.loop !16

98:                                               ; preds = %85
  %99 = add <4 x i64> %87, <i64 6, i64 6, i64 6, i64 6>
  %100 = mul nuw nsw <4 x i64> %99, %84
  %101 = trunc <4 x i64> %100 to <4 x i32>
  %102 = urem <4 x i32> %101, <i32 220, i32 220, i32 220, i32 220>
  %103 = sitofp <4 x i32> %102 to <4 x double>
  %104 = fdiv <4 x double> %103, <double 2.200000e+02, double 2.200000e+02, double 2.200000e+02, double 2.200000e+02>
  %105 = getelementptr inbounds [220 x double], [220 x double]* %80, i64 %82, i64 %96
  %106 = bitcast double* %105 to <4 x double>*
  store <4 x double> %104, <4 x double>* %106, align 8, !tbaa !6
  %107 = add nuw nsw i64 %86, 8
  %108 = add <4 x i64> %87, <i64 8, i64 8, i64 8, i64 8>
  br label %85

109:                                              ; preds = %85
  %110 = add nuw nsw i64 %82, 1
  %111 = icmp eq i64 %110, 240
  br i1 %111, label %112, label %81, !llvm.loop !17

112:                                              ; preds = %109
  tail call void (...) @polybench_timer_start() #7
  br label %113

113:                                              ; preds = %526, %112
  %114 = phi i64 [ 0, %112 ], [ %527, %526 ]
  %115 = mul nuw nsw i64 %114, 1760
  %116 = getelementptr i8, i8* %3, i64 %115
  %117 = add nuw i64 %115, 1760
  %118 = getelementptr i8, i8* %3, i64 %117
  %119 = mul nuw nsw i64 %114, 1920
  %120 = or i64 %119, 8
  %121 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 0
  %122 = bitcast double* %121 to <4 x double>*
  %123 = load <4 x double>, <4 x double>* %122, align 8, !tbaa !6
  %124 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 4
  %125 = bitcast double* %124 to <4 x double>*
  %126 = load <4 x double>, <4 x double>* %125, align 8, !tbaa !6
  %127 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 8
  %128 = bitcast double* %127 to <4 x double>*
  %129 = load <4 x double>, <4 x double>* %128, align 8, !tbaa !6
  %130 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 12
  %131 = bitcast double* %130 to <4 x double>*
  %132 = load <4 x double>, <4 x double>* %131, align 8, !tbaa !6
  %133 = fmul <4 x double> %123, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %134 = fmul <4 x double> %126, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %135 = fmul <4 x double> %129, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %136 = fmul <4 x double> %132, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %137 = bitcast double* %121 to <4 x double>*
  store <4 x double> %133, <4 x double>* %137, align 8, !tbaa !6
  %138 = bitcast double* %124 to <4 x double>*
  store <4 x double> %134, <4 x double>* %138, align 8, !tbaa !6
  %139 = bitcast double* %127 to <4 x double>*
  store <4 x double> %135, <4 x double>* %139, align 8, !tbaa !6
  %140 = bitcast double* %130 to <4 x double>*
  store <4 x double> %136, <4 x double>* %140, align 8, !tbaa !6
  %141 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 16
  %142 = bitcast double* %141 to <4 x double>*
  %143 = load <4 x double>, <4 x double>* %142, align 8, !tbaa !6
  %144 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 20
  %145 = bitcast double* %144 to <4 x double>*
  %146 = load <4 x double>, <4 x double>* %145, align 8, !tbaa !6
  %147 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 24
  %148 = bitcast double* %147 to <4 x double>*
  %149 = load <4 x double>, <4 x double>* %148, align 8, !tbaa !6
  %150 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 28
  %151 = bitcast double* %150 to <4 x double>*
  %152 = load <4 x double>, <4 x double>* %151, align 8, !tbaa !6
  %153 = fmul <4 x double> %143, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %154 = fmul <4 x double> %146, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %155 = fmul <4 x double> %149, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %156 = fmul <4 x double> %152, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %157 = bitcast double* %141 to <4 x double>*
  store <4 x double> %153, <4 x double>* %157, align 8, !tbaa !6
  %158 = bitcast double* %144 to <4 x double>*
  store <4 x double> %154, <4 x double>* %158, align 8, !tbaa !6
  %159 = bitcast double* %147 to <4 x double>*
  store <4 x double> %155, <4 x double>* %159, align 8, !tbaa !6
  %160 = bitcast double* %150 to <4 x double>*
  store <4 x double> %156, <4 x double>* %160, align 8, !tbaa !6
  %161 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 32
  %162 = bitcast double* %161 to <4 x double>*
  %163 = load <4 x double>, <4 x double>* %162, align 8, !tbaa !6
  %164 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 36
  %165 = bitcast double* %164 to <4 x double>*
  %166 = load <4 x double>, <4 x double>* %165, align 8, !tbaa !6
  %167 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 40
  %168 = bitcast double* %167 to <4 x double>*
  %169 = load <4 x double>, <4 x double>* %168, align 8, !tbaa !6
  %170 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 44
  %171 = bitcast double* %170 to <4 x double>*
  %172 = load <4 x double>, <4 x double>* %171, align 8, !tbaa !6
  %173 = fmul <4 x double> %163, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %174 = fmul <4 x double> %166, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %175 = fmul <4 x double> %169, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %176 = fmul <4 x double> %172, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %177 = bitcast double* %161 to <4 x double>*
  store <4 x double> %173, <4 x double>* %177, align 8, !tbaa !6
  %178 = bitcast double* %164 to <4 x double>*
  store <4 x double> %174, <4 x double>* %178, align 8, !tbaa !6
  %179 = bitcast double* %167 to <4 x double>*
  store <4 x double> %175, <4 x double>* %179, align 8, !tbaa !6
  %180 = bitcast double* %170 to <4 x double>*
  store <4 x double> %176, <4 x double>* %180, align 8, !tbaa !6
  %181 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 48
  %182 = bitcast double* %181 to <4 x double>*
  %183 = load <4 x double>, <4 x double>* %182, align 8, !tbaa !6
  %184 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 52
  %185 = bitcast double* %184 to <4 x double>*
  %186 = load <4 x double>, <4 x double>* %185, align 8, !tbaa !6
  %187 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 56
  %188 = bitcast double* %187 to <4 x double>*
  %189 = load <4 x double>, <4 x double>* %188, align 8, !tbaa !6
  %190 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 60
  %191 = bitcast double* %190 to <4 x double>*
  %192 = load <4 x double>, <4 x double>* %191, align 8, !tbaa !6
  %193 = fmul <4 x double> %183, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %194 = fmul <4 x double> %186, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %195 = fmul <4 x double> %189, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %196 = fmul <4 x double> %192, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %197 = bitcast double* %181 to <4 x double>*
  store <4 x double> %193, <4 x double>* %197, align 8, !tbaa !6
  %198 = bitcast double* %184 to <4 x double>*
  store <4 x double> %194, <4 x double>* %198, align 8, !tbaa !6
  %199 = bitcast double* %187 to <4 x double>*
  store <4 x double> %195, <4 x double>* %199, align 8, !tbaa !6
  %200 = bitcast double* %190 to <4 x double>*
  store <4 x double> %196, <4 x double>* %200, align 8, !tbaa !6
  %201 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 64
  %202 = bitcast double* %201 to <4 x double>*
  %203 = load <4 x double>, <4 x double>* %202, align 8, !tbaa !6
  %204 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 68
  %205 = bitcast double* %204 to <4 x double>*
  %206 = load <4 x double>, <4 x double>* %205, align 8, !tbaa !6
  %207 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 72
  %208 = bitcast double* %207 to <4 x double>*
  %209 = load <4 x double>, <4 x double>* %208, align 8, !tbaa !6
  %210 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 76
  %211 = bitcast double* %210 to <4 x double>*
  %212 = load <4 x double>, <4 x double>* %211, align 8, !tbaa !6
  %213 = fmul <4 x double> %203, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %214 = fmul <4 x double> %206, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %215 = fmul <4 x double> %209, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %216 = fmul <4 x double> %212, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %217 = bitcast double* %201 to <4 x double>*
  store <4 x double> %213, <4 x double>* %217, align 8, !tbaa !6
  %218 = bitcast double* %204 to <4 x double>*
  store <4 x double> %214, <4 x double>* %218, align 8, !tbaa !6
  %219 = bitcast double* %207 to <4 x double>*
  store <4 x double> %215, <4 x double>* %219, align 8, !tbaa !6
  %220 = bitcast double* %210 to <4 x double>*
  store <4 x double> %216, <4 x double>* %220, align 8, !tbaa !6
  %221 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 80
  %222 = bitcast double* %221 to <4 x double>*
  %223 = load <4 x double>, <4 x double>* %222, align 8, !tbaa !6
  %224 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 84
  %225 = bitcast double* %224 to <4 x double>*
  %226 = load <4 x double>, <4 x double>* %225, align 8, !tbaa !6
  %227 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 88
  %228 = bitcast double* %227 to <4 x double>*
  %229 = load <4 x double>, <4 x double>* %228, align 8, !tbaa !6
  %230 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 92
  %231 = bitcast double* %230 to <4 x double>*
  %232 = load <4 x double>, <4 x double>* %231, align 8, !tbaa !6
  %233 = fmul <4 x double> %223, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %234 = fmul <4 x double> %226, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %235 = fmul <4 x double> %229, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %236 = fmul <4 x double> %232, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %237 = bitcast double* %221 to <4 x double>*
  store <4 x double> %233, <4 x double>* %237, align 8, !tbaa !6
  %238 = bitcast double* %224 to <4 x double>*
  store <4 x double> %234, <4 x double>* %238, align 8, !tbaa !6
  %239 = bitcast double* %227 to <4 x double>*
  store <4 x double> %235, <4 x double>* %239, align 8, !tbaa !6
  %240 = bitcast double* %230 to <4 x double>*
  store <4 x double> %236, <4 x double>* %240, align 8, !tbaa !6
  %241 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 96
  %242 = bitcast double* %241 to <4 x double>*
  %243 = load <4 x double>, <4 x double>* %242, align 8, !tbaa !6
  %244 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 100
  %245 = bitcast double* %244 to <4 x double>*
  %246 = load <4 x double>, <4 x double>* %245, align 8, !tbaa !6
  %247 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 104
  %248 = bitcast double* %247 to <4 x double>*
  %249 = load <4 x double>, <4 x double>* %248, align 8, !tbaa !6
  %250 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 108
  %251 = bitcast double* %250 to <4 x double>*
  %252 = load <4 x double>, <4 x double>* %251, align 8, !tbaa !6
  %253 = fmul <4 x double> %243, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %254 = fmul <4 x double> %246, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %255 = fmul <4 x double> %249, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %256 = fmul <4 x double> %252, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %257 = bitcast double* %241 to <4 x double>*
  store <4 x double> %253, <4 x double>* %257, align 8, !tbaa !6
  %258 = bitcast double* %244 to <4 x double>*
  store <4 x double> %254, <4 x double>* %258, align 8, !tbaa !6
  %259 = bitcast double* %247 to <4 x double>*
  store <4 x double> %255, <4 x double>* %259, align 8, !tbaa !6
  %260 = bitcast double* %250 to <4 x double>*
  store <4 x double> %256, <4 x double>* %260, align 8, !tbaa !6
  %261 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 112
  %262 = bitcast double* %261 to <4 x double>*
  %263 = load <4 x double>, <4 x double>* %262, align 8, !tbaa !6
  %264 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 116
  %265 = bitcast double* %264 to <4 x double>*
  %266 = load <4 x double>, <4 x double>* %265, align 8, !tbaa !6
  %267 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 120
  %268 = bitcast double* %267 to <4 x double>*
  %269 = load <4 x double>, <4 x double>* %268, align 8, !tbaa !6
  %270 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 124
  %271 = bitcast double* %270 to <4 x double>*
  %272 = load <4 x double>, <4 x double>* %271, align 8, !tbaa !6
  %273 = fmul <4 x double> %263, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %274 = fmul <4 x double> %266, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %275 = fmul <4 x double> %269, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %276 = fmul <4 x double> %272, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %277 = bitcast double* %261 to <4 x double>*
  store <4 x double> %273, <4 x double>* %277, align 8, !tbaa !6
  %278 = bitcast double* %264 to <4 x double>*
  store <4 x double> %274, <4 x double>* %278, align 8, !tbaa !6
  %279 = bitcast double* %267 to <4 x double>*
  store <4 x double> %275, <4 x double>* %279, align 8, !tbaa !6
  %280 = bitcast double* %270 to <4 x double>*
  store <4 x double> %276, <4 x double>* %280, align 8, !tbaa !6
  %281 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 128
  %282 = bitcast double* %281 to <4 x double>*
  %283 = load <4 x double>, <4 x double>* %282, align 8, !tbaa !6
  %284 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 132
  %285 = bitcast double* %284 to <4 x double>*
  %286 = load <4 x double>, <4 x double>* %285, align 8, !tbaa !6
  %287 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 136
  %288 = bitcast double* %287 to <4 x double>*
  %289 = load <4 x double>, <4 x double>* %288, align 8, !tbaa !6
  %290 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 140
  %291 = bitcast double* %290 to <4 x double>*
  %292 = load <4 x double>, <4 x double>* %291, align 8, !tbaa !6
  %293 = fmul <4 x double> %283, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %294 = fmul <4 x double> %286, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %295 = fmul <4 x double> %289, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %296 = fmul <4 x double> %292, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %297 = bitcast double* %281 to <4 x double>*
  store <4 x double> %293, <4 x double>* %297, align 8, !tbaa !6
  %298 = bitcast double* %284 to <4 x double>*
  store <4 x double> %294, <4 x double>* %298, align 8, !tbaa !6
  %299 = bitcast double* %287 to <4 x double>*
  store <4 x double> %295, <4 x double>* %299, align 8, !tbaa !6
  %300 = bitcast double* %290 to <4 x double>*
  store <4 x double> %296, <4 x double>* %300, align 8, !tbaa !6
  %301 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 144
  %302 = bitcast double* %301 to <4 x double>*
  %303 = load <4 x double>, <4 x double>* %302, align 8, !tbaa !6
  %304 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 148
  %305 = bitcast double* %304 to <4 x double>*
  %306 = load <4 x double>, <4 x double>* %305, align 8, !tbaa !6
  %307 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 152
  %308 = bitcast double* %307 to <4 x double>*
  %309 = load <4 x double>, <4 x double>* %308, align 8, !tbaa !6
  %310 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 156
  %311 = bitcast double* %310 to <4 x double>*
  %312 = load <4 x double>, <4 x double>* %311, align 8, !tbaa !6
  %313 = fmul <4 x double> %303, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %314 = fmul <4 x double> %306, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %315 = fmul <4 x double> %309, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %316 = fmul <4 x double> %312, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %317 = bitcast double* %301 to <4 x double>*
  store <4 x double> %313, <4 x double>* %317, align 8, !tbaa !6
  %318 = bitcast double* %304 to <4 x double>*
  store <4 x double> %314, <4 x double>* %318, align 8, !tbaa !6
  %319 = bitcast double* %307 to <4 x double>*
  store <4 x double> %315, <4 x double>* %319, align 8, !tbaa !6
  %320 = bitcast double* %310 to <4 x double>*
  store <4 x double> %316, <4 x double>* %320, align 8, !tbaa !6
  %321 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 160
  %322 = bitcast double* %321 to <4 x double>*
  %323 = load <4 x double>, <4 x double>* %322, align 8, !tbaa !6
  %324 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 164
  %325 = bitcast double* %324 to <4 x double>*
  %326 = load <4 x double>, <4 x double>* %325, align 8, !tbaa !6
  %327 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 168
  %328 = bitcast double* %327 to <4 x double>*
  %329 = load <4 x double>, <4 x double>* %328, align 8, !tbaa !6
  %330 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 172
  %331 = bitcast double* %330 to <4 x double>*
  %332 = load <4 x double>, <4 x double>* %331, align 8, !tbaa !6
  %333 = fmul <4 x double> %323, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %334 = fmul <4 x double> %326, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %335 = fmul <4 x double> %329, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %336 = fmul <4 x double> %332, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %337 = bitcast double* %321 to <4 x double>*
  store <4 x double> %333, <4 x double>* %337, align 8, !tbaa !6
  %338 = bitcast double* %324 to <4 x double>*
  store <4 x double> %334, <4 x double>* %338, align 8, !tbaa !6
  %339 = bitcast double* %327 to <4 x double>*
  store <4 x double> %335, <4 x double>* %339, align 8, !tbaa !6
  %340 = bitcast double* %330 to <4 x double>*
  store <4 x double> %336, <4 x double>* %340, align 8, !tbaa !6
  %341 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 176
  %342 = bitcast double* %341 to <4 x double>*
  %343 = load <4 x double>, <4 x double>* %342, align 8, !tbaa !6
  %344 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 180
  %345 = bitcast double* %344 to <4 x double>*
  %346 = load <4 x double>, <4 x double>* %345, align 8, !tbaa !6
  %347 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 184
  %348 = bitcast double* %347 to <4 x double>*
  %349 = load <4 x double>, <4 x double>* %348, align 8, !tbaa !6
  %350 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 188
  %351 = bitcast double* %350 to <4 x double>*
  %352 = load <4 x double>, <4 x double>* %351, align 8, !tbaa !6
  %353 = fmul <4 x double> %343, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %354 = fmul <4 x double> %346, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %355 = fmul <4 x double> %349, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %356 = fmul <4 x double> %352, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %357 = bitcast double* %341 to <4 x double>*
  store <4 x double> %353, <4 x double>* %357, align 8, !tbaa !6
  %358 = bitcast double* %344 to <4 x double>*
  store <4 x double> %354, <4 x double>* %358, align 8, !tbaa !6
  %359 = bitcast double* %347 to <4 x double>*
  store <4 x double> %355, <4 x double>* %359, align 8, !tbaa !6
  %360 = bitcast double* %350 to <4 x double>*
  store <4 x double> %356, <4 x double>* %360, align 8, !tbaa !6
  %361 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 192
  %362 = bitcast double* %361 to <4 x double>*
  %363 = load <4 x double>, <4 x double>* %362, align 8, !tbaa !6
  %364 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 196
  %365 = bitcast double* %364 to <4 x double>*
  %366 = load <4 x double>, <4 x double>* %365, align 8, !tbaa !6
  %367 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 200
  %368 = bitcast double* %367 to <4 x double>*
  %369 = load <4 x double>, <4 x double>* %368, align 8, !tbaa !6
  %370 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 204
  %371 = bitcast double* %370 to <4 x double>*
  %372 = load <4 x double>, <4 x double>* %371, align 8, !tbaa !6
  %373 = fmul <4 x double> %363, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %374 = fmul <4 x double> %366, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %375 = fmul <4 x double> %369, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %376 = fmul <4 x double> %372, <double 1.200000e+00, double 1.200000e+00, double 1.200000e+00, double 1.200000e+00>
  %377 = bitcast double* %361 to <4 x double>*
  store <4 x double> %373, <4 x double>* %377, align 8, !tbaa !6
  %378 = bitcast double* %364 to <4 x double>*
  store <4 x double> %374, <4 x double>* %378, align 8, !tbaa !6
  %379 = bitcast double* %367 to <4 x double>*
  store <4 x double> %375, <4 x double>* %379, align 8, !tbaa !6
  %380 = bitcast double* %370 to <4 x double>*
  store <4 x double> %376, <4 x double>* %380, align 8, !tbaa !6
  %381 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 208
  %382 = load double, double* %381, align 8, !tbaa !6
  %383 = fmul double %382, 1.200000e+00
  store double %383, double* %381, align 8, !tbaa !6
  %384 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 209
  %385 = load double, double* %384, align 8, !tbaa !6
  %386 = fmul double %385, 1.200000e+00
  store double %386, double* %384, align 8, !tbaa !6
  %387 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 210
  %388 = load double, double* %387, align 8, !tbaa !6
  %389 = fmul double %388, 1.200000e+00
  store double %389, double* %387, align 8, !tbaa !6
  %390 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 211
  %391 = load double, double* %390, align 8, !tbaa !6
  %392 = fmul double %391, 1.200000e+00
  store double %392, double* %390, align 8, !tbaa !6
  %393 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 212
  %394 = load double, double* %393, align 8, !tbaa !6
  %395 = fmul double %394, 1.200000e+00
  store double %395, double* %393, align 8, !tbaa !6
  %396 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 213
  %397 = load double, double* %396, align 8, !tbaa !6
  %398 = fmul double %397, 1.200000e+00
  store double %398, double* %396, align 8, !tbaa !6
  %399 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 214
  %400 = load double, double* %399, align 8, !tbaa !6
  %401 = fmul double %400, 1.200000e+00
  store double %401, double* %399, align 8, !tbaa !6
  %402 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 215
  %403 = load double, double* %402, align 8, !tbaa !6
  %404 = fmul double %403, 1.200000e+00
  store double %404, double* %402, align 8, !tbaa !6
  %405 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 216
  %406 = load double, double* %405, align 8, !tbaa !6
  %407 = fmul double %406, 1.200000e+00
  store double %407, double* %405, align 8, !tbaa !6
  %408 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 217
  %409 = load double, double* %408, align 8, !tbaa !6
  %410 = fmul double %409, 1.200000e+00
  store double %410, double* %408, align 8, !tbaa !6
  %411 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 218
  %412 = load double, double* %411, align 8, !tbaa !6
  %413 = fmul double %412, 1.200000e+00
  store double %413, double* %411, align 8, !tbaa !6
  %414 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 219
  %415 = load double, double* %414, align 8, !tbaa !6
  %416 = fmul double %415, 1.200000e+00
  store double %416, double* %414, align 8, !tbaa !6
  br label %417

417:                                              ; preds = %113, %523
  %418 = phi i64 [ %524, %523 ], [ 0, %113 ]
  %419 = shl nuw nsw i64 %418, 3
  %420 = mul nuw nsw i64 %418, 1760
  %421 = getelementptr inbounds [240 x double], [240 x double]* %7, i64 %114, i64 %418
  %422 = add nuw i64 %420, 1760
  %423 = getelementptr i8, i8* %5, i64 %422
  %424 = getelementptr i8, i8* %5, i64 %420
  %425 = add nuw i64 %120, %419
  %426 = getelementptr i8, i8* %4, i64 %425
  %427 = add nuw i64 %119, %419
  %428 = getelementptr i8, i8* %4, i64 %427
  %429 = icmp ult i8* %116, %426
  %430 = icmp ult i8* %428, %118
  %431 = and i1 %429, %430
  %432 = icmp ult i8* %116, %423
  %433 = icmp ult i8* %424, %118
  %434 = and i1 %432, %433
  %435 = or i1 %431, %434
  br i1 %435, label %486, label %436

436:                                              ; preds = %417
  %437 = load double, double* %421, align 8, !tbaa !6, !alias.scope !18
  %438 = insertelement <4 x double> poison, double %437, i64 0
  %439 = insertelement <4 x double> poison, double %437, i64 0
  %440 = insertelement <4 x double> poison, double %437, i64 0
  %441 = insertelement <4 x double> poison, double %437, i64 0
  %442 = fmul <4 x double> %438, <double 1.500000e+00, double poison, double poison, double poison>
  %443 = shufflevector <4 x double> %442, <4 x double> poison, <4 x i32> zeroinitializer
  %444 = fmul <4 x double> %439, <double 1.500000e+00, double poison, double poison, double poison>
  %445 = shufflevector <4 x double> %444, <4 x double> poison, <4 x i32> zeroinitializer
  %446 = fmul <4 x double> %440, <double 1.500000e+00, double poison, double poison, double poison>
  %447 = shufflevector <4 x double> %446, <4 x double> poison, <4 x i32> zeroinitializer
  %448 = fmul <4 x double> %441, <double 1.500000e+00, double poison, double poison, double poison>
  %449 = shufflevector <4 x double> %448, <4 x double> poison, <4 x i32> zeroinitializer
  br label %450

450:                                              ; preds = %436, %450
  %451 = phi i64 [ %484, %450 ], [ 0, %436 ]
  %452 = getelementptr inbounds [220 x double], [220 x double]* %80, i64 %418, i64 %451
  %453 = bitcast double* %452 to <4 x double>*
  %454 = load <4 x double>, <4 x double>* %453, align 8, !tbaa !6, !alias.scope !21
  %455 = getelementptr inbounds double, double* %452, i64 4
  %456 = bitcast double* %455 to <4 x double>*
  %457 = load <4 x double>, <4 x double>* %456, align 8, !tbaa !6, !alias.scope !21
  %458 = getelementptr inbounds double, double* %452, i64 8
  %459 = bitcast double* %458 to <4 x double>*
  %460 = load <4 x double>, <4 x double>* %459, align 8, !tbaa !6, !alias.scope !21
  %461 = getelementptr inbounds double, double* %452, i64 12
  %462 = bitcast double* %461 to <4 x double>*
  %463 = load <4 x double>, <4 x double>* %462, align 8, !tbaa !6, !alias.scope !21
  %464 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 %451
  %465 = bitcast double* %464 to <4 x double>*
  %466 = load <4 x double>, <4 x double>* %465, align 8, !tbaa !6, !alias.scope !23, !noalias !25
  %467 = getelementptr inbounds double, double* %464, i64 4
  %468 = bitcast double* %467 to <4 x double>*
  %469 = load <4 x double>, <4 x double>* %468, align 8, !tbaa !6, !alias.scope !23, !noalias !25
  %470 = getelementptr inbounds double, double* %464, i64 8
  %471 = bitcast double* %470 to <4 x double>*
  %472 = load <4 x double>, <4 x double>* %471, align 8, !tbaa !6, !alias.scope !23, !noalias !25
  %473 = getelementptr inbounds double, double* %464, i64 12
  %474 = bitcast double* %473 to <4 x double>*
  %475 = load <4 x double>, <4 x double>* %474, align 8, !tbaa !6, !alias.scope !23, !noalias !25
  %476 = call <4 x double> @llvm.fmuladd.v4f64(<4 x double> %443, <4 x double> %454, <4 x double> %466)
  %477 = call <4 x double> @llvm.fmuladd.v4f64(<4 x double> %445, <4 x double> %457, <4 x double> %469)
  %478 = call <4 x double> @llvm.fmuladd.v4f64(<4 x double> %447, <4 x double> %460, <4 x double> %472)
  %479 = call <4 x double> @llvm.fmuladd.v4f64(<4 x double> %449, <4 x double> %463, <4 x double> %475)
  %480 = bitcast double* %464 to <4 x double>*
  store <4 x double> %476, <4 x double>* %480, align 8, !tbaa !6, !alias.scope !23, !noalias !25
  %481 = bitcast double* %467 to <4 x double>*
  store <4 x double> %477, <4 x double>* %481, align 8, !tbaa !6, !alias.scope !23, !noalias !25
  %482 = bitcast double* %470 to <4 x double>*
  store <4 x double> %478, <4 x double>* %482, align 8, !tbaa !6, !alias.scope !23, !noalias !25
  %483 = bitcast double* %473 to <4 x double>*
  store <4 x double> %479, <4 x double>* %483, align 8, !tbaa !6, !alias.scope !23, !noalias !25
  %484 = add nuw i64 %451, 16
  %485 = icmp eq i64 %484, 208
  br i1 %485, label %486, label %450, !llvm.loop !26

486:                                              ; preds = %450, %417
  %487 = phi i64 [ 0, %417 ], [ 208, %450 ]
  br label %488

488:                                              ; preds = %488, %486
  %489 = phi i64 [ %487, %486 ], [ %521, %488 ]
  %490 = load double, double* %421, align 8, !tbaa !6
  %491 = fmul double %490, 1.500000e+00
  %492 = getelementptr inbounds [220 x double], [220 x double]* %80, i64 %418, i64 %489
  %493 = load double, double* %492, align 8, !tbaa !6
  %494 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 %489
  %495 = load double, double* %494, align 8, !tbaa !6
  %496 = tail call double @llvm.fmuladd.f64(double %491, double %493, double %495) #7
  store double %496, double* %494, align 8, !tbaa !6
  %497 = or i64 %489, 1
  %498 = load double, double* %421, align 8, !tbaa !6
  %499 = fmul double %498, 1.500000e+00
  %500 = getelementptr inbounds [220 x double], [220 x double]* %80, i64 %418, i64 %497
  %501 = load double, double* %500, align 8, !tbaa !6
  %502 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 %497
  %503 = load double, double* %502, align 8, !tbaa !6
  %504 = tail call double @llvm.fmuladd.f64(double %499, double %501, double %503) #7
  store double %504, double* %502, align 8, !tbaa !6
  %505 = or i64 %489, 2
  %506 = load double, double* %421, align 8, !tbaa !6
  %507 = fmul double %506, 1.500000e+00
  %508 = getelementptr inbounds [220 x double], [220 x double]* %80, i64 %418, i64 %505
  %509 = load double, double* %508, align 8, !tbaa !6
  %510 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 %505
  %511 = load double, double* %510, align 8, !tbaa !6
  %512 = tail call double @llvm.fmuladd.f64(double %507, double %509, double %511) #7
  store double %512, double* %510, align 8, !tbaa !6
  %513 = or i64 %489, 3
  %514 = load double, double* %421, align 8, !tbaa !6
  %515 = fmul double %514, 1.500000e+00
  %516 = getelementptr inbounds [220 x double], [220 x double]* %80, i64 %418, i64 %513
  %517 = load double, double* %516, align 8, !tbaa !6
  %518 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %114, i64 %513
  %519 = load double, double* %518, align 8, !tbaa !6
  %520 = tail call double @llvm.fmuladd.f64(double %515, double %517, double %519) #7
  store double %520, double* %518, align 8, !tbaa !6
  %521 = add nuw nsw i64 %489, 4
  %522 = icmp eq i64 %521, 220
  br i1 %522, label %523, label %488, !llvm.loop !27

523:                                              ; preds = %488
  %524 = add nuw nsw i64 %418, 1
  %525 = icmp eq i64 %524, 240
  br i1 %525, label %526, label %417, !llvm.loop !28

526:                                              ; preds = %523
  %527 = add nuw nsw i64 %114, 1
  %528 = icmp eq i64 %527, 200
  br i1 %528, label %529, label %113, !llvm.loop !29

529:                                              ; preds = %526
  tail call void (...) @polybench_timer_stop() #7
  tail call void (...) @polybench_timer_print() #7
  %530 = icmp sgt i32 %0, 42
  br i1 %530, label %531, label %567

531:                                              ; preds = %529
  %532 = load i8*, i8** %1, align 8, !tbaa !30
  %533 = load i8, i8* %532, align 1
  %534 = icmp eq i8 %533, 0
  br i1 %534, label %535, label %567

535:                                              ; preds = %531
  %536 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !30
  %537 = tail call i64 @fwrite(i8* getelementptr inbounds ([23 x i8], [23 x i8]* @.str.1, i64 0, i64 0), i64 22, i64 1, %struct._IO_FILE* %536) #8
  %538 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !30
  %539 = tail call i32 (%struct._IO_FILE*, i8*, ...) @fprintf(%struct._IO_FILE* noundef %538, i8* noundef getelementptr inbounds ([15 x i8], [15 x i8]* @.str.2, i64 0, i64 0), i8* noundef getelementptr inbounds ([2 x i8], [2 x i8]* @.str.3, i64 0, i64 0)) #8
  br label %540

540:                                              ; preds = %559, %535
  %541 = phi i64 [ 0, %535 ], [ %560, %559 ]
  %542 = mul nuw nsw i64 %541, 200
  br label %543

543:                                              ; preds = %552, %540
  %544 = phi i64 [ 0, %540 ], [ %557, %552 ]
  %545 = add nuw nsw i64 %544, %542
  %546 = trunc i64 %545 to i32
  %547 = urem i32 %546, 20
  %548 = icmp eq i32 %547, 0
  br i1 %548, label %549, label %552

549:                                              ; preds = %543
  %550 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !30
  %551 = tail call i32 @fputc(i32 10, %struct._IO_FILE* %550) #7
  br label %552

552:                                              ; preds = %549, %543
  %553 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !30
  %554 = getelementptr inbounds [220 x double], [220 x double]* %6, i64 %541, i64 %544
  %555 = load double, double* %554, align 8, !tbaa !6
  %556 = tail call i32 (%struct._IO_FILE*, i8*, ...) @fprintf(%struct._IO_FILE* noundef %553, i8* noundef getelementptr inbounds ([8 x i8], [8 x i8]* @.str.5, i64 0, i64 0), double noundef %555) #8
  %557 = add nuw nsw i64 %544, 1
  %558 = icmp eq i64 %557, 220
  br i1 %558, label %559, label %543, !llvm.loop !32

559:                                              ; preds = %552
  %560 = add nuw nsw i64 %541, 1
  %561 = icmp eq i64 %560, 200
  br i1 %561, label %562, label %540, !llvm.loop !33

562:                                              ; preds = %559
  %563 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !30
  %564 = tail call i32 (%struct._IO_FILE*, i8*, ...) @fprintf(%struct._IO_FILE* noundef %563, i8* noundef getelementptr inbounds ([17 x i8], [17 x i8]* @.str.6, i64 0, i64 0), i8* noundef getelementptr inbounds ([2 x i8], [2 x i8]* @.str.3, i64 0, i64 0)) #8
  %565 = load %struct._IO_FILE*, %struct._IO_FILE** @stderr, align 8, !tbaa !30
  %566 = tail call i64 @fwrite(i8* getelementptr inbounds ([23 x i8], [23 x i8]* @.str.7, i64 0, i64 0), i64 22, i64 1, %struct._IO_FILE* %565) #8
  br label %567

567:                                              ; preds = %562, %531, %529
  tail call void @free(i8* noundef nonnull %3) #7
  tail call void @free(i8* noundef %4) #7
  tail call void @free(i8* noundef %5) #7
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
!10 = distinct !{!10, !11, !12}
!11 = !{!"llvm.loop.mustprogress"}
!12 = !{!"llvm.loop.isvectorized", i32 1}
!13 = distinct !{!13, !11}
!14 = distinct !{!14, !11, !12}
!15 = distinct !{!15, !11}
!16 = distinct !{!16, !11, !12}
!17 = distinct !{!17, !11}
!18 = !{!19}
!19 = distinct !{!19, !20}
!20 = distinct !{!20, !"LVerDomain"}
!21 = !{!22}
!22 = distinct !{!22, !20}
!23 = !{!24}
!24 = distinct !{!24, !20}
!25 = !{!19, !22}
!26 = distinct !{!26, !11, !12}
!27 = distinct !{!27, !11, !12}
!28 = distinct !{!28, !11}
!29 = distinct !{!29, !11}
!30 = !{!31, !31, i64 0}
!31 = !{!"any pointer", !8, i64 0}
!32 = distinct !{!32, !11}
!33 = distinct !{!33, !11}
