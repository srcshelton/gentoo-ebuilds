# Copyright 2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

# See https://github.com/ggml-org/ggml/blob/v1.1.1/src/ggml-hip/CMakeLists.txt#L46-L56
ROCM_VERSION="7.2"
# See https://github.com/ggml-org/ggml/blob/v1.1.1/src/ggml-cpu/CMakeLists.txt#L651-L665
KLEIDIAI_COMMIT_TAG="v1.32.0"

inherit cmake cuda flag-o-matic rocm toolchain-funcs

DESCRIPTION="Tensor library for machine learning"
HOMEPAGE="https://ggml.ai/"
SRC_URI="https://github.com/ggml-org/${PN}/archive/refs/tags/v${PV}.tar.gz -> ${P}.tar.gz
	arm64? ( https://github.com/ARM-software/kleidiai/releases/download/${KLEIDIAI_COMMIT_TAG}/kleidiai-${KLEIDIAI_COMMIT_TAG}-src.tar.gz )"

LICENSE="MIT"
SLOT="0/1"
KEYWORDS="~amd64 ~arm64 ~riscv"

ARM_CPU_FLAGS=(
	v8
	#v9  # USE-flag missing
	asimddp
	asimdhp  # USE-flag missing, also 'fphp'
	sve
	i8mm #svei8mm  # svei8mm USE-flag missing
	sve2
	#sme  # USE-flag missing
)
RISCV_CPU_FLAGS=(
	rvv
)
X86_CPU_FLAGS=(
	amx_bf16
	amx_int8
	amx_tile
	avx
	avx2
	avx512bw
	avx512cd
	avx512dq
	avx512f
	avx512vbmi
	avx512vl
	avx512_bf16
	avx512_vnni
	avx_vnni
	bmi2
	f16c
	fma3
	sse4_2
)
CPU_FLAGS=(
	"${ARM_CPU_FLAGS[@]/#/cpu_flags_arm_}"
	"${RISCV_CPU_FLAGS[@]/#/cpu_flags_riscv_}"
	"${X86_CPU_FLAGS[@]/#/cpu_flags_x86_}"
)
IUSE="${CPU_FLAGS[*]} blas cpudetection cuda +dl flexiblas icd-amdgpu-pro icd-amdvlk +icd-mesa icd-nvidia lto mkl native openmp rocm test +tools vulkan"
REQUIRED_USE="
	?? ( native cpudetection )
	cpudetection? (
		|| ( amd64 arm64 )
		dl
	)
	flexiblas? ( blas )
	icd-nvidia? ( amd64 arm64 )
	icd-amdgpu-pro? ( amd64 )
	mkl? ( amd64 blas )
	native? ( || ( amd64 arm64 ) )
	!native? ( dl )
	rocm? ( ${ROCM_REQUIRED_USE} )
"
RESTRICT="!test? ( test )"

# Should be >=sci-libs/hipBLAS-${ROCM_VERSION}[${ROCM_USEDEP}]
# But pkgcheck can't elaborate that
RDEPEND="
	blas? (
		!mkl? (
			virtual/blas
			virtual/cblas
		)
		mkl? ( sci-libs/mkl )
	)
	cuda? (
		dev-util/nvidia-cuda-toolkit:=
	)
	vulkan? (
		media-libs/vulkan-loader
		icd-mesa? ( media-libs/mesa[vulkan] )
		icd-nvidia? ( x11-drivers/nvidia-drivers )
		icd-amdgpu-pro? ( media-libs/amdgpu-pro-vulkan[video_cards_amdgpu] )
		icd-amdvlk? ( media-libs/amdvlk )
		tools? ( dev-util/vulkan-tools )
	)
	rocm? (
		>=dev-util/hip-${ROCM_VERSION}
		>=sci-libs/hipBLAS-${ROCM_VERSION}
	)
"
DEPEND="${RDEPEND}
	vulkan? (
		dev-util/vulkan-headers
		dev-util/spirv-headers
	)
"
BDEPEND="vulkan? ( media-libs/shaderc )"

PATCHES=(
	"${FILESDIR}/${PN}-1.0.0-cpu-variant-filter.patch"
)

pkg_pretend() {
	[[ ${MERGE_TYPE} != binary ]] && use openmp && tc-check-openmp
}

pkg_setup() {
	[[ ${MERGE_TYPE} != binary ]] && use openmp && tc-check-openmp
}

src_prepare() {
	# See https://github.com/ggerganov/llama.cpp/pull/7154#issuecomment-2144542197
	#
	# N.B. -mdaz-ftz is x86-specific...
	#
	filter-flags -ffast-math -ffinite-math-only -fno-math-errno
	replace-flags -Ofast -O3
	append-flags -fno-fast-math -fno-finite-math-only -fmath-errno
	if use amd64; then
		append-flags -mdaz-ftz
	fi

	if ! use native; then
		# Multi-variant builds must not inherit host-specific ISA flags in
		# ggml-base, the dispatcher, the Vulkan backend or CPU feature
		# detection objects.
		# Preserve ABI, hardening, -O, LTO and security flags
		# (including -mabi=*).
		filter-flags '-march=*' '-mcpu=*' '-mtune=*'

		if use amd64; then
			filter-flags '-msse*' '-mno-sse*' '-mavx*' '-mno-avx*' \
				'-mfma*' '-mno-fma*' '-mf16c' '-mno-f16c' \
				'-mbmi*' '-mno-bmi*' '-mamx*' '-mno-amx*' \
				'-mxsave*' '-mno-xsave*' '-mprefer-vector-width=*' \
				'-mpopcnt' '-mno-popcnt' '-mlzcnt' '-mno-lzcnt' \
				'-mmmx' '-mno-mmx' '-m3dnow*' '-mno-3dnow*' \
				'-maes' '-mno-aes' '-mpclmul*' '-mno-pclmul*' \
				'-msha' '-mno-sha' '-mrdrnd' '-mno-rdrnd' \
				'-mrdseed' '-mno-rdseed'
			append-flags -march=x86-64
		elif use arm64; then
			filter-flags '-msve-vector-bits=*'
			append-flags -march=armv8-a
		elif use riscv; then
			filter-flags '-mrvv-vector-bits=*'
			# ggml's riscv64_* variants use LP64D and rv64gc as their baseline.
			# Do not strip -mabi=lp64d or alignment/security flags.
			append-flags -march=rv64gc
		fi
	fi

	cmake_src_prepare

	if use cuda; then
		cuda_src_prepare
		filter-lto #bug 983121
	fi

}

ggml_has_cpu_flags() {
	local arch="${1:-}" flag=''
	shift || :

	for flag in "${@:-}"; do
		use "cpu_flags_${arch}_${flag}" || return 1
	done

	return 0
}

ggml_add_variant_if() {
	#inherit cpu_variants=()
	local variant="${1:-}" arch="${2:-}"
	shift 2 || :

	if ggml_has_cpu_flags "${arch}" "$@"; then
		cpu_variants+=( "${variant}" )
	fi

	return 0
}

src_configure() {
	local -a cpu_variants=() mycmakeargs=()
	local base='' cpu_arch='' selected='' variants=''

	mycmakeargs=(
		-DBUILD_SHARED_LIBS=ON
		-DGGML_BACKEND_DL=$(usex dl)

		-DGGML_NATIVE=OFF
		-DGGML_CPU_ALL_VARIANTS=$(usex native 'OFF' 'ON')

		-DGGML_BLAS=$(usex blas)
		-DGGML_CUDA=$(usex cuda)
		-DGGML_HIP=$(usex rocm)
		-DGGML_HIP_MMQ_MFMA=OFF
		-DGGML_HRX=OFF
		-DGGML_OPENMP=$(usex openmp)
		-DGGML_VULKAN=$(usex vulkan)

		# Windows-only
		-DGGML_OPENCL_ADRENO_BIN_KERNELS_FETCH=OFF
		-DGGML_OPENMP_FETCH=OFF

		-DGGML_BUILD_EXAMPLES=OFF
		-DGGML_BUILD_TESTS=$(usex test)
	)

	if use dl; then
		mycmakeargs+=(
			-DGGML_BACKEND_DIR="${EPREFIX}/usr/$(get_libdir)/ggml"
			-DCMAKE_MODULE_LINKER_FLAGS="${LDFLAGS} -Wl,-z,defs"
		)
	else
		mycmakeargs+=(
			-DCMAKE_SHARED_LINKER_FLAGS="${LDFLAGS} -Wl,-z,defs"
		)
	fi

	if use arm64; then
		mycmakeargs+=(
			-DGGML_CPU_KLEIDIAI=ON
			-Wno-dev  # GGML_CPU_KLEIDIAI causes developer-only warnings
			-DFETCHCONTENT_SOURCE_DIR_KLEIDIAI="${WORKDIR}/kleidiai-${KLEIDIAI_COMMIT_TAG}"
			-DFETCHCONTENT_FULLY_DISCONNECTED=ON
		)
		if ! use cpudetection; then
			cpu_variants=( armv8.0_1 )
			ggml_add_variant_if armv8.2_1 arm asimddp
			ggml_add_variant_if armv8.2_2 arm asimddp asimdhp
			ggml_add_variant_if armv8.2_3 arm asimddp asimdhp sve
			ggml_add_variant_if armv8.6_1 arm asimddp asimdhp sve i8mm
			ggml_add_variant_if armv8.6_2 arm asimddp asimdhp sve i8mm sve2
			# armv9.2_1/armv9.2_2 requires an 'sme' USE flag
			#ggml_add_variant_if armv9.2_1 arm asimddp asimdhp sve i8mm sme
			#ggml_add_variant_if armv9.2_2 arm asimddp asimdhp sve i8mm sve2 sme
		fi
		if use native; then
			selected=${cpu_variants[${#cpu_variants[@]}-1]}
			case "${selected:-}" in
				armv8.0_1) cpu_arch='armv8-a' ;;
				armv8.2_1) cpu_arch='armv8.2-a+dotprod' ;;
				armv8.2_2) cpu_arch='armv8.2-a+dotprod+fp16' ;;
				armv8.2_3) cpu_arch='armv8.2-a+dotprod+fp16+sve' ;;
				armv8.6_1) cpu_arch='armv8.6-a+dotprod+fp16+sve+i8mm' ;;
				armv8.6_2) cpu_arch='armv8.6-a+dotprod+fp16+sve+i8mm+sve2' ;;
				armv9.2_[12]) cpu_arch='armv9.2-a+sme' ;;
				*)
					die "Unrecognised ARM backend '${selected}'" ;;
			esac
			unset selected
			mycmakeargs+=( "-DGGML_CPU_ARM_ARCH=${cpu_arch}" )
			unset cpu_arch
		fi
	elif use amd64; then
		if ! use cpudetection; then
			cpu_variants=( x64 )
			ggml_add_variant_if sse42			x86 sse4_2
			ggml_add_variant_if sandybridge		x86 sse4_2 avx
			ggml_add_variant_if ivybridge		x86 sse4_2 avx f16c
			ggml_add_variant_if piledriver		x86 sse4_2 avx f16c fma3
			base='x86 sse4_2 avx f16c fma3 avx2 bmi2'
			ggml_add_variant_if haswell			${base}
			ggml_add_variant_if alderlake		${base} avx_vnni
			# GGML_AVX512 implies F, CD, VL, DQ and BW, not merely AVX512F.
			base="${base} avx512f avx512cd avx512vl avx512dq avx512bw"
			ggml_add_variant_if skylakex		${base}
			ggml_add_variant_if cannonlake		${base} avx512vbmi
			ggml_add_variant_if cascadelake		${base} avx512_vnni
			ggml_add_variant_if icelake			${base} avx512vbmi avx512_vnni
			ggml_add_variant_if cooperlake		${base} avx512_vnni avx512_bf16
			base="${base} avx512vbmi avx512_vnni avx512_bf16"
			ggml_add_variant_if zen4			${base}
			ggml_add_variant_if sapphirerapids	${base} amx_tile amx_int8
			unset base
		fi
		if use native; then
			mycmakeargs+=(
				-DGGML_SSE42=$(usex cpu_flags_x86_sse4_2)
				-DGGML_AVX=$(usex cpu_flags_x86_avx)
				-DGGML_AVX2=$(usex cpu_flags_x86_avx2)
				-DGGML_AVX_VNNI=$(usex cpu_flags_x86_avx_vnni)
				-DGGML_F16C=$(usex cpu_flags_x86_f16c)
				-DGGML_FMA=$(usex cpu_flags_x86_fma3)
				-DGGML_BMI2=$(usex cpu_flags_x86_bmi2)
			)
			if ! ggml_has_cpu_flags x86 avx512f avx512cd avx512vl avx512dq \
					avx512bw
			then
				mycmakeargs+=( -DGGML_AVX512=OFF )
			else
				mycmakeargs+=(
					-DGGML_AVX512=ON
					-DGGML_AVX512_VBMI=$(usex cpu_flags_x86_avx512vbmi)
					-DGGML_AVX512_VNNI=$(usex cpu_flags_x86_avx512_vnni)
					-DGGML_AVX512_BF16=$(usex cpu_flags_x86_avx512_bf16)
					-DGGML_AMX_TILE=$(usex cpu_flags_x86_amx_tile)
					-DGGML_AMX_INT8=$(usex cpu_flags_x86_amx_int8)
					-DGGML_AMX_BF16=$(usex cpu_flags_x86_amx_bf16)
				)
			fi
		fi
	elif use riscv; then
		# There is currently no Gentoo CPU_FLAGS_RISCV USE_EXPAND variable.
		if use !cpudetection && use !native; then
			cpu_variants=( riscv64_0 )
			use cpu_flags_riscv_rvv && cpu_variants+=( riscv64_v )
		fi
		if use native; then
			mycmakeargs+=(
				-DGGML_RVV=$(usex cpu_flags_riscv_rvv)
				-DGGML_RV_ZFH=OFF
				-DGGML_RV_ZVFH=OFF
				-DGGML_RV_ZVFBFWMA=OFF
				-DGGML_RV_ZICBOP=OFF
				-DGGML_RV_ZIHINTPAUSE=OFF
				-DGGML_XTHEADVECTOR=OFF
			)
		fi
	fi

	if use !cpudetection && use !native; then
		# CMake treats semicolon-separated values as a list.
		variants="$( IFS=';' ; echo "${cpu_variants[*]}" )"
		mycmakeargs+=( "-DGGML_CPU_VARIANTS=${variants}" )
		einfo "ggml CPU variant whitelist: ${variants}"
		unset variants
	fi

	if use blas; then
		# Gentoo bug #974422: the auxiliary BLAS/LAPACK wrapper
		# can produce null indirect-call targets with -fno-plt.
		filter-flags -fno-plt
		append-flags -fplt
		mycmakeargs+=(
			-DBLA_PREFER_PKGCONFIG=ON
			-DBLA_PKGCONFIG_BLAS=cblas
		)
		if use mkl; then
			mycmakeargs+=( -DGGML_BLAS_VENDOR="Intel10_64_dyn" )
		elif use flexiblas; then
			mycmakeargs+=( -DGGML_BLAS_VENDOR="FlexiBLAS" )
		else
			mycmakeargs+=( -DGGML_BLAS_VENDOR="Generic" )
		fi
	fi

	if use cuda; then
		cuda_add_sandbox -w
		addpredict "/dev/char/"
		cuda_sanitize
		# Existing CUDA/LTO workaround (bug 983121).
		if use lto; then
			ewarn "USE='lto' disabled for ${P} when USE='cuda'"
		fi
		filter-lto
		mycmakeargs+=(
			-DCMAKE_CUDA_FLAGS="${NVCCFLAGS}"
			-DGGML_LTO=OFF
		)
	elif use lto; then
		mycmakeargs+=(
			-DGGML_LTO=$(usex lto)
		)
	fi

	if ! has_version dev-util/ccache; then
		mycmakeargs+=( -DGGML_CCACHE=OFF )
	fi

	cmake_src_configure
}
