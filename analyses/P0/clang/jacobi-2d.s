	.text
	.file	"jacobi-2d.c"
	.section	.rodata.cst16,"aM",@progbits,16
	.p2align	4                               # -- Begin function main
.LCPI0_0:
	.long	0                               # 0x0
	.long	1                               # 0x1
	.long	2                               # 0x2
	.long	3                               # 0x3
	.section	.rodata.cst4,"aM",@progbits,4
	.p2align	2
.LCPI0_1:
	.long	2                               # 0x2
.LCPI0_4:
	.long	3                               # 0x3
.LCPI0_6:
	.long	6                               # 0x6
.LCPI0_7:
	.long	7                               # 0x7
.LCPI0_8:
	.long	8                               # 0x8
	.section	.rodata.cst8,"aM",@progbits,8
	.p2align	3
.LCPI0_2:
	.quad	0x4000000000000000              # double 2
.LCPI0_3:
	.quad	0x406f400000000000              # double 250
.LCPI0_5:
	.quad	0x4008000000000000              # double 3
.LCPI0_9:
	.quad	0x3fc999999999999a              # double 0.20000000000000001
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
	subq	$24, %rsp
	.cfi_def_cfa_offset 80
	.cfi_offset %rbx, -56
	.cfi_offset %r12, -48
	.cfi_offset %r13, -40
	.cfi_offset %r14, -32
	.cfi_offset %r15, -24
	.cfi_offset %rbp, -16
	movq	%rsi, 8(%rsp)                   # 8-byte Spill
	movl	%edi, %r13d
	movl	$62500, %edi                    # imm = 0xF424
	movl	$8, %esi
	callq	polybench_alloc_data@PLT
	movq	%rax, %r14
	movq	%rax, 16(%rsp)                  # 8-byte Spill
	movl	$62500, %edi                    # imm = 0xF424
	movl	$8, %esi
	callq	polybench_alloc_data@PLT
	movq	%rax, %r15
	leaq	32(%r14), %rax
	leaq	32(%r15), %rcx
	xorl	%r10d, %r10d
	vmovsd	.LCPI0_2(%rip), %xmm0           # xmm0 = mem[0],zero
	vmovsd	.LCPI0_3(%rip), %xmm1           # xmm1 = mem[0],zero
	vmovsd	.LCPI0_5(%rip), %xmm2           # xmm2 = mem[0],zero
	vmovdqa	.LCPI0_0(%rip), %xmm9           # xmm9 = [0,1,2,3]
	vpbroadcastd	.LCPI0_1(%rip), %xmm10  # xmm10 = [2,2,2,2]
	vbroadcastsd	.LCPI0_2(%rip), %ymm5   # ymm5 = [2.0E+0,2.0E+0,2.0E+0,2.0E+0]
	vbroadcastsd	.LCPI0_3(%rip), %ymm6   # ymm6 = [2.5E+2,2.5E+2,2.5E+2,2.5E+2]
	vpbroadcastd	.LCPI0_4(%rip), %xmm11  # xmm11 = [3,3,3,3]
	vbroadcastsd	.LCPI0_5(%rip), %ymm8   # ymm8 = [3.0E+0,3.0E+0,3.0E+0,3.0E+0]
	vpbroadcastd	.LCPI0_6(%rip), %xmm12  # xmm12 = [6,6,6,6]
	vpbroadcastd	.LCPI0_7(%rip), %xmm14  # xmm14 = [7,7,7,7]
	vpbroadcastd	.LCPI0_8(%rip), %xmm15  # xmm15 = [8,8,8,8]
	movq	%r15, %r8
	movq	%r14, %r9
	.p2align	4, 0x90
.LBB0_1:                                # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_5 Depth 2
                                        #     Child Loop BB0_8 Depth 2
	imulq	$2000, %r10, %rsi               # imm = 0x7D0
	vcvtsi2sd	%r10d, %xmm16, %xmm3
	leaq	(%r15,%rsi), %rdi
	addq	$2000, %rdi                     # imm = 0x7D0
	leaq	(%r14,%rsi), %rbp
	cmpq	%rdi, %rbp
	jae	.LBB0_4
