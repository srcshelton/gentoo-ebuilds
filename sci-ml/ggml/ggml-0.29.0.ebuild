# Copyright 2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

ROCM_VERSION="7.2"
KLEIDIAI_COMMIT_TAG="v1.32.0"

inherit cmake cuda flag-o-matic rocm toolchain-funcs

DESCRIPTION="Tensor library for machine learning"
HOMEPAGE="https://ggml.ai/"
SRC_URI="https://github.com/ggml-org/${PN}/archive/refs/tags/v${PV}.tar.gz -> ${P}.tar.gz
	arm64? ( https://github.com/ARM-software/kleidiai/releases/download/${KLEIDIAI_COMMIT_TAG}/kleidiai-${KLEIDIAI_COMMIT_TAG}-src.tar.gz )"

LICENSE="MIT"
SLOT="0/${PV}"
KEYWORDS="~amd64 ~arm64 ~riscv"

ARM_CPU_FLAGS=(
	v8
	v9  # USE-flag missing
	asimddp
	fphp asimdhp  # USE-flag missing
	sve
	i8mm svei8mm  # svei8mm USE-flag missing
	sve2
	sme  # USE-flag missing
)
X86_CPU_FLAGS=(
	amx_bf16
	amx_int8
	amx_tile
	avx
	avx_vnni
	avx2
	avx512_bf16
	avx512bw
	avx512f
	avx512vbmi
	avx512_vnni
	bmi2
	fma3
	f16c
	sse4_2
)
CPU_FLAGS=(
	"${X86_CPU_FLAGS[@]/#/cpu_flags_x86_}"
	"${ARM_CPU_FLAGS[@]/#/cpu_flags_arm_}"
)
IUSE="${CPU_FLAGS[*]} blas cuda dl flexiblas lto minimal mkl cpudetection openmp rocm test +tools vulkan"
REQUIRED_USE="
	?? ( minimal cpudetection )
	flexiblas? ( blas )
	minimal? ( || ( amd64 arm64 ) )
	mkl? ( amd64 )
	mkl? ( blas )
	cpudetection? ( || ( amd64 arm64 ) )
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
		media-libs/mesa[vulkan]
		media-libs/vulkan-loader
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

	cmake_src_prepare

	if use cuda; then
		cuda_src_prepare
		filter-lto #bug 983121
	fi

}

