	.text
	.file	"2mm.c"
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
	.long	381774871                       # 0x16c16c17
.LCPI0_3:
	.long	180                             # 0xb4
.LCPI0_7:
	.long	2893451653                      # 0xac769185
.LCPI0_8:
	.long	190                             # 0xbe
.LCPI0_12:
	.long	156180629                       # 0x94f2095
.LCPI0_13:
	.long	220                             # 0xdc
.LCPI0_17:
	.long	2617884829                      # 0x9c09c09d
.LCPI0_18:
	.long	210                             # 0xd2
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
	.quad	0x4066800000000000              # double 180
.LCPI0_5:
	.quad	4                               # 0x4
.LCPI0_6:
	.quad	8                               # 0x8
.LCPI0_9:
	.quad	0x4067c00000000000              # double 190
.LCPI0_10:
	.quad	5                               # 0x5
.LCPI0_11:
	.quad	3                               # 0x3
.LCPI0_14:
	.quad	0x406b800000000000              # double 220
.LCPI0_15:
	.quad	7                               # 0x7
.LCPI0_16:
	.quad	2                               # 0x2
.LCPI0_19:
	.quad	0x406a400000000000              # double 210
.LCPI0_20:
	.quad	6                               # 0x6
.LCPI0_21:
	.quad	0x3ff8000000000000              # double 1.5
.LCPI0_22:
	.quad	0x3ff3333333333333              # double 1.2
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
	movq	%rsi, 8(%rsp)                   # 8-byte Spill
	movl	%edi, %r14d
	movl	$34200, %edi                    # imm = 0x8598
	movl	$8, %esi
	callq	polybench_alloc_data@PLT
	movq	%rax, %r13
	movl	$37800, %edi                    # imm = 0x93A8
	movl	$8, %esi
	callq	polybench_alloc_data@PLT
	movq	%rax, %r12
	movl	$39900, %edi                    # imm = 0x9BDC
	movl	$8, %esi
	callq	polybench_alloc_data@PLT
	movq	%rax, 24(%rsp)                  # 8-byte Spill
	movl	$41800, %edi                    # imm = 0xA348
	movl	$8, %esi
	callq	polybench_alloc_data@PLT
	movq	%rax, 16(%rsp)                  # 8-byte Spill
	movl	$39600, %edi                    # imm = 0x9AB0
	movl	$8, %esi
	callq	polybench_alloc_data@PLT
	movq	%rax, %r15
	xorl	%eax, %eax
	vmovdqa	.LCPI0_0(%rip), %ymm8           # ymm8 = [0,1,2,3]
	vpcmpeqd	%xmm13, %xmm13, %xmm13
	vpbroadcastd	.LCPI0_1(%rip), %xmm4   # xmm4 = [381774871,381774871,381774871,381774871]
	vmovdqa64	.LCPI0_2(%rip), %xmm16  # xmm16 = [1,5,3,7]
	vpbroadcastd	.LCPI0_3(%rip), %xmm5   # xmm5 = [180,180,180,180]
	vbroadcastsd	.LCPI0_4(%rip), %ymm6   # ymm6 = [1.8E+2,1.8E+2,1.8E+2,1.8E+2]
	vpbroadcastq	.LCPI0_5(%rip), %ymm14  # ymm14 = [4,4,4,4]
	vpbroadcastq	.LCPI0_6(%rip), %ymm15  # ymm15 = [8,8,8,8]
	vmovsd	.LCPI0_4(%rip), %xmm12          # xmm12 = mem[0],zero
	movq	%r12, %rcx
	.p2align	4, 0x90
.LBB0_1:                                # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_2 Depth 2
	vpbroadcastq	%rax, %ymm9
	movl	$4, %edx
	vmovdqa	%ymm8, %ymm10
	.p2align	4, 0x90