# %bb.2:                                #   in Loop: Header=BB0_1 Depth=1
	leaq	(%r15,%rsi), %rdi
	addq	%r14, %rsi
	addq	$2000, %rsi                     # imm = 0x7D0
	cmpq	%rsi, %rdi
	jae	.LBB0_4
# %bb.3:                                #   in Loop: Header=BB0_1 Depth=1
	xorl	%ebp, %ebp
	jmp	.LBB0_7
	.p2align	4, 0x90
.LBB0_4:                                #   in Loop: Header=BB0_1 Depth=1
	vbroadcastsd	%xmm3, %ymm13
	xorl	%esi, %esi
	vmovdqa	%xmm9, %xmm4
	.p2align	4, 0x90
.LBB0_5:                                #   Parent Loop BB0_1 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	vpaddd	%xmm4, %xmm10, %xmm7
	vcvtdq2pd	%xmm7, %ymm7
	vfmadd213pd	%ymm5, %ymm13, %ymm7    # ymm7 = (ymm13 * ymm7) + ymm5
	vdivpd	%ymm6, %ymm7, %ymm7
	vmovupd	%ymm7, -32(%rax,%rsi,8)
	vpaddd	%xmm4, %xmm11, %xmm7
	vcvtdq2pd	%xmm7, %ymm7
	vfmadd213pd	%ymm8, %ymm13, %ymm7    # ymm7 = (ymm13 * ymm7) + ymm8
	vdivpd	%ymm6, %ymm7, %ymm7
	vmovupd	%ymm7, -32(%rcx,%rsi,8)
	vpaddd	%xmm4, %xmm12, %xmm7
	vcvtdq2pd	%xmm7, %ymm7
	vfmadd213pd	%ymm5, %ymm13, %ymm7    # ymm7 = (ymm13 * ymm7) + ymm5
	vdivpd	%ymm6, %ymm7, %ymm7
	vmovupd	%ymm7, (%rax,%rsi,8)
	vpaddd	%xmm4, %xmm14, %xmm7
	vcvtdq2pd	%xmm7, %ymm7
	vfmadd213pd	%ymm8, %ymm13, %ymm7    # ymm7 = (ymm13 * ymm7) + ymm8
	vdivpd	%ymm6, %ymm7, %ymm7
	vmovupd	%ymm7, (%rcx,%rsi,8)
	addq	$8, %rsi
	vpaddd	%xmm4, %xmm15, %xmm4
	cmpq	$248, %rsi
	jne	.LBB0_5
# %bb.6:                                #   in Loop: Header=BB0_1 Depth=1
	movl	$248, %ebp
.LBB0_7:                                #   in Loop: Header=BB0_1 Depth=1
	leaq	(%r9,%rbp,8), %rbx
	leaq	(%r8,%rbp,8), %rsi
	xorl	%edi, %edi
	.p2align	4, 0x90
.LBB0_8:                                #   Parent Loop BB0_1 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	leal	(%rdi,%rbp), %edx
	addl	$2, %edx
	vcvtsi2sd	%edx, %xmm16, %xmm4
	vfmadd213sd	%xmm0, %xmm3, %xmm4     # xmm4 = (xmm3 * xmm4) + xmm0
	vdivsd	%xmm1, %xmm4, %xmm4
	vmovsd	%xmm4, (%rbx,%rdi,8)
	leal	3(%rbp,%rdi), %edx
	vcvtsi2sd	%edx, %xmm16, %xmm4
	vmovapd	%xmm4, %xmm7
	vfmadd213sd	%xmm2, %xmm3, %xmm7     # xmm7 = (xmm3 * xmm7) + xmm2
	vdivsd	%xmm1, %xmm7, %xmm7
	vmovsd	%xmm7, (%rsi,%rdi,8)
	vfmadd213sd	%xmm0, %xmm3, %xmm4     # xmm4 = (xmm3 * xmm4) + xmm0
	vdivsd	%xmm1, %xmm4, %xmm4
	vmovsd	%xmm4, 8(%rbx,%rdi,8)
	leal	4(%rbp,%rdi), %edx
	vcvtsi2sd	%edx, %xmm16, %xmm4
	vfmadd213sd	%xmm2, %xmm3, %xmm4     # xmm4 = (xmm3 * xmm4) + xmm2
	vdivsd	%xmm1, %xmm4, %xmm4
	vmovsd	%xmm4, 8(%rsi,%rdi,8)
	leaq	(%rdi,%rbp), %rdx
	addq	$2, %rdx
	addq	$2, %rdi
	cmpq	$250, %rdx
	jne	.LBB0_8
