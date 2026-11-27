	.text
	.file	"cholesky.c"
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
	.long	4294967292                      # 0xfffffffc
.LCPI0_2:
	.long	4294967288                      # 0xfffffff8
.LCPI0_3:
	.long	4294967284                      # 0xfffffff4
.LCPI0_6:
	.long	16                              # 0x10
	.section	.rodata.cst8,"aM",@progbits,8
	.p2align	3
.LCPI0_4:
	.quad	0x4079000000000000              # double 400
.LCPI0_5:
	.quad	0x3ff0000000000000              # double 1
.LCPI0_8:
	.quad	3200                            # 0xc80
.LCPI0_9:
	.quad	16                              # 0x10
	.section	.rodata.cst32,"aM",@progbits,32
	.p2align	5
.LCPI0_7:
	.quad	0                               # 0x0
	.quad	1                               # 0x1
	.quad	2                               # 0x2
	.quad	3                               # 0x3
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
	subq	$168, %rsp
	.cfi_def_cfa_offset 224
	.cfi_offset %rbx, -56
	.cfi_offset %r12, -48
	.cfi_offset %r13, -40
	.cfi_offset %r14, -32
	.cfi_offset %r15, -24
	.cfi_offset %rbp, -16
	movq	%rsi, 40(%rsp)                  # 8-byte Spill
	movl	%edi, 36(%rsp)                  # 4-byte Spill
	movl	$160000, %edi                   # imm = 0x27100
	movl	$8, %esi
	callq	polybench_alloc_data@PLT
	movq	%rax, %r15
	leaq	96(%rax), %rbx
	movl	$1, %ebp
	xorl	%r14d, %r14d
	vmovsd	.LCPI0_4(%rip), %xmm5           # xmm5 = mem[0],zero
	vmovsd	.LCPI0_5(%rip), %xmm6           # xmm6 = mem[0],zero
	movabsq	$4607182418800017408, %r12      # imm = 0x3FF0000000000000
	vpxor	%xmm7, %xmm7, %xmm7
	vpbroadcastd	.LCPI0_1(%rip), %xmm8   # xmm8 = [4294967292,4294967292,4294967292,4294967292]
	vpbroadcastd	.LCPI0_2(%rip), %xmm9   # xmm9 = [4294967288,4294967288,4294967288,4294967288]
	vpbroadcastd	.LCPI0_3(%rip), %xmm10  # xmm10 = [4294967284,4294967284,4294967284,4294967284]
	vbroadcastsd	.LCPI0_4(%rip), %ymm11  # ymm11 = [4.0E+2,4.0E+2,4.0E+2,4.0E+2]
	vbroadcastsd	.LCPI0_5(%rip), %ymm12  # ymm12 = [1.0E+0,1.0E+0,1.0E+0,1.0E+0]
	vpbroadcastd	.LCPI0_6(%rip), %xmm13  # xmm13 = [16,16,16,16]
	movq	%rax, %r13
	vmovdqa	%xmm8, 16(%rsp)                 # 16-byte Spill
	vmovdqa	%xmm9, 80(%rsp)                 # 16-byte Spill
	vmovdqa	%xmm10, 64(%rsp)                # 16-byte Spill
	vmovupd	%ymm11, 128(%rsp)               # 32-byte Spill
	vmovupd	%ymm12, 96(%rsp)                # 32-byte Spill
	vmovdqa	%xmm13, 48(%rsp)                # 16-byte Spill
	jmp	.LBB0_1
	.p2align	4, 0x90
.LBB0_10:                               #   in Loop: Header=BB0_1 Depth=1
	imulq	$3200, %r14, %rax               # imm = 0xC80
	addq	%r15, %rax
	movq	%r12, (%rax,%r14,8)
	incq	%rbp
	addq	$3200, %rbx                     # imm = 0xC80
	addq	$3200, %r13                     # imm = 0xC80
	movq	%rdi, %r14
	cmpq	$400, %rdi                      # imm = 0x190
	je	.LBB0_11
.LBB0_1:                                # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_4 Depth 2
                                        #     Child Loop BB0_7 Depth 2
	leaq	1(%r14), %rdi
	cmpq	$15, %r14
	jae	.LBB0_3
# %bb.2:                                #   in Loop: Header=BB0_1 Depth=1
	xorl	%eax, %eax
	jmp	.LBB0_6
	.p2align	4, 0x90
.LBB0_3:                                #   in Loop: Header=BB0_1 Depth=1
	movq	%rbp, %rcx
	andq	$-16, %rcx
	movq	%rdi, %rax
	andq	$-16, %rax
	xorl	%edx, %edx
	vmovdqa	.LCPI0_0(%rip), %xmm0           # xmm0 = [0,1,2,3]
	.p2align	4, 0x90
.LBB0_4:                                #   Parent Loop BB0_1 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	vpsubd	%xmm0, %xmm7, %xmm1
	vpsubd	%xmm0, %xmm8, %xmm2
	vpsubd	%xmm0, %xmm9, %xmm3
	vcvtdq2pd	%xmm1, %ymm1
	vcvtdq2pd	%xmm2, %ymm2
	vpsubd	%xmm0, %xmm10, %xmm4
	vcvtdq2pd	%xmm3, %ymm3
	vcvtdq2pd	%xmm4, %ymm4
	vdivpd	%ymm11, %ymm1, %ymm1
	vdivpd	%ymm11, %ymm2, %ymm2
	vdivpd	%ymm11, %ymm3, %ymm3
	vdivpd	%ymm11, %ymm4, %ymm4
	vaddpd	%ymm1, %ymm12, %ymm1
	vaddpd	%ymm2, %ymm12, %ymm2
	vaddpd	%ymm3, %ymm12, %ymm3
	vmovupd	%ymm1, -96(%rbx,%rdx,8)
	vmovupd	%ymm2, -64(%rbx,%rdx,8)
	vmovupd	%ymm3, -32(%rbx,%rdx,8)
	vaddpd	%ymm4, %ymm12, %ymm1
	vmovupd	%ymm1, (%rbx,%rdx,8)
	addq	$16, %rdx
	vpaddd	%xmm0, %xmm13, %xmm0
	cmpq	%rdx, %rcx
	jne	.LBB0_4
