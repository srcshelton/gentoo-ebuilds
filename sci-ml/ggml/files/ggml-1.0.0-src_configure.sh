# Replacement helpers and src_configure() for ggml-1.0.0.ebuild.
# Requires: inherit cmake cuda flag-o-matic rocm toolchain-funcs
# USE modes: native = one target-specific CPU backend;
# cpudetection = all upstream CPU variants; neither = filtered variants.
# For non-native modes, `dl` is required.

ggml_has_cpu_flags() {
    local arch=${1} flag
    shift
    for flag; do
        use "cpu_flags_${arch}_${flag}" || return 1
    done
}

ggml_add_variant_if() {
    local variant=${1} arch=${2}
    shift 2
    if ggml_has_cpu_flags "${arch}" "$@"; then
        cpu_variants+=( "${variant}" )
    fi
    return 0
}

ggml_portable_cpu_flags() {
    # Multi-variant builds must not inherit host-specific ISA flags in ggml-base,
    # the dispatcher, the Vulkan backend or CPU feature detection objects.
    # Preserve ABI, hardening, -O, LTO and security flags (including -mabi=*).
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
}

src_configure() {
    local -a mycmakeargs=(
        -DBUILD_SHARED_LIBS=ON
        -DGGML_NATIVE=OFF
        -DGGML_BUILD_EXAMPLES=OFF
        -DGGML_BUILD_TESTS=$(usex test)
        -DGGML_HIP_MMQ_MFMA=OFF
        -DGGML_CUDA=$(usex cuda)
        -DGGML_HIP=$(usex rocm)
        -DGGML_VULKAN=$(usex vulkan)
        -DGGML_OPENMP=$(usex openmp)
        -DGGML_BLAS=$(usex blas)
        -DGGML_LTO=$(usex lto)
    )
    local -a cpu_variants=()
    local mode=filtered selected='' variants='' cpu_arch='' avx512=OFF
    local x86_full_avx512=0

    if use cpudetection; then
        mode=all
    elif use native; then
        mode=single
    fi

    if [[ ${mode} != single ]]; then
        use dl || die "${mode} CPU mode requires USE=dl"
        ggml_portable_cpu_flags
    fi

    mycmakeargs+=( -DGGML_CPU_ALL_VARIANTS=$( [[ ${mode} == single ]] && echo OFF || echo ON ) )
    if use dl; then
        mycmakeargs+=(
            -DGGML_BACKEND_DL=ON
            -DGGML_BACKEND_DIR="${EPREFIX}/usr/$(get_libdir)/ggml"
            -DCMAKE_MODULE_LINKER_FLAGS="${LDFLAGS} -Wl,-z,defs"
        )
    else
        mycmakeargs+=(
            -DGGML_BACKEND_DL=OFF
            -DCMAKE_SHARED_LINKER_FLAGS="${LDFLAGS} -Wl,-z,defs"
        )
    fi

    if use arm64; then
        mycmakeargs+=(
            -DGGML_CPU_KLEIDIAI=ON
            -DFETCHCONTENT_SOURCE_DIR_KLEIDIAI="${WORKDIR}/kleidiai-${KLEIDIAI_COMMIT_TAG}"
            -DFETCHCONTENT_FULLY_DISCONNECTED=ON
        )
        if [[ ${mode} != all ]]; then
            cpu_variants=( armv8.0_1 )
            ggml_add_variant_if armv8.2_1 arm asimddp
            ggml_add_variant_if armv8.2_2 arm asimddp asimdhp
            ggml_add_variant_if armv8.2_3 arm asimddp asimdhp sve
            ggml_add_variant_if armv8.6_1 arm asimddp asimdhp sve i8mm
            ggml_add_variant_if armv8.6_2 arm asimddp asimdhp sve i8mm sve2
            # SME requires explicit target qualification; do not infer it from Armv9.
        fi
        if [[ ${mode} == single ]]; then
            selected=${cpu_variants[${#cpu_variants[@]}-1]}
            case ${selected} in
                armv8.0_1) cpu_arch=armv8-a ;;
                armv8.2_1) cpu_arch=armv8.2-a+dotprod ;;
                armv8.2_2) cpu_arch=armv8.2-a+dotprod+fp16 ;;
                armv8.2_3) cpu_arch=armv8.2-a+dotprod+fp16+sve ;;
                armv8.6_1) cpu_arch=armv8.6-a+dotprod+fp16+sve+i8mm ;;
                armv8.6_2) cpu_arch=armv8.6-a+dotprod+fp16+sve+i8mm+sve2 ;;
                *) die "Unrecognised ARM backend: ${selected}" ;;
            esac
            mycmakeargs+=( "-DGGML_CPU_ARM_ARCH=${cpu_arch}" )
        fi
    elif use amd64; then
        if [[ ${mode} != all ]]; then
            cpu_variants=( x64 )
            ggml_add_variant_if sse42       x86 sse4_2
            ggml_add_variant_if sandybridge x86 sse4_2 avx
            ggml_add_variant_if ivybridge   x86 sse4_2 avx f16c
            ggml_add_variant_if piledriver  x86 sse4_2 avx f16c fma3
            ggml_add_variant_if haswell     x86 sse4_2 avx f16c fma3 avx2 bmi2
            ggml_add_variant_if alderlake   x86 sse4_2 avx f16c fma3 avx2 bmi2 avx_vnni
            # GGML_AVX512 implies F, CD, VL, DQ and BW, not merely AVX512F.
            ggml_add_variant_if skylakex     x86 sse4_2 avx f16c fma3 avx2 bmi2 avx512f avx512cd avx512vl avx512dq avx512bw
            ggml_add_variant_if cannonlake   x86 sse4_2 avx f16c fma3 avx2 bmi2 avx512f avx512cd avx512vl avx512dq avx512bw avx512vbmi
            ggml_add_variant_if cascadelake  x86 sse4_2 avx f16c fma3 avx2 bmi2 avx512f avx512cd avx512vl avx512dq avx512bw avx512_vnni
            ggml_add_variant_if icelake      x86 sse4_2 avx f16c fma3 avx2 bmi2 avx512f avx512cd avx512vl avx512dq avx512bw avx512vbmi avx512_vnni
            ggml_add_variant_if cooperlake   x86 sse4_2 avx f16c fma3 avx2 bmi2 avx512f avx512cd avx512vl avx512dq avx512bw avx512_vnni avx512_bf16
            ggml_add_variant_if zen4         x86 sse4_2 avx f16c fma3 avx2 bmi2 avx512f avx512cd avx512vl avx512dq avx512bw avx512vbmi avx512_vnni avx512_bf16
            ggml_add_variant_if sapphirerapids x86 sse4_2 avx f16c fma3 avx2 bmi2 avx512f avx512cd avx512vl avx512dq avx512bw avx512vbmi avx512_vnni avx512_bf16 amx_tile amx_int8
        fi
        if [[ ${mode} == single ]]; then
            ggml_has_cpu_flags x86 avx512f avx512cd avx512vl avx512dq avx512bw && avx512=ON
            mycmakeargs+=(
                -DGGML_SSE42=$(usex cpu_flags_x86_sse4_2)
                -DGGML_AVX=$(usex cpu_flags_x86_avx)
                -DGGML_AVX2=$(usex cpu_flags_x86_avx2)
                -DGGML_AVX_VNNI=$(usex cpu_flags_x86_avx_vnni)
                -DGGML_F16C=$(usex cpu_flags_x86_f16c)
                -DGGML_FMA=$(usex cpu_flags_x86_fma3)
                -DGGML_BMI2=$(usex cpu_flags_x86_bmi2)
                -DGGML_AVX512=${avx512}
            )
            if [[ ${avx512} == ON ]]; then
                mycmakeargs+=(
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
        # No established Gentoo CPU_FLAGS_RISCV feature family: an explicit
        # local 'rvv' USE flag is safer than enabling extensions by default.
        if [[ ${mode} == filtered ]]; then
            cpu_variants=( riscv64_0 )
            use rvv && cpu_variants+=( riscv64_v )
        fi
        if [[ ${mode} == single ]]; then
            mycmakeargs+=(
                -DGGML_RVV=$(usex rvv)
                -DGGML_RV_ZFH=OFF
                -DGGML_RV_ZVFH=OFF
                -DGGML_RV_ZVFBFWMA=OFF
                -DGGML_RV_ZICBOP=OFF
                -DGGML_RV_ZIHINTPAUSE=OFF
                -DGGML_XTHEADVECTOR=OFF
            )
        fi
    fi

    if [[ ${mode} == filtered ]]; then
        # CMake treats semicolon-separated values as a list.
        variants=$(IFS=';'; echo "${cpu_variants[*]}")
        mycmakeargs+=( "-DGGML_CPU_VARIANTS=${variants}" )
        einfo "ggml CPU variant whitelist: ${variants}"
    fi
    einfo "ggml CPU mode: ${mode}"

    if use blas; then
        mycmakeargs+=( -DBLA_PREFER_PKGCONFIG=ON -DBLA_PKGCONFIG_BLAS=cblas )
        if use mkl; then
            mycmakeargs+=( -DGGML_BLAS_VENDOR=Intel10_64_dyn )
        elif use flexiblas; then
            mycmakeargs+=( -DGGML_BLAS_VENDOR=FlexiBLAS )
        else
            mycmakeargs+=( -DGGML_BLAS_VENDOR=Generic )
        fi
    fi

    if use cuda; then
        cuda_add_sandbox -w
        addpredict /dev/char/
        cuda_sanitize
        # Existing CUDA/LTO workaround (bug 983121).
        filter-lto
        mycmakeargs+=( -DGGML_LTO=OFF "-DCMAKE_CUDA_FLAGS=${NVCCFLAGS}" )
    fi

    if ! has_version dev-util/ccache; then
        mycmakeargs+=( -DGGML_CCACHE=OFF )
    fi
    cmake_src_configure
}