# %bb.9:                                #   in Loop: Header=BB0_1 Depth=1
	incq	%r10
	addq	$2000, %rax                     # imm = 0x7D0
	addq	$2000, %rcx                     # imm = 0x7D0
	addq	$2000, %r9                      # imm = 0x7D0
	addq	$2000, %r8                      # imm = 0x7D0
	cmpq	$250, %r10
	jne	.LBB0_1
# %bb.10:
	xorl	%r12d, %r12d
	xorl	%eax, %eax
	vzeroupper
	callq	polybench_timer_start@PLT
	leaq	8(%r14), %r8
	leaq	4000(%r14), %r9
	leaq	8(%r15), %r10
	vmovsd	.LCPI0_9(%rip), %xmm0           # xmm0 = mem[0],zero
	vbroadcastsd	.LCPI0_9(%rip), %ymm1   # ymm1 = [2.0000000000000001E-1,2.0000000000000001E-1,2.0000000000000001E-1,2.0000000000000001E-1]
	.p2align	4, 0x90
.LBB0_11:                               # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_12 Depth 2
                                        #       Child Loop BB0_15 Depth 3
                                        #       Child Loop BB0_18 Depth 3
                                        #     Child Loop BB0_21 Depth 2
                                        #       Child Loop BB0_24 Depth 3
                                        #       Child Loop BB0_27 Depth 3
	movl	$1, %r11d
	movq	%r9, %rdi
	movq	%r15, %rbx
	movq	%r8, %rdx
	xorl	%ecx, %ecx
	.p2align	4, 0x90
.LBB0_12:                               #   Parent Loop BB0_11 Depth=1
                                        # =>  This Loop Header: Depth=2
                                        #       Child Loop BB0_15 Depth 3
                                        #       Child Loop BB0_18 Depth 3
	imulq	$2000, %rcx, %rax               # imm = 0x7D0
	leaq	(%r14,%rax), %rbp
	addq	$5992, %rbp                     # imm = 0x1768
	leaq	(%rax,%r15), %rsi
	addq	$2008, %rsi                     # imm = 0x7D8
	cmpq	%rbp, %rsi
	jae	.LBB0_14
# %bb.13:                               #   in Loop: Header=BB0_12 Depth=2
	leaq	(%r14,%rax), %rsi
	addq	$8, %rsi
	leaq	(%rax,%r15), %rbp
	addq	$3992, %rbp                     # imm = 0xF98
	movl	$1, %eax
	cmpq	%rbp, %rsi
	jb	.LBB0_17
.LBB0_14:                               #   in Loop: Header=BB0_12 Depth=2
	movl	$251, %eax
	.p2align	4, 0x90