# %bb.5:                                #   in Loop: Header=BB0_1 Depth=1
	cmpq	%rax, %rdi
	je	.LBB0_8
.LBB0_6:                                #   in Loop: Header=BB0_1 Depth=1
	movl	%eax, %ecx
	negl	%ecx
	.p2align	4, 0x90
.LBB0_7:                                #   Parent Loop BB0_1 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	vcvtsi2sd	%ecx, %xmm14, %xmm0
	vdivsd	%xmm5, %xmm0, %xmm0
	vaddsd	%xmm6, %xmm0, %xmm0
	vmovsd	%xmm0, (%r13,%rax,8)
	incq	%rax
	decl	%ecx
	cmpq	%rax, %rbp
	jne	.LBB0_7
.LBB0_8:                                #   in Loop: Header=BB0_1 Depth=1
	cmpq	$398, %r14                      # imm = 0x18E
	ja	.LBB0_10
# %bb.9:                                #   in Loop: Header=BB0_1 Depth=1
	leaq	(,%r14,8), %rax
	movl	$3184, %edx                     # imm = 0xC70
	subq	%rax, %rdx
	movabsq	$34359738360, %rax              # imm = 0x7FFFFFFF8
	andq	%rax, %rdx
	imulq	$3208, %r14, %rax               # imm = 0xC88
	movq	%rdi, 8(%rsp)                   # 8-byte Spill
	leaq	(%rax,%r15), %rdi
	addq	$8, %rdi
	addq	$8, %rdx
	xorl	%esi, %esi
	vzeroupper
	callq	memset@PLT
	movq	8(%rsp), %rdi                   # 8-byte Reload
	vmovdqa	48(%rsp), %xmm13                # 16-byte Reload
	vmovupd	96(%rsp), %ymm12                # 32-byte Reload
	vmovupd	128(%rsp), %ymm11               # 32-byte Reload
	vmovdqa	64(%rsp), %xmm10                # 16-byte Reload
	vmovdqa	80(%rsp), %xmm9                 # 16-byte Reload
	vmovdqa	16(%rsp), %xmm8                 # 16-byte Reload
	vpxor	%xmm7, %xmm7, %xmm7
	vmovsd	.LCPI0_5(%rip), %xmm6           # xmm6 = mem[0],zero
	vmovsd	.LCPI0_4(%rip), %xmm5           # xmm5 = mem[0],zero
	jmp	.LBB0_10
.LBB0_11:
	movl	$160000, %edi                   # imm = 0x27100
	movl	$8, %esi
	vzeroupper
	callq	polybench_alloc_data@PLT
	movq	%rax, %r14
	xorl	%ebx, %ebx
	movl	$1280000, %edx                  # imm = 0x138800
	movq	%rax, %rdi
	xorl	%esi, %esi
	callq	memset@PLT
	vmovdqa	.LCPI0_7(%rip), %ymm0           # ymm0 = [0,1,2,3]
	vpbroadcastq	.LCPI0_8(%rip), %ymm1   # ymm1 = [3200,3200,3200,3200]
	vpbroadcastq	%r15, %ymm2
	vpbroadcastq	.LCPI0_9(%rip), %ymm3   # ymm3 = [16,16,16,16]
	movq	%r15, 16(%rsp)                  # 8-byte Spill
	jmp	.LBB0_12
	.p2align	4, 0x90
.LBB0_20:                               #   in Loop: Header=BB0_12 Depth=1
	incq	%rbx
	addq	$8, 16(%rsp)                    # 8-byte Folded Spill
	cmpq	$400, %rbx                      # imm = 0x190
	je	.LBB0_21
.LBB0_12:                               # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_13 Depth 2
                                        #       Child Loop BB0_18 Depth 3
                                        #       Child Loop BB0_16 Depth 3
	leaq	(,%rbx,8), %rax
	movq	%rax, 8(%rsp)                   # 8-byte Spill
	leaq	(%r15,%rbx,8), %r10
	leaq	(%r15,%rbx,8), %r11
	addq	$1276808, %r11                  # imm = 0x137B88
	leaq	8(,%rbx,8), %r12
	movq	%r14, %rbp
	xorl	%r13d, %r13d
	jmp	.LBB0_13
	.p2align	4, 0x90
.LBB0_19:                               #   in Loop: Header=BB0_13 Depth=2
	incq	%r13
	addq	$3200, %rbp                     # imm = 0xC80
	cmpq	$400, %r13                      # imm = 0x190
	je	.LBB0_20
.LBB0_13:                               #   Parent Loop BB0_12 Depth=1
                                        # =>  This Loop Header: Depth=2
                                        #       Child Loop BB0_18 Depth 3
                                        #       Child Loop BB0_16 Depth 3
	imulq	$3200, %r13, %rax               # imm = 0xC80
	leaq	(%r14,%rax), %rdx
	leaq	(%r14,%rax), %rsi
	addq	$3200, %rsi                     # imm = 0xC80
	leaq	(%r15,%rax), %rcx
	leaq	(%rcx,%rbx,8), %rcx
	leaq	(%r12,%rax), %rdi
	addq	%r15, %rdi
	addq	8(%rsp), %rax                   # 8-byte Folded Reload
	movq	%r15, %r9
	addq	%r15, %rax
	cmpq	%r11, %rdx
	setb	%r8b
	cmpq	%rsi, %r10
	setb	%r15b
	cmpq	%rdi, %rdx
	setb	%dl
	cmpq	%rsi, %rax
	setb	%al
	testb	%r15b, %r8b
	jne	.LBB0_15