.LBB0_2:                                #   Parent Loop BB0_1 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	vpmullq	%ymm9, %ymm10, %ymm11
	vpmovqd	%ymm11, %xmm2
	vpsubd	%xmm13, %xmm2, %xmm2
	vpsrld	$2, %xmm2, %xmm3
	vpmuludq	%xmm4, %xmm3, %xmm7
	vpshufd	$245, %xmm3, %xmm3              # xmm3 = xmm3[1,1,3,3]
	vpmuludq	%xmm4, %xmm3, %xmm3
	vpermt2d	%xmm3, %xmm16, %xmm7
	vpaddq	%ymm14, %ymm10, %ymm3
	vpsrld	$2, %xmm7, %xmm7
	vpmullq	%ymm9, %ymm3, %ymm3
	vpmovqd	%ymm3, %xmm3
	vpmulld	%xmm5, %xmm7, %xmm7
	vpsubd	%xmm13, %xmm3, %xmm3
	vpsrld	$2, %xmm3, %xmm1
	vpmuludq	%xmm4, %xmm1, %xmm0
	vpshufd	$245, %xmm1, %xmm1              # xmm1 = xmm1[1,1,3,3]
	vpmuludq	%xmm4, %xmm1, %xmm1
	vpsubd	%xmm7, %xmm2, %xmm2
	vpermt2d	%xmm1, %xmm16, %xmm0
	vpsrld	$2, %xmm0, %xmm0
	vpmulld	%xmm5, %xmm0, %xmm0
	vcvtdq2pd	%xmm2, %ymm1
	vdivpd	%ymm6, %ymm1, %ymm1
	vpsubd	%xmm0, %xmm3, %xmm0
	vcvtdq2pd	%xmm0, %ymm0
	vmovupd	%ymm1, -32(%rcx,%rdx,8)
	vdivpd	%ymm6, %ymm0, %ymm0
	vmovupd	%ymm0, (%rcx,%rdx,8)
	vpaddq	%ymm15, %ymm10, %ymm10
	addq	$8, %rdx
	cmpq	$212, %rdx
	jne	.LBB0_2
# %bb.3:                                #   in Loop: Header=BB0_1 Depth=1
	imull	$208, %eax, %edx
	orl	$1, %edx
	movl	%edx, %esi
	shrl	$2, %esi
	imulq	$381774871, %rsi, %rsi          # imm = 0x16C16C17
	shrq	$34, %rsi
	imull	$180, %esi, %esi
	subl	%esi, %edx
	vcvtsi2sd	%edx, %xmm17, %xmm0
	vdivsd	%xmm12, %xmm0, %xmm0
	imulq	$1680, %rax, %rdx               # imm = 0x690
	vmovsd	%xmm0, 1664(%r12,%rdx)
	imull	$209, %eax, %esi
	incl	%esi
	movl	%esi, %edi
	shrl	$2, %edi
	imulq	$381774871, %rdi, %rdi          # imm = 0x16C16C17
	shrq	$34, %rdi
	imull	$180, %edi, %edi
	subl	%edi, %esi
	vcvtsi2sd	%esi, %xmm17, %xmm0
	vdivsd	%xmm12, %xmm0, %xmm0
	vmovsd	%xmm0, 1672(%r12,%rdx)
	incq	%rax
	addq	$1680, %rcx                     # imm = 0x690
	cmpq	$180, %rax
	jne	.LBB0_1
# %bb.4:
	xorl	%eax, %eax
	vmovdqa	.LCPI0_0(%rip), %ymm11          # ymm11 = [0,1,2,3]
	vpbroadcastd	.LCPI0_7(%rip), %xmm3   # xmm3 = [2893451653,2893451653,2893451653,2893451653]
	vpbroadcastd	.LCPI0_8(%rip), %xmm4   # xmm4 = [190,190,190,190]
	vbroadcastsd	.LCPI0_9(%rip), %ymm5   # ymm5 = [1.9E+2,1.9E+2,1.9E+2,1.9E+2]
	vpcmpeqd	%ymm6, %ymm6, %ymm6
	movl	$2893451653, %ecx               # imm = 0xAC769185
	vmovsd	.LCPI0_9(%rip), %xmm7           # xmm7 = mem[0],zero
	vpbroadcastq	.LCPI0_10(%rip), %ymm8  # ymm8 = [5,5,5,5]
	movq	24(%rsp), %rbx                  # 8-byte Reload
	movq	%rbx, %rdx
	movq	16(%rsp), %r8                   # 8-byte Reload
	jmp	.LBB0_5
	.p2align	4, 0x90