.LBB0_15:                               #   Parent Loop BB0_11 Depth=1
                                        #     Parent Loop BB0_12 Depth=2
                                        # =>    This Inner Loop Header: Depth=3
	vmovupd	-8(%rdx,%rax,8), %ymm2
	vmovupd	24(%rdx,%rax,8), %ymm3
	vmovupd	56(%rdx,%rax,8), %ymm4
	vmovupd	88(%rdx,%rax,8), %ymm5
	vaddpd	-16(%rdx,%rax,8), %ymm2, %ymm2
	vaddpd	16(%rdx,%rax,8), %ymm3, %ymm3
	vaddpd	48(%rdx,%rax,8), %ymm4, %ymm4
	vaddpd	80(%rdx,%rax,8), %ymm5, %ymm5
	vaddpd	(%rdx,%rax,8), %ymm2, %ymm2
	vaddpd	32(%rdx,%rax,8), %ymm3, %ymm3
	vaddpd	64(%rdx,%rax,8), %ymm4, %ymm4
	vaddpd	96(%rdx,%rax,8), %ymm5, %ymm5
	vaddpd	1992(%rdx,%rax,8), %ymm2, %ymm2
	vaddpd	2024(%rdx,%rax,8), %ymm3, %ymm3
	vaddpd	2056(%rdx,%rax,8), %ymm4, %ymm4
	vaddpd	2088(%rdx,%rax,8), %ymm5, %ymm5
	vaddpd	-2008(%rdx,%rax,8), %ymm2, %ymm2
	vaddpd	-1976(%rdx,%rax,8), %ymm3, %ymm3
	vaddpd	-1944(%rdx,%rax,8), %ymm4, %ymm4
	vaddpd	-1912(%rdx,%rax,8), %ymm5, %ymm5
	vmulpd	%ymm1, %ymm2, %ymm2
	vmulpd	%ymm1, %ymm3, %ymm3
	vmulpd	%ymm1, %ymm4, %ymm4
	vmulpd	%ymm1, %ymm5, %ymm5
	vmovupd	%ymm2, (%rbx,%rax,8)
	vmovupd	%ymm3, 32(%rbx,%rax,8)
	vmovupd	%ymm4, 64(%rbx,%rax,8)
	vmovupd	%ymm5, 96(%rbx,%rax,8)
	addq	$16, %rax
	cmpq	$491, %rax                      # imm = 0x1EB
	jne	.LBB0_15
# %bb.16:                               #   in Loop: Header=BB0_12 Depth=2
	movl	$241, %eax
.LBB0_17:                               #   in Loop: Header=BB0_12 Depth=2
	incq	%r11
	addq	$-249, %rax
	.p2align	4, 0x90
.LBB0_18:                               #   Parent Loop BB0_11 Depth=1
                                        #     Parent Loop BB0_12 Depth=2
                                        # =>    This Inner Loop Header: Depth=3
	vmovsd	-8(%rdi,%rax,8), %xmm2          # xmm2 = mem[0],zero
	vaddsd	-16(%rdi,%rax,8), %xmm2, %xmm2
	vaddsd	(%rdi,%rax,8), %xmm2, %xmm2
	vaddsd	1992(%rdi,%rax,8), %xmm2, %xmm2
	vaddsd	-2008(%rdi,%rax,8), %xmm2, %xmm2
	vmulsd	%xmm0, %xmm2, %xmm2
	vmovsd	%xmm2, 3992(%rbx,%rax,8)
	vmovsd	(%rdi,%rax,8), %xmm2            # xmm2 = mem[0],zero
	vaddsd	-8(%rdi,%rax,8), %xmm2, %xmm2
	vaddsd	8(%rdi,%rax,8), %xmm2, %xmm2
	vaddsd	2000(%rdi,%rax,8), %xmm2, %xmm2
	vaddsd	-2000(%rdi,%rax,8), %xmm2, %xmm2
	vmulsd	%xmm0, %xmm2, %xmm2
	vmovsd	%xmm2, 4000(%rbx,%rax,8)
	addq	$2, %rax
	jne	.LBB0_18
# %bb.19:                               #   in Loop: Header=BB0_12 Depth=2
	incq	%rcx
	addq	$2000, %rdx                     # imm = 0x7D0
	addq	$2000, %rbx                     # imm = 0x7D0
	addq	$2000, %rdi                     # imm = 0x7D0
	cmpq	$249, %r11
	jne	.LBB0_12
# %bb.20:                               #   in Loop: Header=BB0_11 Depth=1
	movl	$1, %r11d
	movq	%r15, %rdi
	movq	%r14, %rbx
	movq	%r10, %rdx
	xorl	%ecx, %ecx
	.p2align	4, 0x90
