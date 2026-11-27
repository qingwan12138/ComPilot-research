	.text
	.file	"gemm.c"
	.section	.rodata.cst32,"aM",@progbits,32
	.p2align	5                               # -- Begin function main
.LCPI0_0:
	.quad	0                               # 0x0
	.quad	1                               # 0x1
	.quad	2                               # 0x2
	.quad	3                               # 0x3
	.section	.rodata.cst4,"aM",@progbits,4
	.p2align	2
.LCPI0_1:
	.long	1374389535                      # 0x51eb851f
.LCPI0_3:
	.long	200                             # 0xc8
.LCPI0_7:
	.long	2290649225                      # 0x88888889
.LCPI0_8:
	.long	240                             # 0xf0
.LCPI0_14:
	.long	156180629                       # 0x94f2095
.LCPI0_15:
	.long	220                             # 0xdc
	.section	.rodata.cst16,"aM",@progbits,16
	.p2align	4
.LCPI0_2:
	.long	1                               # 0x1
	.long	5                               # 0x5
	.long	3                               # 0x3
	.long	7                               # 0x7
	.section	.rodata.cst8,"aM",@progbits,8
	.p2align	3
.LCPI0_4:
	.quad	0x4069000000000000              # double 200
.LCPI0_5:
	.quad	4                               # 0x4
.LCPI0_6:
	.quad	8                               # 0x8
.LCPI0_9:
	.quad	0x406e000000000000              # double 240
.LCPI0_10:
	.quad	5                               # 0x5
.LCPI0_11:
	.quad	9                               # 0x9
.LCPI0_12:
	.quad	12                              # 0xc
.LCPI0_13:
	.quad	2                               # 0x2
.LCPI0_16:
	.quad	0x406b800000000000              # double 220
.LCPI0_17:
	.quad	6                               # 0x6
.LCPI0_18:
	.quad	0x3ff3333333333333              # double 1.2
.LCPI0_19:
	.quad	0x3ff8000000000000              # double 1.5
	.text
	.globl	main
	.p2align	4, 0x90
	.type	main,@function
main:                                   # @main
	.cfi_startproc
# %bb.0:
	pushq	%rbp
	.cfi_def_cfa_offset 16
	pushq	%r15
	.cfi_def_cfa_offset 24
	pushq	%r14
	.cfi_def_cfa_offset 32
	pushq	%r13
	.cfi_def_cfa_offset 40
	pushq	%r12
	.cfi_def_cfa_offset 48
	pushq	%rbx
	.cfi_def_cfa_offset 56
	subq	$56, %rsp
	.cfi_def_cfa_offset 112
	.cfi_offset %rbx, -56
	.cfi_offset %r12, -48
	.cfi_offset %r13, -40
	.cfi_offset %r14, -32
	.cfi_offset %r15, -24
	.cfi_offset %rbp, -16
	movq	%rsi, 32(%rsp)                  # 8-byte Spill
	movl	%edi, 28(%rsp)                  # 4-byte Spill
	movl	$44000, %edi                    # imm = 0xABE0
	movl	$8, %esi
	callq	polybench_alloc_data@PLT
	movq	%rax, %rbx
	movl	$48000, %edi                    # imm = 0xBB80
	movl	$8, %esi
	callq	polybench_alloc_data@PLT
	movq	%rax, 8(%rsp)                   # 8-byte Spill
	movl	$52800, %edi                    # imm = 0xCE40
	movl	$8, %esi
	callq	polybench_alloc_data@PLT
	movq	%rax, %r15
	xorl	%eax, %eax
	vmovdqa	.LCPI0_0(%rip), %ymm11          # ymm11 = [0,1,2,3]
	vpcmpeqd	%xmm13, %xmm13, %xmm13
	vpbroadcastd	.LCPI0_1(%rip), %xmm4   # xmm4 = [1374389535,1374389535,1374389535,1374389535]
	vmovdqa64	.LCPI0_2(%rip), %xmm16  # xmm16 = [1,5,3,7]
	vpbroadcastd	.LCPI0_3(%rip), %xmm5   # xmm5 = [200,200,200,200]
	vbroadcastsd	.LCPI0_4(%rip), %ymm6   # ymm6 = [2.0E+2,2.0E+2,2.0E+2,2.0E+2]
	vpbroadcastq	.LCPI0_5(%rip), %ymm7   # ymm7 = [4,4,4,4]
	vpbroadcastq	.LCPI0_6(%rip), %ymm12  # ymm12 = [8,8,8,8]
	movq	%rbx, %rcx
	jmp	.LBB0_1
	.p2align	4, 0x90
.LBB0_4:                                #   in Loop: Header=BB0_1 Depth=1
	incq	%rax
	addq	$1760, %rcx                     # imm = 0x6E0
	cmpq	$200, %rax
	je	.LBB0_5