.LBB0_8:                                #   in Loop: Header=BB0_5 Depth=1
	imull	$189, %eax, %esi
	movl	%esi, %edi
	shrl	%edi
	imulq	%rcx, %rdi
	shrq	$38, %rdi
	imull	$190, %edi, %edi
	subl	%edi, %esi
	vcvtsi2sd	%esi, %xmm17, %xmm0
	vdivsd	%xmm7, %xmm0, %xmm0
	imulq	$1520, %rax, %rsi               # imm = 0x5F0
	vmovsd	%xmm0, 1504(%rbx,%rsi)
	imull	$190, %eax, %edi
	movl	%edi, %ebp
	shrl	%ebp
	imulq	%rcx, %rbp
	shrq	$38, %rbp
	imull	$190, %ebp, %ebp
	subl	%ebp, %edi
	vcvtsi2sd	%edi, %xmm17, %xmm0
	vdivsd	%xmm7, %xmm0, %xmm0
	vmovsd	%xmm0, 1512(%rbx,%rsi)
	incq	%rax
	addq	$1520, %rdx                     # imm = 0x5F0
	cmpq	$210, %rax
	je	.LBB0_9
.LBB0_5:                                # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_6 Depth 2
	vpbroadcastq	%rax, %ymm9
	movl	$4, %esi
	vmovdqa	%ymm11, %ymm10
	.p2align	4, 0x90
.LBB0_6:                                #   Parent Loop BB0_5 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	vpsubq	%ymm6, %ymm10, %ymm0
	vpmullq	%ymm9, %ymm0, %ymm0
	vpmovqd	%ymm0, %xmm0
	vpsrld	$1, %xmm0, %xmm1
	vpmuludq	%xmm3, %xmm1, %xmm2
	vpshufd	$245, %xmm1, %xmm1              # xmm1 = xmm1[1,1,3,3]
	vpmuludq	%xmm3, %xmm1, %xmm1
	vpermt2d	%xmm1, %xmm16, %xmm2
	vpsrld	$6, %xmm2, %xmm1
	vpmulld	%xmm4, %xmm1, %xmm1
	vpsubd	%xmm1, %xmm0, %xmm0
	vcvtdq2pd	%xmm0, %ymm0
	vdivpd	%ymm5, %ymm0, %ymm0
	vmovupd	%ymm0, -32(%rdx,%rsi,8)
	cmpq	$188, %rsi
	je	.LBB0_8
# %bb.7:                                #   in Loop: Header=BB0_6 Depth=2
	vpaddq	%ymm8, %ymm10, %ymm0
	vpmullq	%ymm9, %ymm0, %ymm0
	vpmovqd	%ymm0, %xmm0
	vpsrld	$1, %xmm0, %xmm1
	vpmuludq	%xmm3, %xmm1, %xmm2
	vpshufd	$245, %xmm1, %xmm1              # xmm1 = xmm1[1,1,3,3]
	vpmuludq	%xmm3, %xmm1, %xmm1
	vpermt2d	%xmm1, %xmm16, %xmm2
	vpsrld	$6, %xmm2, %xmm1
	vpmulld	%xmm4, %xmm1, %xmm1
	vpsubd	%xmm1, %xmm0, %xmm0
	vcvtdq2pd	%xmm0, %ymm0
	vdivpd	%ymm5, %ymm0, %ymm0
	vmovupd	%ymm0, (%rdx,%rsi,8)
	vpaddq	%ymm15, %ymm10, %ymm10
	addq	$8, %rsi
	jmp	.LBB0_6
.LBB0_9:
	vmovdqa	.LCPI0_0(%rip), %ymm11          # ymm11 = [0,1,2,3]
	xorl	%eax, %eax
	vpbroadcastq	.LCPI0_11(%rip), %ymm3  # ymm3 = [3,3,3,3]
	vpcmpeqd	%xmm4, %xmm4, %xmm4
	vpbroadcastd	.LCPI0_12(%rip), %xmm5  # xmm5 = [156180629,156180629,156180629,156180629]
	vpbroadcastd	.LCPI0_13(%rip), %xmm6  # xmm6 = [220,220,220,220]
	vbroadcastsd	.LCPI0_14(%rip), %ymm7  # ymm7 = [2.2E+2,2.2E+2,2.2E+2,2.2E+2]
	vpbroadcastq	.LCPI0_15(%rip), %ymm8  # ymm8 = [7,7,7,7]
	movq	%r8, %rcx
	jmp	.LBB0_10
	.p2align	4, 0x90