.LBB0_21:                               #   Parent Loop BB0_11 Depth=1
                                        # =>  This Loop Header: Depth=2
                                        #       Child Loop BB0_24 Depth 3
                                        #       Child Loop BB0_27 Depth 3
	imulq	$2000, %rcx, %rax               # imm = 0x7D0
	leaq	(%r15,%rax), %rbp
	addq	$5992, %rbp                     # imm = 0x1768
	leaq	(%rax,%r14), %rsi
	addq	$2008, %rsi                     # imm = 0x7D8
	cmpq	%rbp, %rsi
	jae	.LBB0_23
# %bb.22:                               #   in Loop: Header=BB0_21 Depth=2
	leaq	(%r15,%rax), %rsi
	addq	$8, %rsi
	leaq	(%rax,%r14), %rbp
	addq	$3992, %rbp                     # imm = 0xF98
	movl	$1, %eax
	cmpq	%rbp, %rsi
	jb	.LBB0_26
.LBB0_23:                               #   in Loop: Header=BB0_21 Depth=2
	movl	$251, %eax
	.p2align	4, 0x90
.LBB0_24:                               #   Parent Loop BB0_11 Depth=1
                                        #     Parent Loop BB0_21 Depth=2
                                        # =>    This Inner Loop Header: Depth=3
	vmovupd	-8(%rdx,%rax,8), %ymm2
	vmovupd	24(%rdx,%rax,8), %ymm3
	vmovupd	56(%rdx,%rax,8), %ymm4
	vmovupd	88(%rdx,%rax,8), %ymm5
	vaddpd	-16(%rdx,%rax,8), %ymm2, %ymm2
	vaddpd	16(%rdx,%rax,8), %ymm3, %ymm3
	vaddpd	48(%rdx,%rax,8), %ymm4, %ymm4
	vaddpd	80(%rdx,%rax,8), %ymm5, %ymm5
	vaddpd	(%rdx,%rax,8), %ymm2, %ymm2
	vaddpd	32(%rdx,%rax,8), %ymm3, %ymm3
	vaddpd	64(%rdx,%rax,8), %ymm4, %ymm4
	vaddpd	96(%rdx,%rax,8), %ymm5, %ymm5
	vaddpd	1992(%rdx,%rax,8), %ymm2, %ymm2
	vaddpd	2024(%rdx,%rax,8), %ymm3, %ymm3
	vaddpd	2056(%rdx,%rax,8), %ymm4, %ymm4
	vaddpd	2088(%rdx,%rax,8), %ymm5, %ymm5
	vaddpd	-2008(%rdx,%rax,8), %ymm2, %ymm2
	vaddpd	-1976(%rdx,%rax,8), %ymm3, %ymm3
	vaddpd	-1944(%rdx,%rax,8), %ymm4, %ymm4
	vaddpd	-1912(%rdx,%rax,8), %ymm5, %ymm5
	vmulpd	%ymm1, %ymm2, %ymm2
	vmulpd	%ymm1, %ymm3, %ymm3
	vmulpd	%ymm1, %ymm4, %ymm4
	vmulpd	%ymm1, %ymm5, %ymm5
	vmovupd	%ymm2, (%rbx,%rax,8)
	vmovupd	%ymm3, 32(%rbx,%rax,8)
	vmovupd	%ymm4, 64(%rbx,%rax,8)
	vmovupd	%ymm5, 96(%rbx,%rax,8)
	addq	$16, %rax
	cmpq	$491, %rax                      # imm = 0x1EB
	jne	.LBB0_24
# %bb.25:                               #   in Loop: Header=BB0_21 Depth=2
	movl	$241, %eax
.LBB0_26:                               #   in Loop: Header=BB0_21 Depth=2
	incq	%r11
	addq	$249, %rax
	.p2align	4, 0x90