# %bb.14:                               #   in Loop: Header=BB0_13 Depth=2
	andb	%al, %dl
	jne	.LBB0_15
# %bb.17:                               #   in Loop: Header=BB0_13 Depth=2
	vbroadcastsd	(%rcx), %ymm4
	movl	$12, %ecx
	vmovdqa	%ymm0, %ymm5
	movq	%r9, %r15
	.p2align	4, 0x90
.LBB0_18:                               #   Parent Loop BB0_12 Depth=1
                                        #     Parent Loop BB0_13 Depth=2
                                        # =>    This Inner Loop Header: Depth=3
	vpmullq	%ymm1, %ymm5, %ymm6
	vpbroadcastq	%rbx, %ymm7
	vpsllq	$3, %ymm7, %ymm7
	vpaddq	%ymm7, %ymm2, %ymm7
	vpaddq	%ymm7, %ymm6, %ymm6
	vpxor	%xmm7, %xmm7, %xmm7
	kxnorw	%k0, %k0, %k1
	vgatherqpd	(,%ymm6), %ymm7 {%k1}
	vpxor	%xmm8, %xmm8, %xmm8
	kxnorw	%k0, %k0, %k1
	vgatherqpd	12800(,%ymm6), %ymm8 {%k1}
	vpxor	%xmm9, %xmm9, %xmm9
	kxnorw	%k0, %k0, %k1
	vgatherqpd	25600(,%ymm6), %ymm9 {%k1}
	vpxor	%xmm10, %xmm10, %xmm10
	kxnorw	%k0, %k0, %k1
	vgatherqpd	38400(,%ymm6), %ymm10 {%k1}
	vfmadd213pd	-96(%rbp,%rcx,8), %ymm4, %ymm7 # ymm7 = (ymm4 * ymm7) + mem
	vfmadd213pd	-64(%rbp,%rcx,8), %ymm4, %ymm8 # ymm8 = (ymm4 * ymm8) + mem
	vfmadd213pd	-32(%rbp,%rcx,8), %ymm4, %ymm9 # ymm9 = (ymm4 * ymm9) + mem
	vfmadd213pd	(%rbp,%rcx,8), %ymm4, %ymm10 # ymm10 = (ymm4 * ymm10) + mem
	vmovupd	%ymm7, -96(%rbp,%rcx,8)
	vmovupd	%ymm8, -64(%rbp,%rcx,8)
	vmovupd	%ymm9, -32(%rbp,%rcx,8)
	vmovupd	%ymm10, (%rbp,%rcx,8)
	vpaddq	%ymm3, %ymm5, %ymm5
	addq	$16, %rcx
	cmpq	$412, %rcx                      # imm = 0x19C
	jne	.LBB0_18
	jmp	.LBB0_19
	.p2align	4, 0x90
.LBB0_15:                               #   in Loop: Header=BB0_13 Depth=2
	movl	$4, %edx
	movq	16(%rsp), %rsi                  # 8-byte Reload
	movq	%r9, %r15
	.p2align	4, 0x90
.LBB0_16:                               #   Parent Loop BB0_12 Depth=1
                                        #     Parent Loop BB0_13 Depth=2
                                        # =>    This Inner Loop Header: Depth=3
	vmovsd	(%rcx), %xmm4                   # xmm4 = mem[0],zero
	vmovsd	(%rsi), %xmm5                   # xmm5 = mem[0],zero
	vfmadd213sd	-32(%rbp,%rdx,8), %xmm4, %xmm5 # xmm5 = (xmm4 * xmm5) + mem
	vmovsd	%xmm5, -32(%rbp,%rdx,8)
	vmovsd	(%rcx), %xmm4                   # xmm4 = mem[0],zero
	vmovsd	3200(%rsi), %xmm5               # xmm5 = mem[0],zero
	vfmadd213sd	-24(%rbp,%rdx,8), %xmm4, %xmm5 # xmm5 = (xmm4 * xmm5) + mem
	vmovsd	%xmm5, -24(%rbp,%rdx,8)
	vmovsd	(%rcx), %xmm4                   # xmm4 = mem[0],zero
	vmovsd	6400(%rsi), %xmm5               # xmm5 = mem[0],zero
	vfmadd213sd	-16(%rbp,%rdx,8), %xmm4, %xmm5 # xmm5 = (xmm4 * xmm5) + mem
	vmovsd	%xmm5, -16(%rbp,%rdx,8)
	vmovsd	(%rcx), %xmm4                   # xmm4 = mem[0],zero
	vmovsd	9600(%rsi), %xmm5               # xmm5 = mem[0],zero
	vfmadd213sd	-8(%rbp,%rdx,8), %xmm4, %xmm5 # xmm5 = (xmm4 * xmm5) + mem
	vmovsd	%xmm5, -8(%rbp,%rdx,8)
	vmovsd	(%rcx), %xmm4                   # xmm4 = mem[0],zero
	vmovsd	12800(%rsi), %xmm5              # xmm5 = mem[0],zero
	vfmadd213sd	(%rbp,%rdx,8), %xmm4, %xmm5 # xmm5 = (xmm4 * xmm5) + mem
	vmovsd	%xmm5, (%rbp,%rdx,8)
	addq	$5, %rdx
	addq	$16000, %rsi                    # imm = 0x3E80
	cmpq	$404, %rdx                      # imm = 0x194
	jne	.LBB0_16
	jmp	.LBB0_19