.LBB0_13:                               #   in Loop: Header=BB0_10 Depth=1
	incq	%rax
	addq	$1760, %rcx                     # imm = 0x6E0
	cmpq	$190, %rax
	je	.LBB0_14
.LBB0_10:                               # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_11 Depth 2
	vpbroadcastq	%rax, %ymm9
	movl	$4, %edx
	vmovdqa	%ymm11, %ymm10
	.p2align	4, 0x90
.LBB0_11:                               #   Parent Loop BB0_10 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	vpaddq	%ymm3, %ymm10, %ymm0
	vpmullq	%ymm9, %ymm0, %ymm0
	vpmovqd	%ymm0, %xmm0
	vpsubd	%xmm4, %xmm0, %xmm0
	vpsrld	$2, %xmm0, %xmm1
	vpmuludq	%xmm5, %xmm1, %xmm2
	vpshufd	$245, %xmm1, %xmm1              # xmm1 = xmm1[1,1,3,3]
	vpmuludq	%xmm5, %xmm1, %xmm1
	vpermt2d	%xmm1, %xmm16, %xmm2
	vpsrld	$1, %xmm2, %xmm1
	vpmulld	%xmm6, %xmm1, %xmm1
	vpsubd	%xmm1, %xmm0, %xmm0
	vcvtdq2pd	%xmm0, %ymm0
	vdivpd	%ymm7, %ymm0, %ymm0
	vmovupd	%ymm0, -32(%rcx,%rdx,8)
	cmpq	$220, %rdx
	je	.LBB0_13
# %bb.12:                               #   in Loop: Header=BB0_11 Depth=2
	vpaddq	%ymm8, %ymm10, %ymm0
	vpmullq	%ymm9, %ymm0, %ymm0
	vpmovqd	%ymm0, %xmm0
	vpsubd	%xmm4, %xmm0, %xmm0
	vpsrld	$2, %xmm0, %xmm1
	vpmuludq	%xmm5, %xmm1, %xmm2
	vpshufd	$245, %xmm1, %xmm1              # xmm1 = xmm1[1,1,3,3]
	vpmuludq	%xmm5, %xmm1, %xmm1
	vpermt2d	%xmm1, %xmm16, %xmm2
	vpsrld	$1, %xmm2, %xmm1
	vpmulld	%xmm6, %xmm1, %xmm1
	vpsubd	%xmm1, %xmm0, %xmm0
	vcvtdq2pd	%xmm0, %ymm0
	vdivpd	%ymm7, %ymm0, %ymm0
	vmovupd	%ymm0, (%rcx,%rdx,8)
	vpaddq	%ymm15, %ymm10, %ymm10
	addq	$8, %rdx
	jmp	.LBB0_11
.LBB0_14:
	xorl	%eax, %eax
	vmovdqa	.LCPI0_0(%rip), %ymm10          # ymm10 = [0,1,2,3]
	vpbroadcastq	.LCPI0_16(%rip), %ymm3  # ymm3 = [2,2,2,2]
	vpbroadcastd	.LCPI0_17(%rip), %xmm4  # xmm4 = [2617884829,2617884829,2617884829,2617884829]
	vpbroadcastd	.LCPI0_18(%rip), %xmm5  # xmm5 = [210,210,210,210]
	vbroadcastsd	.LCPI0_19(%rip), %ymm6  # ymm6 = [2.1E+2,2.1E+2,2.1E+2,2.1E+2]
	vpbroadcastq	.LCPI0_20(%rip), %ymm7  # ymm7 = [6,6,6,6]
	movq	%r15, %rcx
	jmp	.LBB0_15
	.p2align	4, 0x90
.LBB0_18:                               #   in Loop: Header=BB0_15 Depth=1
	incq	%rax
	addq	$1760, %rcx                     # imm = 0x6E0
	cmpq	$180, %rax
	je	.LBB0_19
.LBB0_15:                               # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_16 Depth 2
	vpbroadcastq	%rax, %ymm8
	movl	$4, %edx
	vmovdqa	%ymm10, %ymm9
	.p2align	4, 0x90