src_configure() {
	local -A keep_backends=()
	local -a archs=() mycmakeargs=()
	local arch='' backend=''

	mycmakeargs=(
		-DGGML_BUILD_EXAMPLES=OFF
		#-DGGML_NATIVE=OFF
		-DGGML_HIP_MMQ_MFMA=OFF

		# CPU Flags
		-DGGML_AMX_BF16=$(usex cpu_flags_x86_amx_bf16)
		-DGGML_AMX_INT8=$(usex cpu_flags_x86_amx_int8)
		-DGGML_AMX_TILE=$(usex cpu_flags_x86_amx_tile)
		-DGGML_AVX=$(usex cpu_flags_x86_avx)
		-DGGML_AVX_VNNI=$(usex cpu_flags_x86_avx_vnni)
		-DGGML_AVX2=$(usex cpu_flags_x86_avx2)
		-DGGML_AVX512_BF16=$(usex cpu_flags_x86_avx512_bf16)
		-DGGML_AVX512_VBMI=$(usex cpu_flags_x86_avx512vbmi)
		-DGGML_AVX512_VNNI=$(usex cpu_flags_x86_avx512_vnni)
		-DGGML_BMI2=$(usex cpu_flags_x86_bmi2)
		-DGGML_FMA=$(usex cpu_flags_x86_fma3)
		-DGGML_F16C=$(usex cpu_flags_x86_f16c)
		-DGGML_SSE42=$(usex cpu_flags_x86_sse4_2)

		-DGGML_CUDA=$(usex cuda)
		-DGGML_OPENMP=$(usex openmp)
		-DGGML_HIP=$(usex rocm)
		-DGGML_VULKAN=$(usex vulkan)

		-DGGML_BUILD_TESTS=$(usex test)
	)

	if use dl; then
		mycmakeargs+=(
			-DGGML_BACKEND_DL=ON
			-DBUILD_SHARED_LIBS=ON
			-DGGML_BACKEND_DIR="${EPREFIX}/usr/$(get_libdir)/ggml"
			-DCMAKE_MODULE_LINKER_FLAGS="${LDFLAGS} -Wl,-z,defs"
		)
	else
		mycmakeargs+=(
			-DGGML_BACKEND_DL=OFF
			-DCMAKE_SHARED_LINKER_FLAGS="${LDFLAGS} -Wl,-z,defs"
		)
	fi

	# Enable AVX512 if ANY of the avx512 flags are present
	if use cpu_flags_x86_avx512f || use cpu_flags_x86_avx512bw; then
		mycmakeargs+=( -DGGML_AVX512=ON )
	else
		mycmakeargs+=( -DGGML_AVX512=OFF )
	fi

	if use blas; then
		# Gentoo bug #974422: the auxiliary BLAS/LAPACK wrapper
		# can produce null indirect-call targets with -fno-plt.
		filter-flags -fno-plt
		append-flags -fplt
		mycmakeargs+=(
			-DGGML_BLAS=ON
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

	# See src/CMakeLists.txt
	if use arm64; then
		mycmakeargs+=(
			-DGGML_CPU_KLEIDIAI=ON
			-Wno-dev  # GGML_CPU_KLEIDIAI causes developer-only warnings
			-DFETCHCONTENT_SOURCE_DIR_KLEIDIAI="${WORKDIR}/kleidiai-${KLEIDIAI_COMMIT_TAG}"
			-DFETCHCONTENT_FULLY_DISCONNECTED=ON
		)

		archs=(
			armv8.0_1		# v8
			armv8.2_1		# v8 asimddp
			armv8.2_2		# v8 asimddp (fphp/asimdhp)
			armv8.2_3		# v8 asimddp (fphp/asimdhp) sve
			armv8.6_1		# v8 asimddp (fphp/asimdhp) sve i8mm
			armv8.6_2		# v8 asimddp (fphp/asimdhp) sve i8mm sve2
			armv9.2_1		# v8 (v9) asimddp fphp/asimdhp sve i8mm (sme)
			armv9.2_2		# v8 (v9) asimddp fphp/asimdhp sve i8mm sve2 (sme)
		)

		if use cpu_flags_arm_v8; then
			if use cpu_flags_arm_asimddp; then
				#if use cpu_flags_arm_fphp || use cpu_flags_arm_asimdhp; then
					if use cpu_flags_arm_sve; then
						if use cpu_flags_arm_i8mm || use cpu_flags_arm_svei8mm
						then
							#if use cpu_flags_arm_sme; then
							#	if use cpu_flags_arm_sve2; then
							#		# v8 asimddp fphp/asimdhp sve i8mm sve2 sme
							#		keep_backends['armv9.2_2']=1
							#		[[ -z "${backend:-}" ]] &&
							#			backend='armv9.2_2'
							#	fi
							#	# v8 asimddp fphp/asimdhp sve i8mm sme
							#	keep_backends['armv9.2_1']=1
							#	[[ -z "${backend:-}" ]] && backend='armv9.2_1'
							#fi
							if use cpu_flags_arm_sve2; then
								# v8 asimddp fphp/asimdhp sve i8mm sve2
								keep_backends['armv8.6_2']=1
								[[ -z "${backend:-}" ]] && backend='armv8.6_2'
							fi
							# v8 asimddp fphp/asimdhp sve i8mm
							keep_backends['armv8.6_1']=1
							[[ -z "${backend:-}" ]] && backend='armv8.6_1'
						fi
						# v8 asimddp fphp/asimdhp sve
						keep_backends['armv8.2_3']=1
						[[ -z "${backend:-}" ]] && backend='armv8.2_3'
					fi
					# v8 asimddp fphp/asimdhp
					keep_backends['armv8.2_2']=1
					[[ -z "${backend:-}" ]] && backend='armv8.2_2'
				#fi
				# v8 asimddp
				keep_backends['armv8.2_1']=1
				[[ -z "${backend:-}" ]] && backend='armv8.2_1'
			fi
			# v8
			keep_backends['armv8.0_1']=1
			[[ -z "${backend:-}" ]] && backend='armv8.0_1'
		fi

	elif use amd64; then
		archs=(
			sse42			# SSE42
			sandybridge		# SSE42 AVX
			ivybridge		# SSE42 AVX F16C
			piledriver		# SSE42 AVX F16C FMA
			haswell			# SSE42 AVX F16C FMA AVX2 BMI2

			alderlake		# SSE42 AVX F16C FMA AVX2 BMI2 AVX_VNNI

			skylakex		# SSE42 AVX F16C FMA AVX2 BMI2 AVX512

			cascadelake		# SSE42 AVX F16C FMA AVX2 BMI2 AVX512 AVX512_VNNI
			cooperlake		# SSE42 AVX F16C FMA AVX2 BMI2 AVX512 AVX512_VNNI
							#                          AVX512_BF16

			cannonlake		# SSE42 AVX F16C FMA AVX2 BMI2 AVX512
							#  AVX512_VBMI
			icelake			# SSE42 AVX F16C FMA AVX2 BMI2 AVX512
							#  AVX512_VBMI AVX512_VNNI
			zen4			# SSE42 AVX F16C FMA AVX2 BMI2 AVX512
							#  AVX512_VBMI AVX512_VNNI AVX512_BF16
			sapphirerapids	# SSE42 AVX F16C FMA AVX2 BMI2 AVX512
							#  AVX512_VBMI AVX512_VNNI AVX512_BF16 AMX_TILE
							#  AMX_INT8
		)

		if use cpu_flags_x86_sse4_2; then
			if use cpu_flags_x86_avx; then
				if use cpu_flags_x86_f16c; then
					if use cpu_flags_x86_fma3; then
						if use cpu_flags_x86_avx2 && use cpu_flags_x86_bmi2
						then
							if ! use cpu_flags_x86_avx512f &&
									! use cpu_flags_x86_avx512bw
							then
								if use cpu_flags_x86_avx_vnni; then
									# SSE42 AVX F16C FMA AVX2 BMI2 AVX_VNNI
									keep_backends['alderlake']=1
									[[ -z "${backend:-}" ]] &&
										backend='alderlake'
								fi
							else
								if ! use cpu_flags_x86_avx512vbmi &&
										use cpu_flags_x86_avx512_vnni
								then
									if use cpu_flags_x86_avx512_bf16; then
										# SSE42 AVX F16C FMA AVX2 BMI2 AVX512
										# AVX512_VNNI AVX512_BF16
										keep_backends['cooperlake']=1
										[[ -z "${backend:-}" ]] &&
											backend='cooperlake'
									fi
									# SSE42 AVX F16C FMA AVX2 BMI2 AVX512
									# AVX512_VNNI
									keep_backends['cascadelake']=1
									[[ -z "${backend:-}" ]] &&
										backend='cascadelake'
								elif use cpu_flags_x86_avx512vbmi; then
									if use cpu_flags_x86_avx512_vnni; then
										if use cpu_flags_x86_avx512_bf16; then
											if use cpu_flags_x86_amx_tile &&
													use cpu_flags_x86_amx_int8
											then
												# SSE42 AVX F16C FMA AVX2 BMI2
												# AVX512 AVX512_VBMI
												# AVX512_VNNI AVX512_BF16
												# AMX_TILE AMX_INT8
												keep_backends['sapphirerapids']=1
												[[ -z "${backend:-}" ]] &&
													backend='sapphirerapids'
											fi
											# SSE42 AVX F16C FMA AVX2 BMI2 AVX512
											# AVX512_VBMI AVX512_VNNI
											# AVX512_BF16
											keep_backends['zen4']=1
											[[ -z "${backend:-}" ]] &&
												backend='zen4'
										fi
										# SSE42 AVX F16C FMA AVX2 BMI2 AVX512
										# AVX512_VBMI AVX512_VNNI
										keep_backends['icelake']=1
										[[ -z "${backend:-}" ]] &&
											backend='icelake'
									fi
									# SSE42 AVX F16C FMA AVX2 BMI2 AVX512 AVX512_VBMI
									keep_backends['cannonlake']=1
									[[ -z "${backend:-}" ]] &&
										backend='cannonlake'
								fi
								# SSE42 AVX F16C FMA AVX2 BMI2 AVX512
								keep_backends['skylakex']=1
								[[ -z "${backend:-}" ]] && backend='skylakex'
							fi
							# SSE42 AVX F16C FMA AVX2 BMI2
							keep_backends['haswell']=1
							[[ -z "${backend:-}" ]] && backend='haswell'
						fi
						# SSE42 AVX F16C FMA
						keep_backends['piledriver']=1
						[[ -z "${backend:-}" ]] && backend='piledriver'
					fi
					# SSE42 AVX F16C
					keep_backends['ivybridge']=1
					[[ -z "${backend:-}" ]] && backend='ivybridge'
				fi
				# SSE42 AVX
				keep_backends['sandybridge']=1
				[[ -z "${backend:-}" ]] && backend='sandybridge'
			fi
			# SSE42
			keep_backends['sse42']=1
			[[ -z "${backend:-}" ]] && backend='sse42'
		fi
	fi  # use amd64

	# USE='minimal'      - install best-fit backend for build host;
	# USE='cpudetection' - install all backends;
	# ... otherwise      - install all backends up to build host best-fit.
	#
	if use cpudetection; then
		for arch in "${archs[@]}"; do
			einfo "Enabling optimised support for '${arch}'" \
				"architecture ..."
		done
		#mycmakeargs+=( -DGGML_BACKEND_DL=ON )
		mycmakeargs+=( -DGGML_CPU_ALL_VARIANTS=ON )

	else  # [^] use cpudetection | use !cpudetection [v]
		if [[ -z "${backend:-}" ]]; then
			ewarn "Disabling optimised support for all architectures ..."

		else  # [^] -z "${backend:-}" | -n "${backend:-}" [v]
			if use minimal; then
				for arch in "${archs[@]}"; do
					if [[ "${arch}" == "${backend:-}" ]]; then
						einfo "Enabling optimised support for '${arch}'" \
							"architecture ..."
					else
						ewarn "Disabling optimised support for '${arch}'" \
							"architecture ..."
						sed -e "/ggml_add_cpu_backend_variant(${arch}/{s/^/# /g}" \
							-i src/CMakeLists.txt || die
					fi
				done

			else  # [^] use minimal | use !minimal [v]
				for arch in "${archs[@]}"; do
					if [[ -n "${keep_backends["${arch}"]:-}" ]]; then
						einfo "Enabling optimised support for '${arch}'" \
							"architecture ..."
					else
						ewarn "Disabling optimised support for '${arch}'" \
							"architecture ..."
						sed -e "/ggml_add_cpu_backend_variant(${arch}/{s/^/# /g}" \
							-i src/CMakeLists.txt || die
					fi
				done

			fi   # use !minimal
		fi  # -n "${backend:-}"
	fi  # use !cpudetection

	mycmakeargs+=( -DGGML_NATIVE=OFF )

	if use cuda; then
		cuda_add_sandbox -w
		addpredict "/dev/char/"
		cuda_sanitize
		mycmakeargs+=(
			-DCMAKE_CUDA_FLAGS="${NVCCFLAGS}"
		)
		if use lto; then
			ewarn "USE='lto' disabled for ${P} when USE='cuda'"
			mycmakeargs+=(
				-DGGML_LTO=OFF
			)
		fi
	elif use lto; then
		mycmakeargs+=(
			-DGGML_LTO=$(usex lto)
		)
	fi

	if ! has_version dev-util/ccache; then
		mycmakeargs+=(
			-DGGML_CCACHE=OFF
		)
	fi

	cmake_src_configure
}