.LBB0_21:
	leaq	56(%r14), %rax
	leaq	56(%r15), %rcx
	xorl	%edx, %edx
	jmp	.LBB0_22
	.p2align	4, 0x90
.LBB0_62:                               #   in Loop: Header=BB0_22 Depth=1
	vmovups	(%r14,%rsi), %ymm0
	vmovups	32(%r14,%rsi), %ymm1
	vmovups	64(%r14,%rsi), %ymm2
	vmovups	96(%r14,%rsi), %ymm3
	vmovups	%ymm0, (%r15,%rsi)
	vmovups	%ymm1, 32(%r15,%rsi)
	vmovups	%ymm2, 64(%r15,%rsi)
	vmovups	%ymm3, 96(%r15,%rsi)
	vmovups	128(%r14,%rsi), %ymm0
	vmovups	160(%r14,%rsi), %ymm1
	vmovups	192(%r14,%rsi), %ymm2
	vmovups	224(%r14,%rsi), %ymm3
	vmovups	%ymm0, 128(%r15,%rsi)
	vmovups	%ymm1, 160(%r15,%rsi)
	vmovups	%ymm2, 192(%r15,%rsi)
	vmovups	%ymm3, 224(%r15,%rsi)
	vmovups	256(%r14,%rsi), %ymm0
	vmovups	288(%r14,%rsi), %ymm1
	vmovups	320(%r14,%rsi), %ymm2
	vmovups	352(%r14,%rsi), %ymm3
	vmovups	%ymm0, 256(%r15,%rsi)
	vmovups	%ymm1, 288(%r15,%rsi)
	vmovups	%ymm2, 320(%r15,%rsi)
	vmovups	%ymm3, 352(%r15,%rsi)
	vmovups	384(%r14,%rsi), %ymm0
	vmovups	416(%r14,%rsi), %ymm1
	vmovups	448(%r14,%rsi), %ymm2
	vmovups	480(%r14,%rsi), %ymm3
	vmovups	%ymm0, 384(%r15,%rsi)
	vmovups	%ymm1, 416(%r15,%rsi)
	vmovups	%ymm2, 448(%r15,%rsi)
	vmovups	%ymm3, 480(%r15,%rsi)
	vmovups	512(%r14,%rsi), %ymm0
	vmovups	544(%r14,%rsi), %ymm1
	vmovups	576(%r14,%rsi), %ymm2
	vmovups	608(%r14,%rsi), %ymm3
	vmovups	%ymm0, 512(%r15,%rsi)
	vmovups	%ymm1, 544(%r15,%rsi)
	vmovups	%ymm2, 576(%r15,%rsi)
	vmovups	%ymm3, 608(%r15,%rsi)
	vmovups	640(%r14,%rsi), %ymm0
	vmovups	672(%r14,%rsi), %ymm1
	vmovups	704(%r14,%rsi), %ymm2
	vmovups	736(%r14,%rsi), %ymm3
	vmovups	%ymm0, 640(%r15,%rsi)
	vmovups	%ymm1, 672(%r15,%rsi)
	vmovups	%ymm2, 704(%r15,%rsi)
	vmovups	%ymm3, 736(%r15,%rsi)
	vmovups	768(%r14,%rsi), %ymm0
	vmovups	800(%r14,%rsi), %ymm1
	vmovups	832(%r14,%rsi), %ymm2
	vmovups	864(%r14,%rsi), %ymm3
	vmovups	%ymm0, 768(%r15,%rsi)
	vmovups	%ymm1, 800(%r15,%rsi)
	vmovups	%ymm2, 832(%r15,%rsi)
	vmovups	%ymm3, 864(%r15,%rsi)
	vmovups	896(%r14,%rsi), %ymm0
	vmovups	928(%r14,%rsi), %ymm1
	vmovups	960(%r14,%rsi), %ymm2
	vmovups	992(%r14,%rsi), %ymm3
	vmovups	%ymm0, 896(%r15,%rsi)
	vmovups	%ymm1, 928(%r15,%rsi)
	vmovups	%ymm2, 960(%r15,%rsi)
	vmovups	%ymm3, 992(%r15,%rsi)
	vmovups	1024(%r14,%rsi), %ymm0
	vmovups	1056(%r14,%rsi), %ymm1
	vmovups	1088(%r14,%rsi), %ymm2
	vmovups	1120(%r14,%rsi), %ymm3
	vmovups	%ymm0, 1024(%r15,%rsi)
	vmovups	%ymm1, 1056(%r15,%rsi)
	vmovups	%ymm2, 1088(%r15,%rsi)
	vmovups	%ymm3, 1120(%r15,%rsi)
	vmovups	1152(%r14,%rsi), %ymm0
	vmovups	1184(%r14,%rsi), %ymm1
	vmovups	1216(%r14,%rsi), %ymm2
	vmovups	1248(%r14,%rsi), %ymm3
	vmovups	%ymm0, 1152(%r15,%rsi)
	vmovups	%ymm1, 1184(%r15,%rsi)
	vmovups	%ymm2, 1216(%r15,%rsi)
	vmovups	%ymm3, 1248(%r15,%rsi)
	vmovups	1280(%r14,%rsi), %ymm0
	vmovups	1312(%r14,%rsi), %ymm1
	vmovups	1344(%r14,%rsi), %ymm2
	vmovups	1376(%r14,%rsi), %ymm3
	vmovups	%ymm0, 1280(%r15,%rsi)
	vmovups	%ymm1, 1312(%r15,%rsi)
	vmovups	%ymm2, 1344(%r15,%rsi)
	vmovups	%ymm3, 1376(%r15,%rsi)
	vmovups	1408(%r14,%rsi), %ymm0
	vmovups	1440(%r14,%rsi), %ymm1
	vmovups	1472(%r14,%rsi), %ymm2
	vmovups	1504(%r14,%rsi), %ymm3
	vmovups	%ymm0, 1408(%r15,%rsi)
	vmovups	%ymm1, 1440(%r15,%rsi)
	vmovups	%ymm2, 1472(%r15,%rsi)
	vmovups	%ymm3, 1504(%r15,%rsi)
	vmovups	1536(%r14,%rsi), %ymm0
	vmovups	1568(%r14,%rsi), %ymm1
	vmovups	1600(%r14,%rsi), %ymm2
	vmovups	1632(%r14,%rsi), %ymm3
	vmovups	%ymm0, 1536(%r15,%rsi)
	vmovups	%ymm1, 1568(%r15,%rsi)
	vmovups	%ymm2, 1600(%r15,%rsi)
	vmovups	%ymm3, 1632(%r15,%rsi)
	vmovups	1664(%r14,%rsi), %ymm0
	vmovups	1696(%r14,%rsi), %ymm1
	vmovups	1728(%r14,%rsi), %ymm2
	vmovups	1760(%r14,%rsi), %ymm3
	vmovups	%ymm0, 1664(%r15,%rsi)
	vmovups	%ymm1, 1696(%r15,%rsi)
	vmovups	%ymm2, 1728(%r15,%rsi)
	vmovups	%ymm3, 1760(%r15,%rsi)
	vmovups	1792(%r14,%rsi), %ymm0
	vmovups	1824(%r14,%rsi), %ymm1
	vmovups	1856(%r14,%rsi), %ymm2
	vmovups	1888(%r14,%rsi), %ymm3
	vmovups	%ymm0, 1792(%r15,%rsi)
	vmovups	%ymm1, 1824(%r15,%rsi)
	vmovups	%ymm2, 1856(%r15,%rsi)
	vmovups	%ymm3, 1888(%r15,%rsi)
	vmovups	1920(%r14,%rsi), %ymm0
	vmovups	1952(%r14,%rsi), %ymm1
	vmovups	1984(%r14,%rsi), %ymm2
	vmovups	2016(%r14,%rsi), %ymm3
	vmovups	%ymm0, 1920(%r15,%rsi)
	vmovups	%ymm1, 1952(%r15,%rsi)
	vmovups	%ymm2, 1984(%r15,%rsi)
	vmovups	%ymm3, 2016(%r15,%rsi)
	vmovups	2048(%r14,%rsi), %ymm0
	vmovups	2080(%r14,%rsi), %ymm1
	vmovups	2112(%r14,%rsi), %ymm2
	vmovups	2144(%r14,%rsi), %ymm3
	vmovups	%ymm0, 2048(%r15,%rsi)
	vmovups	%ymm1, 2080(%r15,%rsi)
	vmovups	%ymm2, 2112(%r15,%rsi)
	vmovups	%ymm3, 2144(%r15,%rsi)
	vmovups	2176(%r14,%rsi), %ymm0
	vmovups	2208(%r14,%rsi), %ymm1
	vmovups	2240(%r14,%rsi), %ymm2
	vmovups	2272(%r14,%rsi), %ymm3
	vmovups	%ymm0, 2176(%r15,%rsi)
	vmovups	%ymm1, 2208(%r15,%rsi)
	vmovups	%ymm2, 2240(%r15,%rsi)
	vmovups	%ymm3, 2272(%r15,%rsi)
	vmovups	2304(%r14,%rsi), %ymm0
	vmovups	2336(%r14,%rsi), %ymm1
	vmovups	2368(%r14,%rsi), %ymm2
	vmovups	2400(%r14,%rsi), %ymm3
	vmovups	%ymm0, 2304(%r15,%rsi)
	vmovups	%ymm1, 2336(%r15,%rsi)
	vmovups	%ymm2, 2368(%r15,%rsi)
	vmovups	%ymm3, 2400(%r15,%rsi)
	vmovups	2432(%r14,%rsi), %ymm0
	vmovups	2464(%r14,%rsi), %ymm1
	vmovups	2496(%r14,%rsi), %ymm2
	vmovups	2528(%r14,%rsi), %ymm3
	vmovups	%ymm0, 2432(%r15,%rsi)
	vmovups	%ymm1, 2464(%r15,%rsi)
	vmovups	%ymm2, 2496(%r15,%rsi)
	vmovups	%ymm3, 2528(%r15,%rsi)
	vmovups	2560(%r14,%rsi), %ymm0
	vmovups	2592(%r14,%rsi), %ymm1
	vmovups	2624(%r14,%rsi), %ymm2
	vmovups	2656(%r14,%rsi), %ymm3
	vmovups	%ymm0, 2560(%r15,%rsi)
	vmovups	%ymm1, 2592(%r15,%rsi)
	vmovups	%ymm2, 2624(%r15,%rsi)
	vmovups	%ymm3, 2656(%r15,%rsi)
	vmovups	2688(%r14,%rsi), %ymm0
	vmovups	2720(%r14,%rsi), %ymm1
	vmovups	2752(%r14,%rsi), %ymm2
	vmovups	2784(%r14,%rsi), %ymm3
	vmovups	%ymm0, 2688(%r15,%rsi)
	vmovups	%ymm1, 2720(%r15,%rsi)
	vmovups	%ymm2, 2752(%r15,%rsi)
	vmovups	%ymm3, 2784(%r15,%rsi)
	vmovups	2816(%r14,%rsi), %ymm0
	vmovups	2848(%r14,%rsi), %ymm1
	vmovups	2880(%r14,%rsi), %ymm2
	vmovups	2912(%r14,%rsi), %ymm3
	vmovups	%ymm0, 2816(%r15,%rsi)
	vmovups	%ymm1, 2848(%r15,%rsi)
	vmovups	%ymm2, 2880(%r15,%rsi)
	vmovups	%ymm3, 2912(%r15,%rsi)
	vmovups	2944(%r14,%rsi), %ymm0
	vmovups	2976(%r14,%rsi), %ymm1
	vmovups	3008(%r14,%rsi), %ymm2
	vmovups	3040(%r14,%rsi), %ymm3
	vmovups	%ymm0, 2944(%r15,%rsi)
	vmovups	%ymm1, 2976(%r15,%rsi)
	vmovups	%ymm2, 3008(%r15,%rsi)
	vmovups	%ymm3, 3040(%r15,%rsi)
	vmovdqu	3072(%r14,%rsi), %ymm0
	vmovdqu	3104(%r14,%rsi), %ymm1
	vmovdqu	3136(%r14,%rsi), %ymm2
	vmovdqu	3168(%r14,%rsi), %ymm3
	vmovdqu	%ymm0, 3072(%r15,%rsi)
	vmovdqu	%ymm1, 3104(%r15,%rsi)
	vmovdqu	%ymm2, 3136(%r15,%rsi)
	vmovdqu	%ymm3, 3168(%r15,%rsi)