.LBB0_16:                               #   Parent Loop BB0_15 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	vpaddq	%ymm3, %ymm9, %ymm0
	vpmullq	%ymm8, %ymm0, %ymm0
	vpmovqd	%ymm0, %xmm0
	vpsrld	$1, %xmm0, %xmm1
	vpmuludq	%xmm4, %xmm1, %xmm2
	vpshufd	$245, %xmm1, %xmm1              # xmm1 = xmm1[1,1,3,3]
	vpmuludq	%xmm4, %xmm1, %xmm1
	vpermt2d	%xmm1, %xmm16, %xmm2
	vpsrld	$6, %xmm2, %xmm1
	vpmulld	%xmm5, %xmm1, %xmm1
	vpsubd	%xmm1, %xmm0, %xmm0
	vcvtdq2pd	%xmm0, %ymm0
	vdivpd	%ymm6, %ymm0, %ymm0
	vmovupd	%ymm0, -32(%rcx,%rdx,8)
	cmpq	$220, %rdx
	je	.LBB0_18
# %bb.17:                               #   in Loop: Header=BB0_16 Depth=2
	vpaddq	%ymm7, %ymm9, %ymm0
	vpmullq	%ymm8, %ymm0, %ymm0
	vpmovqd	%ymm0, %xmm0
	vpsrld	$1, %xmm0, %xmm1
	vpmuludq	%xmm4, %xmm1, %xmm2
	vpshufd	$245, %xmm1, %xmm1              # xmm1 = xmm1[1,1,3,3]
	vpmuludq	%xmm4, %xmm1, %xmm1
	vpermt2d	%xmm1, %xmm16, %xmm2
	vpsrld	$6, %xmm2, %xmm1
	vpmulld	%xmm5, %xmm1, %xmm1
	vpsubd	%xmm1, %xmm0, %xmm0
	vcvtdq2pd	%xmm0, %ymm0
	vdivpd	%ymm6, %ymm0, %ymm0
	vmovupd	%ymm0, (%rcx,%rdx,8)
	vpaddq	%ymm15, %ymm9, %ymm9
	addq	$8, %rdx
	jmp	.LBB0_16
.LBB0_19:
	xorl	%ebp, %ebp
	xorl	%eax, %eax
	vzeroupper
	callq	polybench_timer_start@PLT
	vmovsd	.LCPI0_21(%rip), %xmm0          # xmm0 = mem[0],zero
	movq	%r12, %rax
	movq	24(%rsp), %r8                   # 8-byte Reload
	.p2align	4, 0x90
.LBB0_20:                               # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_21 Depth 2
                                        #       Child Loop BB0_22 Depth 3
	movq	%r8, %rbx
	xorl	%edx, %edx
	.p2align	4, 0x90
.LBB0_21:                               #   Parent Loop BB0_20 Depth=1
                                        # =>  This Loop Header: Depth=2
                                        #       Child Loop BB0_22 Depth 3
	imulq	$1520, %rbp, %rcx               # imm = 0x5F0
	addq	%r13, %rcx
	leaq	(%rcx,%rdx,8), %rsi
	movq	$0, (%rcx,%rdx,8)
	vxorpd	%xmm1, %xmm1, %xmm1
	movl	$4, %edi
	movq	%rbx, %rcx
	.p2align	4, 0x90
.LBB0_22:                               #   Parent Loop BB0_20 Depth=1
                                        #     Parent Loop BB0_21 Depth=2
                                        # =>    This Inner Loop Header: Depth=3
	vmulsd	-32(%rax,%rdi,8), %xmm0, %xmm2
	vfmadd132sd	(%rcx), %xmm1, %xmm2    # xmm2 = (xmm2 * mem) + xmm1
	vmovsd	%xmm2, (%rsi)
	vmulsd	-24(%rax,%rdi,8), %xmm0, %xmm1
	vfmadd132sd	1520(%rcx), %xmm2, %xmm1 # xmm1 = (xmm1 * mem) + xmm2
	vmovsd	%xmm1, (%rsi)
	vmulsd	-16(%rax,%rdi,8), %xmm0, %xmm2
	vfmadd132sd	3040(%rcx), %xmm1, %xmm2 # xmm2 = (xmm2 * mem) + xmm1
	vmovsd	%xmm2, (%rsi)
	vmulsd	-8(%rax,%rdi,8), %xmm0, %xmm3
	vfmadd132sd	4560(%rcx), %xmm2, %xmm3 # xmm3 = (xmm3 * mem) + xmm2
	vmovsd	%xmm3, (%rsi)
	vmulsd	(%rax,%rdi,8), %xmm0, %xmm1
	vfmadd132sd	6080(%rcx), %xmm3, %xmm1 # xmm1 = (xmm1 * mem) + xmm3
	vmovsd	%xmm1, (%rsi)
	addq	$5, %rdi
	addq	$7600, %rcx                     # imm = 0x1DB0
	cmpq	$214, %rdi
	jne	.LBB0_22