.LBB0_1:                                # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_2 Depth 2
	vpbroadcastq	%rax, %ymm8
	movl	$4, %edx
	vmovdqa	%ymm11, %ymm9
	.p2align	4, 0x90
.LBB0_2:                                #   Parent Loop BB0_1 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	vpmullq	%ymm8, %ymm9, %ymm10
	vpmovqd	%ymm10, %xmm2
	vpsubd	%xmm13, %xmm2, %xmm2
	vpmuludq	%xmm4, %xmm2, %xmm1
	vpshufd	$245, %xmm2, %xmm3              # xmm3 = xmm2[1,1,3,3]
	vpmuludq	%xmm4, %xmm3, %xmm3
	vpermt2d	%xmm3, %xmm16, %xmm1
	vpsrld	$6, %xmm1, %xmm1
	vpmulld	%xmm5, %xmm1, %xmm1
	vpsubd	%xmm1, %xmm2, %xmm1
	vcvtdq2pd	%xmm1, %ymm1
	vdivpd	%ymm6, %ymm1, %ymm1
	vmovupd	%ymm1, -32(%rcx,%rdx,8)
	cmpq	$220, %rdx
	je	.LBB0_4
# %bb.3:                                #   in Loop: Header=BB0_2 Depth=2
	vpaddq	%ymm7, %ymm9, %ymm1
	vpmullq	%ymm8, %ymm1, %ymm1
	vpmovqd	%ymm1, %xmm1
	vpsubd	%xmm13, %xmm1, %xmm1
	vpmuludq	%xmm4, %xmm1, %xmm2
	vpshufd	$245, %xmm1, %xmm3              # xmm3 = xmm1[1,1,3,3]
	vpmuludq	%xmm4, %xmm3, %xmm3
	vpermt2d	%xmm3, %xmm16, %xmm2
	vpsrld	$6, %xmm2, %xmm2
	vpmulld	%xmm5, %xmm2, %xmm2
	vpsubd	%xmm2, %xmm1, %xmm1
	vcvtdq2pd	%xmm1, %ymm1
	vdivpd	%ymm6, %ymm1, %ymm1
	vmovupd	%ymm1, (%rcx,%rdx,8)
	vpaddq	%ymm12, %ymm9, %ymm9
	addq	$8, %rdx
	jmp	.LBB0_2
.LBB0_5:
	xorl	%eax, %eax
	vmovdqa	.LCPI0_0(%rip), %ymm13          # ymm13 = [0,1,2,3]
	vpcmpeqd	%ymm14, %ymm14, %ymm14
	vpbroadcastd	.LCPI0_7(%rip), %xmm4   # xmm4 = [2290649225,2290649225,2290649225,2290649225]
	vpbroadcastd	.LCPI0_8(%rip), %xmm17  # xmm17 = [240,240,240,240]
	vbroadcastsd	.LCPI0_9(%rip), %ymm6   # ymm6 = [2.4E+2,2.4E+2,2.4E+2,2.4E+2]
	vpbroadcastq	.LCPI0_10(%rip), %ymm15 # ymm15 = [5,5,5,5]
	vpbroadcastq	.LCPI0_11(%rip), %ymm8  # ymm8 = [9,9,9,9]
	vpbroadcastq	.LCPI0_12(%rip), %ymm9  # ymm9 = [12,12,12,12]
	movq	8(%rsp), %rcx                   # 8-byte Reload
	.p2align	4, 0x90
.LBB0_6:                                # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_7 Depth 2
	vpbroadcastq	%rax, %ymm10
	movl	$8, %edx
	vmovdqa	%ymm13, %ymm11
	.p2align	4, 0x90