.LBB0_26:                               #   in Loop: Header=BB0_22 Depth=1
	incq	%rdx
	addq	$3200, %rax                     # imm = 0xC80
	addq	$3200, %rcx                     # imm = 0xC80
	cmpq	$400, %rdx                      # imm = 0x190
	je	.LBB0_27
.LBB0_22:                               # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_25 Depth 2
	imulq	$3200, %rdx, %rsi               # imm = 0xC80
	leaq	(%r14,%rsi), %rdi
	addq	$3200, %rdi                     # imm = 0xC80
	leaq	(%r15,%rsi), %rbp
	cmpq	%rdi, %rbp
	jae	.LBB0_62
# %bb.23:                               #   in Loop: Header=BB0_22 Depth=1
	leaq	(%r14,%rsi), %rdi
	leaq	(%r15,%rsi), %rbp
	addq	$3200, %rbp                     # imm = 0xC80
	cmpq	%rbp, %rdi
	jae	.LBB0_62
# %bb.24:                               #   in Loop: Header=BB0_22 Depth=1
	xorl	%esi, %esi
	.p2align	4, 0x90
.LBB0_25:                               #   Parent Loop BB0_22 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	vmovsd	-56(%rax,%rsi,8), %xmm0         # xmm0 = mem[0],zero
	vmovsd	%xmm0, -56(%rcx,%rsi,8)
	vmovsd	-48(%rax,%rsi,8), %xmm0         # xmm0 = mem[0],zero
	vmovsd	%xmm0, -48(%rcx,%rsi,8)
	vmovsd	-40(%rax,%rsi,8), %xmm0         # xmm0 = mem[0],zero
	vmovsd	%xmm0, -40(%rcx,%rsi,8)
	vmovsd	-32(%rax,%rsi,8), %xmm0         # xmm0 = mem[0],zero
	vmovsd	%xmm0, -32(%rcx,%rsi,8)
	vmovsd	-24(%rax,%rsi,8), %xmm0         # xmm0 = mem[0],zero
	vmovsd	%xmm0, -24(%rcx,%rsi,8)
	vmovsd	-16(%rax,%rsi,8), %xmm0         # xmm0 = mem[0],zero
	vmovsd	%xmm0, -16(%rcx,%rsi,8)
	vmovsd	-8(%rax,%rsi,8), %xmm0          # xmm0 = mem[0],zero
	vmovsd	%xmm0, -8(%rcx,%rsi,8)
	vmovq	(%rax,%rsi,8), %xmm0            # xmm0 = mem[0],zero
	vmovq	%xmm0, (%rcx,%rsi,8)
	addq	$8, %rsi
	cmpq	$400, %rsi                      # imm = 0x190
	jne	.LBB0_25
	jmp	.LBB0_26