# %bb.23:                               #   in Loop: Header=BB0_21 Depth=2
	incq	%rdx
	addq	$8, %rbx
	cmpq	$190, %rdx
	jne	.LBB0_21
# %bb.24:                               #   in Loop: Header=BB0_20 Depth=1
	incq	%rbp
	addq	$1680, %rax                     # imm = 0x690
	cmpq	$180, %rbp
	jne	.LBB0_20
# %bb.25:
	xorl	%eax, %eax
	vmovsd	.LCPI0_22(%rip), %xmm0          # xmm0 = mem[0],zero
	movq	%r13, %rcx
	movq	16(%rsp), %r8                   # 8-byte Reload
	.p2align	4, 0x90
.LBB0_26:                               # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_27 Depth 2
                                        #       Child Loop BB0_28 Depth 3
	movq	%r8, %rbx
	xorl	%esi, %esi
	.p2align	4, 0x90
.LBB0_27:                               #   Parent Loop BB0_26 Depth=1
                                        # =>  This Loop Header: Depth=2
                                        #       Child Loop BB0_28 Depth 3
	imulq	$1760, %rax, %rdx               # imm = 0x6E0
	addq	%r15, %rdx
	leaq	(%rdx,%rsi,8), %rdi
	vmulsd	(%rdx,%rsi,8), %xmm0, %xmm1
	vmovsd	%xmm1, (%rdx,%rsi,8)
	movl	$4, %ebp
	movq	%rbx, %rdx
	.p2align	4, 0x90
.LBB0_28:                               #   Parent Loop BB0_26 Depth=1
                                        #     Parent Loop BB0_27 Depth=2
                                        # =>    This Inner Loop Header: Depth=3
	vmovsd	-32(%rcx,%rbp,8), %xmm2         # xmm2 = mem[0],zero
	vfmadd132sd	(%rdx), %xmm1, %xmm2    # xmm2 = (xmm2 * mem) + xmm1
	vmovsd	%xmm2, (%rdi)
	vmovsd	-24(%rcx,%rbp,8), %xmm1         # xmm1 = mem[0],zero
	vfmadd132sd	1760(%rdx), %xmm2, %xmm1 # xmm1 = (xmm1 * mem) + xmm2
	vmovsd	%xmm1, (%rdi)
	vmovsd	-16(%rcx,%rbp,8), %xmm2         # xmm2 = mem[0],zero
	vfmadd132sd	3520(%rdx), %xmm1, %xmm2 # xmm2 = (xmm2 * mem) + xmm1
	vmovsd	%xmm2, (%rdi)
	vmovsd	-8(%rcx,%rbp,8), %xmm3          # xmm3 = mem[0],zero
	vfmadd132sd	5280(%rdx), %xmm2, %xmm3 # xmm3 = (xmm3 * mem) + xmm2
	vmovsd	%xmm3, (%rdi)
	vmovsd	(%rcx,%rbp,8), %xmm1            # xmm1 = mem[0],zero
	vfmadd132sd	7040(%rdx), %xmm3, %xmm1 # xmm1 = (xmm1 * mem) + xmm3
	vmovsd	%xmm1, (%rdi)
	addq	$5, %rbp
	addq	$8800, %rdx                     # imm = 0x2260
	cmpq	$194, %rbp
	jne	.LBB0_28
# %bb.29:                               #   in Loop: Header=BB0_27 Depth=2
	incq	%rsi
	addq	$8, %rbx
	cmpq	$220, %rsi
	jne	.LBB0_27
# %bb.30:                               #   in Loop: Header=BB0_26 Depth=1
	incq	%rax
	addq	$1520, %rcx                     # imm = 0x5F0
	cmpq	$180, %rax
	jne	.LBB0_26