.LBB0_27:                               #   Parent Loop BB0_11 Depth=1
                                        #     Parent Loop BB0_21 Depth=2
                                        # =>    This Inner Loop Header: Depth=3
	vmovsd	8(%rdi,%rax,8), %xmm2           # xmm2 = mem[0],zero
	vaddsd	(%rdi,%rax,8), %xmm2, %xmm2
	vaddsd	16(%rdi,%rax,8), %xmm2, %xmm2
	vaddsd	2008(%rdi,%rax,8), %xmm2, %xmm2
	vaddsd	-1992(%rdi,%rax,8), %xmm2, %xmm2
	vmulsd	%xmm0, %xmm2, %xmm2
	vmovsd	%xmm2, 8(%rbx,%rax,8)
	vmovsd	16(%rdi,%rax,8), %xmm2          # xmm2 = mem[0],zero
	vaddsd	8(%rdi,%rax,8), %xmm2, %xmm2
	vaddsd	24(%rdi,%rax,8), %xmm2, %xmm2
	vaddsd	2016(%rdi,%rax,8), %xmm2, %xmm2
	vaddsd	-1984(%rdi,%rax,8), %xmm2, %xmm2
	vmulsd	%xmm0, %xmm2, %xmm2
	vmovsd	%xmm2, 16(%rbx,%rax,8)
	addq	$2, %rax
	cmpq	$498, %rax                      # imm = 0x1F2
	jne	.LBB0_27
# %bb.28:                               #   in Loop: Header=BB0_21 Depth=2
	incq	%rcx
	addq	$2000, %rdx                     # imm = 0x7D0
	addq	$2000, %rbx                     # imm = 0x7D0
	addq	$2000, %rdi                     # imm = 0x7D0
	cmpq	$249, %r11
	jne	.LBB0_21
# %bb.29:                               #   in Loop: Header=BB0_11 Depth=1
	incl	%r12d
	cmpl	$100, %r12d
	jne	.LBB0_11
# %bb.30:
	xorl	%eax, %eax
	vzeroupper
	callq	polybench_timer_stop@PLT
	xorl	%eax, %eax
	callq	polybench_timer_print@PLT
	cmpl	$43, %r13d
	jl	.LBB0_39
# %bb.31:
	movq	8(%rsp), %rax                   # 8-byte Reload
	movq	(%rax), %rax
	cmpb	$0, (%rax)
	je	.LBB0_32
.LBB0_39:
	movq	16(%rsp), %rdi                  # 8-byte Reload
	callq	free@PLT
	movq	%r15, %rdi
	callq	free@PLT
	xorl	%eax, %eax
	addq	$24, %rsp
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
.LBB0_32:
	.cfi_def_cfa_offset 80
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
	xorl	%r13d, %r13d
	xorl	%r12d, %r12d
	.p2align	4, 0x90
.LBB0_33:                               # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_34 Depth 2
	movq	%rbx, 8(%rsp)                   # 8-byte Spill
	movl	%ebx, %ebp
	xorl	%ebx, %ebx
.LBB0_34:                               #   Parent Loop BB0_33 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	movl	%ebp, %eax
	movl	$3435973837, %ecx               # imm = 0xCCCCCCCD
	imulq	%rcx, %rax
	shrq	$36, %rax
	leal	(%rax,%rax,4), %eax
	leal	(%r13,%rax,4), %eax
	cmpl	%ebx, %eax
	jne	.LBB0_36
# %bb.35:                               #   in Loop: Header=BB0_34 Depth=2
	movq	stderr@GOTPCREL(%rip), %rax
	movq	(%rax), %rsi
	movl	$10, %edi
	callq	fputc@PLT
.LBB0_36:                               #   in Loop: Header=BB0_34 Depth=2
	movq	stderr@GOTPCREL(%rip), %rax
	movq	(%rax), %rdi
	vmovsd	(%r14,%rbx,8), %xmm0            # xmm0 = mem[0],zero
	leaq	.L.str.5(%rip), %rsi
	movb	$1, %al
	callq	fprintf@PLT
	incq	%rbx
	incl	%ebp
	cmpq	$250, %rbx
	jne	.LBB0_34
# %bb.37:                               #   in Loop: Header=BB0_33 Depth=1
	incq	%r12
	addq	$2000, %r14                     # imm = 0x7D0
	addl	$-250, %r13d
	movq	8(%rsp), %rbx                   # 8-byte Reload
	addl	$250, %ebx
	cmpq	$250, %r12
	jne	.LBB0_33
# %bb.38:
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
	jmp	.LBB0_39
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
	.asciz	"A"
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