.LBB0_27:
	movq	%r14, %rdi
	vzeroupper
	callq	free@PLT
	xorl	%r14d, %r14d
	xorl	%eax, %eax
	callq	polybench_timer_start@PLT
	leaq	24(%r15), %r12
	vpxor	%xmm2, %xmm2, %xmm2
	movq	%r15, %r13
	movq	%r12, 16(%rsp)                  # 8-byte Spill
	jmp	.LBB0_28
	.p2align	4, 0x90
.LBB0_50:                               #   in Loop: Header=BB0_28 Depth=1
	callq	sqrt@PLT
	vxorpd	%xmm2, %xmm2, %xmm2
.LBB0_51:                               #   in Loop: Header=BB0_28 Depth=1
	leaq	(%rbx,%r14,8), %rax
	vmovsd	%xmm0, (%rax)
	incq	%r14
	addq	$3200, %r12                     # imm = 0xC80
	addq	$3200, %r13                     # imm = 0xC80
	cmpq	$400, %r14                      # imm = 0x190
	je	.LBB0_52
.LBB0_28:                               # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_30 Depth 2
                                        #       Child Loop BB0_38 Depth 3
                                        #       Child Loop BB0_41 Depth 3
                                        #     Child Loop BB0_44 Depth 2
                                        #     Child Loop BB0_47 Depth 2
	movq	%r14, %rax
	subq	$1, %rax
	jae	.LBB0_29