.LBB0_7:                                #   Parent Loop BB0_6 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	vpsubq	%ymm14, %ymm11, %ymm1
	vpmullq	%ymm10, %ymm1, %ymm1
	vpmovqd	%ymm1, %xmm1
	vpmuludq	%xmm4, %xmm1, %xmm2
	vpshufd	$245, %xmm1, %xmm3              # xmm3 = xmm1[1,1,3,3]
	vpmuludq	%xmm4, %xmm3, %xmm3
	vpermt2d	%xmm3, %xmm16, %xmm2
	vpaddq	%ymm15, %ymm11, %ymm3
	vpmullq	%ymm10, %ymm3, %ymm3
	vpmovqd	%ymm3, %xmm3
	vpsrld	$7, %xmm2, %xmm2
	vpmuludq	%xmm4, %xmm3, %xmm7
	vpshufd	$245, %xmm3, %xmm0              # xmm0 = xmm3[1,1,3,3]
	vpmuludq	%xmm4, %xmm0, %xmm0
	vpermt2d	%xmm0, %xmm16, %xmm7
	vpmulld	%xmm17, %xmm2, %xmm0
	vpsrld	$7, %xmm7, %xmm2
	vpaddq	%ymm8, %ymm11, %ymm7
	vpmullq	%ymm10, %ymm7, %ymm7
	vpsubd	%xmm0, %xmm1, %xmm0
	vpmulld	%xmm17, %xmm2, %xmm1
	vpmovqd	%ymm7, %xmm2
	vpmuludq	%xmm4, %xmm2, %xmm7
	vpshufd	$245, %xmm2, %xmm5              # xmm5 = xmm2[1,1,3,3]
	vpsubd	%xmm1, %xmm3, %xmm1
	vpmuludq	%xmm4, %xmm5, %xmm3
	vpermt2d	%xmm3, %xmm16, %xmm7
	vcvtdq2pd	%xmm0, %ymm0
	vcvtdq2pd	%xmm1, %ymm1
	vdivpd	%ymm6, %ymm0, %ymm0
	vpsrld	$7, %xmm7, %xmm3
	vpmulld	%xmm17, %xmm3, %xmm3
	vmovupd	%ymm0, -64(%rcx,%rdx,8)
	vdivpd	%ymm6, %ymm1, %ymm0
	vpsubd	%xmm3, %xmm2, %xmm1
	vcvtdq2pd	%xmm1, %ymm1
	vmovupd	%ymm0, -32(%rcx,%rdx,8)
	vdivpd	%ymm6, %ymm1, %ymm0
	vmovupd	%ymm0, (%rcx,%rdx,8)
	vpaddq	%ymm9, %ymm11, %ymm11
	addq	$12, %rdx
	cmpq	$248, %rdx
	jne	.LBB0_7
# %bb.8:                                #   in Loop: Header=BB0_6 Depth=1
	incq	%rax
	addq	$1920, %rcx                     # imm = 0x780
	cmpq	$200, %rax
	jne	.LBB0_6
# %bb.9:
	xorl	%eax, %eax
	vmovdqa	.LCPI0_0(%rip), %ymm10          # ymm10 = [0,1,2,3]
	vpbroadcastq	.LCPI0_13(%rip), %ymm3  # ymm3 = [2,2,2,2]
	vpbroadcastd	.LCPI0_14(%rip), %xmm4  # xmm4 = [156180629,156180629,156180629,156180629]
	vpbroadcastd	.LCPI0_15(%rip), %xmm5  # xmm5 = [220,220,220,220]
	vbroadcastsd	.LCPI0_16(%rip), %ymm6  # ymm6 = [2.2E+2,2.2E+2,2.2E+2,2.2E+2]
	vpbroadcastq	.LCPI0_17(%rip), %ymm7  # ymm7 = [6,6,6,6]
	movq	%r15, %rcx
	jmp	.LBB0_10
	.p2align	4, 0x90
.LBB0_13:                               #   in Loop: Header=BB0_10 Depth=1
	incq	%rax
	addq	$1760, %rcx                     # imm = 0x6E0
	cmpq	$240, %rax
	je	.LBB0_14
.LBB0_10:                               # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_11 Depth 2
	vpbroadcastq	%rax, %ymm8
	movl	$4, %edx
	vmovdqa	%ymm10, %ymm9
	.p2align	4, 0x90
.LBB0_11:                               #   Parent Loop BB0_10 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	vpaddq	%ymm3, %ymm9, %ymm0
	vpmullq	%ymm8, %ymm0, %ymm0
	vpmovqd	%ymm0, %xmm0
	vpsrld	$2, %xmm0, %xmm1
	vpmuludq	%xmm4, %xmm1, %xmm2
	vpshufd	$245, %xmm1, %xmm1              # xmm1 = xmm1[1,1,3,3]
	vpmuludq	%xmm4, %xmm1, %xmm1
	vpermt2d	%xmm1, %xmm16, %xmm2
	vpsrld	$1, %xmm2, %xmm1
	vpmulld	%xmm5, %xmm1, %xmm1
	vpsubd	%xmm1, %xmm0, %xmm0
	vcvtdq2pd	%xmm0, %ymm0
	vdivpd	%ymm6, %ymm0, %ymm0
	vmovupd	%ymm0, -32(%rcx,%rdx,8)
	cmpq	$220, %rdx
	je	.LBB0_13