# %bb.31:
	xorl	%eax, %eax
	callq	polybench_timer_stop@PLT
	xorl	%eax, %eax
	callq	polybench_timer_print@PLT
	cmpl	$43, %r14d
	jl	.LBB0_40
# %bb.32:
	movq	8(%rsp), %rax                   # 8-byte Reload
	movq	(%rax), %rax
	cmpb	$0, (%rax)
	je	.LBB0_33
.LBB0_40:
	movq	%r13, %rdi
	callq	free@PLT
	movq	%r12, %rdi
	callq	free@PLT
	movq	24(%rsp), %rdi                  # 8-byte Reload
	callq	free@PLT
	movq	16(%rsp), %rdi                  # 8-byte Reload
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
.LBB0_33:
	.cfi_def_cfa_offset 112
	movq	%r12, 32(%rsp)                  # 8-byte Spill
	movq	stderr@GOTPCREL(%rip), %rbx
	movq	(%rbx), %rcx
	leaq	.L.str.1(%rip), %rdi
	movl	$22, %esi
	movl	$1, %edx
	callq	fwrite@PLT
	movq	(%rbx), %rdi
	leaq	.L.str.2(%rip), %rsi
	leaq	.L.str.3(%rip), %rdx
	xorl	%ebx, %ebx
	xorl	%eax, %eax
	callq	fprintf@PLT
	xorl	%eax, %eax
	movq	%rax, 8(%rsp)                   # 8-byte Spill
	movq	%r15, %rbp
	xorl	%ecx, %ecx
	.p2align	4, 0x90
.LBB0_34:                               # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_35 Depth 2
	movq	%rcx, 40(%rsp)                  # 8-byte Spill
	movq	%rbx, 48(%rsp)                  # 8-byte Spill
	movl	%ebx, %r14d
	xorl	%r12d, %r12d
	movl	$3435973837, %ebx               # imm = 0xCCCCCCCD
.LBB0_35:                               #   Parent Loop BB0_34 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	movl	%r14d, %eax
	imulq	%rbx, %rax
	shrq	$36, %rax
	leal	(%rax,%rax,4), %eax
	movq	8(%rsp), %rcx                   # 8-byte Reload
	leal	(%rcx,%rax,4), %eax
	cmpl	%r12d, %eax
	jne	.LBB0_37
# %bb.36:                               #   in Loop: Header=BB0_35 Depth=2
	movq	stderr@GOTPCREL(%rip), %rax
	movq	(%rax), %rsi
	movl	$10, %edi
	callq	fputc@PLT
.LBB0_37:                               #   in Loop: Header=BB0_35 Depth=2
	movq	stderr@GOTPCREL(%rip), %rax
	movq	(%rax), %rdi
	vmovsd	(%rbp,%r12,8), %xmm0            # xmm0 = mem[0],zero
	leaq	.L.str.5(%rip), %rsi
	movb	$1, %al
	callq	fprintf@PLT
	incq	%r12
	incl	%r14d
	cmpq	$220, %r12
	jne	.LBB0_35
# %bb.38:                               #   in Loop: Header=BB0_34 Depth=1
	movq	40(%rsp), %rcx                  # 8-byte Reload
	incq	%rcx
	addq	$1760, %rbp                     # imm = 0x6E0
	movq	8(%rsp), %rax                   # 8-byte Reload
	addl	$-180, %eax
	movq	%rax, 8(%rsp)                   # 8-byte Spill
	movq	48(%rsp), %rbx                  # 8-byte Reload
	addl	$180, %ebx
	cmpq	$180, %rcx
	jne	.LBB0_34
# %bb.39:
	movq	stderr@GOTPCREL(%rip), %rbx
	movq	(%rbx), %rdi
	leaq	.L.str.6(%rip), %rsi
	leaq	.L.str.3(%rip), %rdx
	xorl	%eax, %eax
	callq	fprintf@PLT
	movq	(%rbx), %rcx
	leaq	.L.str.7(%rip), %rdi
	movl	$22, %esi
	movl	$1, %edx
	callq	fwrite@PLT
	movq	32(%rsp), %r12                  # 8-byte Reload
	jmp	.LBB0_40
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
	.asciz	"D"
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