# %bb.32:                               #   in Loop: Header=BB0_28 Depth=1
	vmovsd	(%r15), %xmm0                   # xmm0 = mem[0],zero
	jmp	.LBB0_48
	.p2align	4, 0x90
.LBB0_29:                               #   in Loop: Header=BB0_28 Depth=1
	movq	%rax, 8(%rsp)                   # 8-byte Spill
	movl	%r14d, %r10d
	andl	$3, %r10d
	movq	%r14, %r9
	andq	$-4, %r9
	imulq	$3200, %r14, %r11               # imm = 0xC80
	addq	%r15, %r11
	movq	%r15, %rdi
	movq	16(%rsp), %rdx                  # 8-byte Reload
	xorl	%esi, %esi
	jmp	.LBB0_30
	.p2align	4, 0x90
.LBB0_31:                               #   in Loop: Header=BB0_30 Depth=2
	vmovsd	(%r11), %xmm0                   # xmm0 = mem[0],zero
.LBB0_42:                               #   in Loop: Header=BB0_30 Depth=2
	imulq	$3200, %rsi, %rax               # imm = 0xC80
	addq	%r15, %rax
	vdivsd	(%rax,%rsi,8), %xmm0, %xmm0
	vmovsd	%xmm0, (%r11,%rsi,8)
	incq	%rsi
	addq	$3200, %rdx                     # imm = 0xC80
	addq	$3200, %rdi                     # imm = 0xC80
	cmpq	%r14, %rsi
	je	.LBB0_33
.LBB0_30:                               #   Parent Loop BB0_28 Depth=1
                                        # =>  This Loop Header: Depth=2
                                        #       Child Loop BB0_38 Depth 3
                                        #       Child Loop BB0_41 Depth 3
	testq	%rsi, %rsi
	je	.LBB0_31
# %bb.35:                               #   in Loop: Header=BB0_30 Depth=2
	leaq	-1(%rsi), %rax
	leaq	(%r11,%rsi,8), %rcx
	vmovsd	(%r11,%rsi,8), %xmm0            # xmm0 = mem[0],zero
	cmpq	$3, %rax
	jae	.LBB0_37
# %bb.36:                               #   in Loop: Header=BB0_30 Depth=2
	xorl	%eax, %eax
	jmp	.LBB0_39
	.p2align	4, 0x90
.LBB0_37:                               #   in Loop: Header=BB0_30 Depth=2
	movq	%rsi, %rbx
	andq	$-4, %rbx
	xorl	%eax, %eax
	.p2align	4, 0x90
.LBB0_38:                               #   Parent Loop BB0_28 Depth=1
                                        #     Parent Loop BB0_30 Depth=2
                                        # =>    This Inner Loop Header: Depth=3
	vmovsd	-24(%r12,%rax,8), %xmm1         # xmm1 = mem[0],zero
	vfnmadd132sd	-24(%rdx,%rax,8), %xmm0, %xmm1 # xmm1 = -(xmm1 * mem) + xmm0
	vmovsd	%xmm1, (%rcx)
	vmovsd	-16(%r12,%rax,8), %xmm0         # xmm0 = mem[0],zero
	vfnmadd132sd	-16(%rdx,%rax,8), %xmm1, %xmm0 # xmm0 = -(xmm0 * mem) + xmm1
	vmovsd	%xmm0, (%rcx)
	vmovsd	-8(%r12,%rax,8), %xmm1          # xmm1 = mem[0],zero
	vfnmadd132sd	-8(%rdx,%rax,8), %xmm0, %xmm1 # xmm1 = -(xmm1 * mem) + xmm0
	vmovsd	%xmm1, (%rcx)
	vmovsd	(%r12,%rax,8), %xmm0            # xmm0 = mem[0],zero
	vfnmadd132sd	(%rdx,%rax,8), %xmm1, %xmm0 # xmm0 = -(xmm0 * mem) + xmm1
	vmovsd	%xmm0, (%rcx)
	addq	$4, %rax
	cmpq	%rax, %rbx
	jne	.LBB0_38
.LBB0_39:                               #   in Loop: Header=BB0_30 Depth=2
	testb	$3, %sil
	je	.LBB0_42
# %bb.40:                               #   in Loop: Header=BB0_30 Depth=2
	movl	%esi, %ebp
	andl	$3, %ebp
	leaq	(%rdi,%rax,8), %rbx
	leaq	(,%rax,8), %rax
	addq	%r13, %rax
	xorl	%r8d, %r8d
	.p2align	4, 0x90
.LBB0_41:                               #   Parent Loop BB0_28 Depth=1
                                        #     Parent Loop BB0_30 Depth=2
                                        # =>    This Inner Loop Header: Depth=3
	vmovsd	(%rax,%r8,8), %xmm1             # xmm1 = mem[0],zero
	vfnmadd231sd	(%rbx,%r8,8), %xmm1, %xmm0 # xmm0 = -(xmm1 * mem) + xmm0
	vmovsd	%xmm0, (%rcx)
	incq	%r8
	cmpq	%r8, %rbp
	jne	.LBB0_41
	jmp	.LBB0_42
	.p2align	4, 0x90
.LBB0_33:                               #   in Loop: Header=BB0_28 Depth=1
	leaq	(%r11,%r14,8), %rcx
	vmovsd	(%r11,%r14,8), %xmm0            # xmm0 = mem[0],zero
	cmpq	$3, 8(%rsp)                     # 8-byte Folded Reload
	jae	.LBB0_43
# %bb.34:                               #   in Loop: Header=BB0_28 Depth=1
	xorl	%eax, %eax
	jmp	.LBB0_45
	.p2align	4, 0x90
.LBB0_43:                               #   in Loop: Header=BB0_28 Depth=1
	xorl	%eax, %eax
	.p2align	4, 0x90