# %bb.12:                               #   in Loop: Header=BB0_11 Depth=2
	vpaddq	%ymm7, %ymm9, %ymm0
	vpmullq	%ymm8, %ymm0, %ymm0
	vpmovqd	%ymm0, %xmm0
	vpsrld	$2, %xmm0, %xmm1
	vpmuludq	%xmm4, %xmm1, %xmm2
	vpshufd	$245, %xmm1, %xmm1              # xmm1 = xmm1[1,1,3,3]
	vpmuludq	%xmm4, %xmm1, %xmm1
	vpermt2d	%xmm1, %xmm16, %xmm2
	vpsrld	$1, %xmm2, %xmm1
	vpmulld	%xmm5, %xmm1, %xmm1
	vpsubd	%xmm1, %xmm0, %xmm0
	vcvtdq2pd	%xmm0, %ymm0
	vdivpd	%ymm6, %ymm0, %ymm0
	vmovupd	%ymm0, (%rcx,%rdx,8)
	vpaddq	%ymm12, %ymm9, %ymm9
	addq	$8, %rdx
	jmp	.LBB0_11
.LBB0_14:
	xorl	%eax, %eax
	movq	%rax, (%rsp)                    # 8-byte Spill
	xorl	%eax, %eax
	vzeroupper
	callq	polybench_timer_start@PLT
	vbroadcastsd	.LCPI0_18(%rip), %ymm0  # ymm0 = [1.2E+0,1.2E+0,1.2E+0,1.2E+0]
	vmovsd	.LCPI0_18(%rip), %xmm1          # xmm1 = mem[0],zero
	vmovsd	.LCPI0_19(%rip), %xmm2          # xmm2 = mem[0],zero
	movq	%rbx, %rax
	xorl	%edx, %edx
	.p2align	4, 0x90