.LBB0_44:                               #   Parent Loop BB0_28 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	vmovsd	-24(%r12,%rax,8), %xmm1         # xmm1 = mem[0],zero
	vfnmadd213sd	%xmm0, %xmm1, %xmm1     # xmm1 = -(xmm1 * xmm1) + xmm0
	vmovsd	%xmm1, (%rcx)
	vmovsd	-16(%r12,%rax,8), %xmm0         # xmm0 = mem[0],zero
	vfnmadd213sd	%xmm1, %xmm0, %xmm0     # xmm0 = -(xmm0 * xmm0) + xmm1
	vmovsd	%xmm0, (%rcx)
	vmovsd	-8(%r12,%rax,8), %xmm1          # xmm1 = mem[0],zero
	vfnmadd213sd	%xmm0, %xmm1, %xmm1     # xmm1 = -(xmm1 * xmm1) + xmm0
	vmovsd	%xmm1, (%rcx)
	vmovsd	(%r12,%rax,8), %xmm0            # xmm0 = mem[0],zero
	vfnmadd213sd	%xmm1, %xmm0, %xmm0     # xmm0 = -(xmm0 * xmm0) + xmm1
	vmovsd	%xmm0, (%rcx)
	addq	$4, %rax
	cmpq	%rax, %r9
	jne	.LBB0_44
.LBB0_45:                               #   in Loop: Header=BB0_28 Depth=1
	testb	$3, %r14b
	je	.LBB0_48
# %bb.46:                               #   in Loop: Header=BB0_28 Depth=1
	leaq	(,%rax,8), %rax
	addq	%r13, %rax
	xorl	%edx, %edx
	.p2align	4, 0x90
.LBB0_47:                               #   Parent Loop BB0_28 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	vmovsd	(%rax,%rdx,8), %xmm1            # xmm1 = mem[0],zero
	vfnmadd231sd	%xmm1, %xmm1, %xmm0     # xmm0 = -(xmm1 * xmm1) + xmm0
	vmovsd	%xmm0, (%rcx)
	incq	%rdx
	cmpq	%rdx, %r10
	jne	.LBB0_47
.LBB0_48:                               #   in Loop: Header=BB0_28 Depth=1
	imulq	$3200, %r14, %rbx               # imm = 0xC80
	addq	%r15, %rbx
	vucomisd	%xmm2, %xmm0
	jb	.LBB0_50
# %bb.49:                               #   in Loop: Header=BB0_28 Depth=1
	vsqrtsd	%xmm0, %xmm0, %xmm0
	jmp	.LBB0_51
.LBB0_52:
	xorl	%eax, %eax
	callq	polybench_timer_stop@PLT
	xorl	%eax, %eax
	callq	polybench_timer_print@PLT
	cmpl	$43, 36(%rsp)                   # 4-byte Folded Reload
	jl	.LBB0_61
# %bb.53:
	movq	40(%rsp), %rax                  # 8-byte Reload
	movq	(%rax), %rax
	cmpb	$0, (%rax)
	je	.LBB0_54
.LBB0_61:
	movq	%r15, %rdi
	callq	free@PLT
	xorl	%eax, %eax
	addq	$168, %rsp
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
.LBB0_54:
	.cfi_def_cfa_offset 224
	movq	stderr@GOTPCREL(%rip), %rbx
	movq	(%rbx), %rcx
	leaq	.L.str.1(%rip), %rdi
	movl	$1, %ebp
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
	movq	%r15, %r14
	xorl	%eax, %eax
	.p2align	4, 0x90
.LBB0_55:                               # =>This Loop Header: Depth=1
                                        #     Child Loop BB0_56 Depth 2
	movq	%rax, 16(%rsp)                  # 8-byte Spill
	movq	%rbx, 8(%rsp)                   # 8-byte Spill
                                        # kill: def $ebx killed $ebx killed $rbx
	xorl	%r12d, %r12d
.LBB0_56:                               #   Parent Loop BB0_55 Depth=1
                                        # =>  This Inner Loop Header: Depth=2
	movl	%ebx, %eax
	movl	$3435973837, %ecx               # imm = 0xCCCCCCCD
	imulq	%rcx, %rax
	shrq	$36, %rax
	leal	(%rax,%rax,4), %eax
	leal	(%r13,%rax,4), %eax
	cmpl	%r12d, %eax
	jne	.LBB0_58
# %bb.57:                               #   in Loop: Header=BB0_56 Depth=2
	movq	stderr@GOTPCREL(%rip), %rax
	movq	(%rax), %rsi
	movl	$10, %edi
	callq	fputc@PLT
.LBB0_58:                               #   in Loop: Header=BB0_56 Depth=2
	movq	stderr@GOTPCREL(%rip), %rax
	movq	(%rax), %rdi
	vmovq	(%r14,%r12,8), %xmm0            # xmm0 = mem[0],zero
	leaq	.L.str.5(%rip), %rsi
	movb	$1, %al
	callq	fprintf@PLT
	incq	%r12
	incl	%ebx
	cmpq	%r12, %rbp
	jne	.LBB0_56
# %bb.59:                               #   in Loop: Header=BB0_55 Depth=1
	movq	16(%rsp), %rax                  # 8-byte Reload
	incq	%rax
	incq	%rbp
	addq	$3200, %r14                     # imm = 0xC80
	addl	$-400, %r13d                    # imm = 0xFE70
	movq	8(%rsp), %rbx                   # 8-byte Reload
	addl	$400, %ebx                      # imm = 0x190
	cmpq	$400, %rax                      # imm = 0x190
	jne	.LBB0_55
# %bb.60:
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
	jmp	.LBB0_61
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