.LBB0_15:                               # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_16 Depth 2
                                        #       Child Loop BB0_20 Depth 3
                                        #       Child Loop BB0_23 Depth 3
	imulq	$1760, %rdx, %rcx               # imm = 0x6E0
	leaq	(%rbx,%rcx), %rsi
	movq	%rsi, 16(%rsp)                  # 8-byte Spill
	leaq	(%rbx,%rcx), %r11
	addq	$1760, %r11                     # imm = 0x6E0
	movq	%rdx, 40(%rsp)                  # 8-byte Spill
	imulq	$1920, %rdx, %r12               # imm = 0x780
	leaq	8(%r12), %rdx
	movq	%rdx, 48(%rsp)                  # 8-byte Spill
	vmulpd	(%rbx,%rcx), %ymm0, %ymm3
	vmulpd	32(%rbx,%rcx), %ymm0, %ymm4
	vmulpd	64(%rbx,%rcx), %ymm0, %ymm5
	vmulpd	96(%rbx,%rcx), %ymm0, %ymm6
	vmovupd	%ymm3, (%rbx,%rcx)
	vmovupd	%ymm4, 32(%rbx,%rcx)
	vmovupd	%ymm5, 64(%rbx,%rcx)
	vmovupd	%ymm6, 96(%rbx,%rcx)
	vmulpd	128(%rbx,%rcx), %ymm0, %ymm3
	vmulpd	160(%rbx,%rcx), %ymm0, %ymm4
	vmulpd	192(%rbx,%rcx), %ymm0, %ymm5
	vmulpd	224(%rbx,%rcx), %ymm0, %ymm6
	vmovupd	%ymm3, 128(%rbx,%rcx)
	vmovupd	%ymm4, 160(%rbx,%rcx)
	vmovupd	%ymm5, 192(%rbx,%rcx)
	vmovupd	%ymm6, 224(%rbx,%rcx)
	vmulpd	256(%rbx,%rcx), %ymm0, %ymm3
	vmulpd	288(%rbx,%rcx), %ymm0, %ymm4
	vmulpd	320(%rbx,%rcx), %ymm0, %ymm5
	vmulpd	352(%rbx,%rcx), %ymm0, %ymm6
	vmovupd	%ymm3, 256(%rbx,%rcx)
	vmovupd	%ymm4, 288(%rbx,%rcx)
	vmovupd	%ymm5, 320(%rbx,%rcx)
	vmovupd	%ymm6, 352(%rbx,%rcx)
	vmulpd	384(%rbx,%rcx), %ymm0, %ymm3
	vmulpd	416(%rbx,%rcx), %ymm0, %ymm4
	vmulpd	448(%rbx,%rcx), %ymm0, %ymm5
	vmulpd	480(%rbx,%rcx), %ymm0, %ymm6
	vmovupd	%ymm3, 384(%rbx,%rcx)
	vmovupd	%ymm4, 416(%rbx,%rcx)
	vmovupd	%ymm5, 448(%rbx,%rcx)
	vmovupd	%ymm6, 480(%rbx,%rcx)
	vmulpd	512(%rbx,%rcx), %ymm0, %ymm3
	vmulpd	544(%rbx,%rcx), %ymm0, %ymm4
	vmulpd	576(%rbx,%rcx), %ymm0, %ymm5
	vmulpd	608(%rbx,%rcx), %ymm0, %ymm6
	vmovupd	%ymm3, 512(%rbx,%rcx)
	vmovupd	%ymm4, 544(%rbx,%rcx)
	vmovupd	%ymm5, 576(%rbx,%rcx)
	vmovupd	%ymm6, 608(%rbx,%rcx)
	vmulpd	640(%rbx,%rcx), %ymm0, %ymm3
	vmulpd	672(%rbx,%rcx), %ymm0, %ymm4
	vmulpd	704(%rbx,%rcx), %ymm0, %ymm5
	vmulpd	736(%rbx,%rcx), %ymm0, %ymm6
	vmovupd	%ymm3, 640(%rbx,%rcx)
	vmovupd	%ymm4, 672(%rbx,%rcx)
	vmovupd	%ymm5, 704(%rbx,%rcx)
	vmovupd	%ymm6, 736(%rbx,%rcx)
	vmulpd	768(%rbx,%rcx), %ymm0, %ymm3
	vmulpd	800(%rbx,%rcx), %ymm0, %ymm4
	vmulpd	832(%rbx,%rcx), %ymm0, %ymm5
	vmulpd	864(%rbx,%rcx), %ymm0, %ymm6
	vmovupd	%ymm3, 768(%rbx,%rcx)
	vmovupd	%ymm4, 800(%rbx,%rcx)
	vmovupd	%ymm5, 832(%rbx,%rcx)
	vmovupd	%ymm6, 864(%rbx,%rcx)
	vmulpd	896(%rbx,%rcx), %ymm0, %ymm3
	vmulpd	928(%rbx,%rcx), %ymm0, %ymm4
	vmulpd	960(%rbx,%rcx), %ymm0, %ymm5
	vmulpd	992(%rbx,%rcx), %ymm0, %ymm6
	vmovupd	%ymm3, 896(%rbx,%rcx)
	vmovupd	%ymm4, 928(%rbx,%rcx)
	vmovupd	%ymm5, 960(%rbx,%rcx)
	vmovupd	%ymm6, 992(%rbx,%rcx)
	vmulpd	1024(%rbx,%rcx), %ymm0, %ymm3
	vmulpd	1056(%rbx,%rcx), %ymm0, %ymm4
	vmulpd	1088(%rbx,%rcx), %ymm0, %ymm5
	vmulpd	1120(%rbx,%rcx), %ymm0, %ymm6
	vmovupd	%ymm3, 1024(%rbx,%rcx)
	vmovupd	%ymm4, 1056(%rbx,%rcx)
	vmovupd	%ymm5, 1088(%rbx,%rcx)
	vmovupd	%ymm6, 1120(%rbx,%rcx)
	vmulpd	1152(%rbx,%rcx), %ymm0, %ymm3
	vmulpd	1184(%rbx,%rcx), %ymm0, %ymm4
	vmulpd	1216(%rbx,%rcx), %ymm0, %ymm5
	vmulpd	1248(%rbx,%rcx), %ymm0, %ymm6
	vmovupd	%ymm3, 1152(%rbx,%rcx)
	vmovupd	%ymm4, 1184(%rbx,%rcx)
	vmovupd	%ymm5, 1216(%rbx,%rcx)
	vmovupd	%ymm6, 1248(%rbx,%rcx)
	vmulpd	1280(%rbx,%rcx), %ymm0, %ymm3
	vmulpd	1312(%rbx,%rcx), %ymm0, %ymm4
	vmulpd	1344(%rbx,%rcx), %ymm0, %ymm5
	vmulpd	1376(%rbx,%rcx), %ymm0, %ymm6
	vmovupd	%ymm3, 1280(%rbx,%rcx)
	vmovupd	%ymm4, 1312(%rbx,%rcx)
	vmovupd	%ymm5, 1344(%rbx,%rcx)
	vmovupd	%ymm6, 1376(%rbx,%rcx)
	vmulpd	1408(%rbx,%rcx), %ymm0, %ymm3
	vmulpd	1440(%rbx,%rcx), %ymm0, %ymm4
	vmulpd	1472(%rbx,%rcx), %ymm0, %ymm5
	vmulpd	1504(%rbx,%rcx), %ymm0, %ymm6
	vmovupd	%ymm3, 1408(%rbx,%rcx)
	vmovupd	%ymm4, 1440(%rbx,%rcx)
	vmovupd	%ymm5, 1472(%rbx,%rcx)
	vmovupd	%ymm6, 1504(%rbx,%rcx)
	vmulpd	1536(%rbx,%rcx), %ymm0, %ymm3
	vmulpd	1568(%rbx,%rcx), %ymm0, %ymm4
	vmulpd	1600(%rbx,%rcx), %ymm0, %ymm5
	vmulpd	1632(%rbx,%rcx), %ymm0, %ymm6
	vmovupd	%ymm3, 1536(%rbx,%rcx)
	vmovupd	%ymm4, 1568(%rbx,%rcx)
	vmovupd	%ymm5, 1600(%rbx,%rcx)
	vmovupd	%ymm6, 1632(%rbx,%rcx)
	vmulsd	1664(%rbx,%rcx), %xmm1, %xmm3
	vmovsd	%xmm3, 1664(%rbx,%rcx)
	vmulsd	1672(%rbx,%rcx), %xmm1, %xmm3
	vmovsd	%xmm3, 1672(%rbx,%rcx)
	vmulsd	1680(%rbx,%rcx), %xmm1, %xmm3
	vmovsd	%xmm3, 1680(%rbx,%rcx)
	vmulsd	1688(%rbx,%rcx), %xmm1, %xmm3
	vmovsd	%xmm3, 1688(%rbx,%rcx)
	vmulsd	1696(%rbx,%rcx), %xmm1, %xmm3
	vmovsd	%xmm3, 1696(%rbx,%rcx)
	vmulsd	1704(%rbx,%rcx), %xmm1, %xmm3
	vmovsd	%xmm3, 1704(%rbx,%rcx)
	vmulsd	1712(%rbx,%rcx), %xmm1, %xmm3
	vmovsd	%xmm3, 1712(%rbx,%rcx)
	vmulsd	1720(%rbx,%rcx), %xmm1, %xmm3
	vmovsd	%xmm3, 1720(%rbx,%rcx)
	vmulsd	1728(%rbx,%rcx), %xmm1, %xmm3
	vmovsd	%xmm3, 1728(%rbx,%rcx)
	vmulsd	1736(%rbx,%rcx), %xmm1, %xmm3
	vmovsd	%xmm3, 1736(%rbx,%rcx)
	vmulsd	1744(%rbx,%rcx), %xmm1, %xmm3
	vmovsd	%xmm3, 1744(%rbx,%rcx)
	vmulsd	1752(%rbx,%rcx), %xmm1, %xmm3
	vmovsd	%xmm3, 1752(%rbx,%rcx)
	xorl	%r14d, %r14d
	movq	%r15, %rbp
	xorl	%r10d, %r10d
	.p2align	4, 0x90
.LBB0_16:                               #   Parent Loop BB0_15 Depth=1
                                        # =>  This Loop Header: Depth=2
                                        #       Child Loop BB0_20 Depth 3
                                        #       Child Loop BB0_23 Depth 3
	imulq	$1760, %r10, %rdi               # imm = 0x6E0
	movq	8(%rsp), %r9                    # 8-byte Reload
	leaq	(%r9,%r12), %rcx
	leaq	(%rcx,%r10,8), %rsi
	leaq	(%r15,%rdi), %r8
	addq	$1760, %r8                      # imm = 0x6E0
	addq	%r15, %rdi
	movq	48(%rsp), %rcx                  # 8-byte Reload
	leaq	(%rcx,%r10,8), %rcx
	addq	%r9, %rcx
	leaq	(%r12,%r10,8), %rdx
	addq	%r9, %rdx
	movq	16(%rsp), %r13                  # 8-byte Reload
	cmpq	%rcx, %r13
	setb	%r9b
	cmpq	%r11, %rdx
	setb	%dl
	cmpq	%r8, %r13
	setb	%cl
	cmpq	%r11, %rdi
	setb	%dil
	testb	%dl, %r9b
	jne	.LBB0_17
# %bb.18:                               #   in Loop: Header=BB0_16 Depth=2
	movl	$0, %r13d
	andb	%dil, %cl
	jne	.LBB0_22
# %bb.19:                               #   in Loop: Header=BB0_16 Depth=2
	vmulsd	(%rsi), %xmm2, %xmm3
	vbroadcastsd	%xmm3, %ymm3
	movl	$12, %edi
	.p2align	4, 0x90
.LBB0_20:                               #   Parent Loop BB0_15 Depth=1
                                        #     Parent Loop BB0_16 Depth=2
                                        # =>    This Inner Loop Header: Depth=3
	vmovupd	-96(%rbp,%rdi,8), %ymm4
	vmovupd	-64(%rbp,%rdi,8), %ymm5
	vmovupd	-32(%rbp,%rdi,8), %ymm6
	vmovupd	(%rbp,%rdi,8), %ymm7
	vfmadd213pd	-96(%rax,%rdi,8), %ymm3, %ymm4 # ymm4 = (ymm3 * ymm4) + mem
	vfmadd213pd	-64(%rax,%rdi,8), %ymm3, %ymm5 # ymm5 = (ymm3 * ymm5) + mem
	vfmadd213pd	-32(%rax,%rdi,8), %ymm3, %ymm6 # ymm6 = (ymm3 * ymm6) + mem
	vfmadd213pd	(%rax,%rdi,8), %ymm3, %ymm7 # ymm7 = (ymm3 * ymm7) + mem
	vmovupd	%ymm4, -96(%rax,%rdi,8)
	vmovupd	%ymm5, -64(%rax,%rdi,8)
	vmovupd	%ymm6, -32(%rax,%rdi,8)
	vmovupd	%ymm7, (%rax,%rdi,8)
	addq	$16, %rdi
	cmpq	$220, %rdi
	jne	.LBB0_20
# %bb.21:                               #   in Loop: Header=BB0_16 Depth=2
	movl	$208, %r13d
	jmp	.LBB0_22
	.p2align	4, 0x90
.LBB0_17:                               #   in Loop: Header=BB0_16 Depth=2
	xorl	%r13d, %r13d
.LBB0_22:                               #   in Loop: Header=BB0_16 Depth=2
	leaq	-220(%r13), %r8
	movq	(%rsp), %rcx                    # 8-byte Reload
	leaq	(%rcx,%r13), %r9
	addq	%r14, %r13
	.p2align	4, 0x90
.LBB0_23:                               #   Parent Loop BB0_15 Depth=1
                                        #     Parent Loop BB0_16 Depth=2
                                        # =>    This Inner Loop Header: Depth=3
	vmulsd	(%rsi), %xmm2, %xmm3
	vmovsd	(%r15,%r13,8), %xmm4            # xmm4 = mem[0],zero
	vfmadd213sd	(%rbx,%r9,8), %xmm3, %xmm4 # xmm4 = (xmm3 * xmm4) + mem
	vmovsd	%xmm4, (%rbx,%r9,8)
	vmulsd	(%rsi), %xmm2, %xmm3
	vmovsd	8(%r15,%r13,8), %xmm4           # xmm4 = mem[0],zero
	vfmadd213sd	8(%rbx,%r9,8), %xmm3, %xmm4 # xmm4 = (xmm3 * xmm4) + mem
	vmovsd	%xmm4, 8(%rbx,%r9,8)
	vmulsd	(%rsi), %xmm2, %xmm3
	vmovsd	16(%r15,%r13,8), %xmm4          # xmm4 = mem[0],zero
	vfmadd213sd	16(%rbx,%r9,8), %xmm3, %xmm4 # xmm4 = (xmm3 * xmm4) + mem
	vmovsd	%xmm4, 16(%rbx,%r9,8)
	vmulsd	(%rsi), %xmm2, %xmm3
	vmovsd	24(%r15,%r13,8), %xmm4          # xmm4 = mem[0],zero
	vfmadd213sd	24(%rbx,%r9,8), %xmm3, %xmm4 # xmm4 = (xmm3 * xmm4) + mem
	vmovsd	%xmm4, 24(%rbx,%r9,8)
	addq	$4, %r9
	addq	$4, %r13
	addq	$4, %r8
	jne	.LBB0_23
# %bb.24:                               #   in Loop: Header=BB0_16 Depth=2
	incq	%r10
	addq	$1760, %rbp                     # imm = 0x6E0
	addq	$220, %r14
	cmpq	$240, %r10
	jne	.LBB0_16
# %bb.25:                               #   in Loop: Header=BB0_15 Depth=1
	movq	40(%rsp), %rdx                  # 8-byte Reload
	incq	%rdx
	addq	$1760, %rax                     # imm = 0x6E0
	addq	$220, (%rsp)                    # 8-byte Folded Spill
	cmpq	$200, %rdx
	jne	.LBB0_15
# %bb.26:
	xorl	%eax, %eax
	vzeroupper
	callq	polybench_timer_stop@PLT
	xorl	%eax, %eax
	callq	polybench_timer_print@PLT
	cmpl	$43, 28(%rsp)                   # 4-byte Folded Reload
	jl	.LBB0_35
# %bb.27:
	movq	32(%rsp), %rax                  # 8-byte Reload
	movq	(%rax), %rax
	cmpb	$0, (%rax)
	je	.LBB0_28
.LBB0_35:
	movq	%rbx, %rdi
	callq	free@PLT
	movq	8(%rsp), %rdi                   # 8-byte Reload
	callq	free@PLT
	movq	%r15, %rdi
	callq	free@PLT
	xorl	%eax, %eax
	addq	$56, %rsp
	.cfi_def_cfa_offset 56
	popq	%rbx
	.cfi_def_cfa_offset 48
	popq	%r12
	.cfi_def_cfa_offset 40
	popq	%r13
	.cfi_def_cfa_offset 32
	popq	%r14
	.cfi_def_cfa_offset 24
	popq	%r15
	.cfi_def_cfa_offset 16
	popq	%rbp
	.cfi_def_cfa_offset 8
	retq
.LBB0_28:
	.cfi_def_cfa_offset 112
	movq	stderr@GOTPCREL(%rip), %rbp
	movq	(%rbp), %rcx
	leaq	.L.str.1(%rip), %rdi
	movl	$22, %esi
	movl	$1, %edx
	callq	fwrite@PLT
	movq	(%rbp), %rdi
	leaq	.L.str.2(%rip), %rsi
	leaq	.L.str.3(%rip), %rdx
	xorl	%ebp, %ebp
	xorl	%eax, %eax
	callq	fprintf@PLT
	xorl	%eax, %eax
	movq	%rax, (%rsp)                    # 8-byte Spill
	movq	%rbx, %r13
	xorl	%r14d, %r14d
	.p2align	4, 0x90
.LBB0_29:                               # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_30 Depth 2
	movq	%rbp, 16(%rsp)                  # 8-byte Spill
                                        # kill: def $ebp killed $ebp killed $rbp
	xorl	%r12d, %r12d
.LBB0_30:                               #   Parent Loop BB0_29 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	movl	%ebp, %eax
	movl	$3435973837, %ecx               # imm = 0xCCCCCCCD
	imulq	%rcx, %rax
	shrq	$36, %rax
	leal	(%rax,%rax,4), %eax
	movq	(%rsp), %rcx                    # 8-byte Reload
	leal	(%rcx,%rax,4), %eax
	cmpl	%r12d, %eax
	jne	.LBB0_32
# %bb.31:                               #   in Loop: Header=BB0_30 Depth=2
	movq	stderr@GOTPCREL(%rip), %rax
	movq	(%rax), %rsi
	movl	$10, %edi
	callq	fputc@PLT
.LBB0_32:                               #   in Loop: Header=BB0_30 Depth=2
	movq	stderr@GOTPCREL(%rip), %rax
	movq	(%rax), %rdi
	vmovsd	(%r13,%r12,8), %xmm0            # xmm0 = mem[0],zero
	leaq	.L.str.5(%rip), %rsi
	movb	$1, %al
	callq	fprintf@PLT
	incq	%r12
	incl	%ebp
	cmpq	$220, %r12
	jne	.LBB0_30
# %bb.33:                               #   in Loop: Header=BB0_29 Depth=1
	incq	%r14
	addq	$1760, %r13                     # imm = 0x6E0
	movq	(%rsp), %rax                    # 8-byte Reload
	addl	$-200, %eax
	movq	%rax, (%rsp)                    # 8-byte Spill
	movq	16(%rsp), %rbp                  # 8-byte Reload
	addl	$200, %ebp
	cmpq	$200, %r14
	jne	.LBB0_29
# %bb.34:
	movq	stderr@GOTPCREL(%rip), %rbp
	movq	(%rbp), %rdi
	leaq	.L.str.6(%rip), %rsi
	leaq	.L.str.3(%rip), %rdx
	xorl	%eax, %eax
	callq	fprintf@PLT
	movq	(%rbp), %rcx
	leaq	.L.str.7(%rip), %rdi
	movl	$22, %esi
	movl	$1, %edx
	callq	fwrite@PLT
	jmp	.LBB0_35
.Lfunc_end0:
	.size	main, .Lfunc_end0-main
	.cfi_endproc
                                        # -- End function
	.type	.L.str.1,@object                # @.str.1
	.section	.rodata.str1.1,"aMS",@progbits,1
.L.str.1:
	.asciz	"==BEGIN DUMP_ARRAYS==\n"
	.size	.L.str.1, 23

	.type	.L.str.2,@object                # @.str.2
.L.str.2:
	.asciz	"begin dump: %s"
	.size	.L.str.2, 15

	.type	.L.str.3,@object                # @.str.3
.L.str.3:
	.asciz	"C"
	.size	.L.str.3, 2

	.type	.L.str.5,@object                # @.str.5
.L.str.5:
	.asciz	"%0.2lf "
	.size	.L.str.5, 8

	.type	.L.str.6,@object                # @.str.6
.L.str.6:
	.asciz	"\nend   dump: %s\n"
	.size	.L.str.6, 17

	.type	.L.str.7,@object                # @.str.7
.L.str.7:
	.asciz	"==END   DUMP_ARRAYS==\n"
	.size	.L.str.7, 23

	.ident	"Ubuntu clang version 14.0.0-1ubuntu1.1"
	.section	".note.GNU-stack","",@progbits
	.addrsig
