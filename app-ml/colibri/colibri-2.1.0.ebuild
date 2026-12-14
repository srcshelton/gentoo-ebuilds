# Copyright 2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

PYTHON_COMPAT=( python3_{12..14} )

inherit python-single-r1 toolchain-funcs

DESCRIPTION="Native C inference engine with CPU and Vulkan MoE streaming"
HOMEPAGE="https://github.com/JustVugg/colibri"
SRC_URI="
	https://github.com/JustVugg/colibri/archive/refs/tags/v${PV}.tar.gz -> ${P}.tar.gz
	webui? (
		https://github.com/JustVugg/colibri/releases/download/v${PV}/colibri-v${PV}-linux-x86_64.tar.gz -> ${P}-release-web-assets.tar.gz
	)
"

# The native programs and SPIR-V are built from source. Only the platform-
# independent, Vite-generated web/dist assets come from the upstream release.
# The dashboard bundles an OFL-licensed Bytesized font.
LICENSE="Apache-2.0 OFL-1.1"
SLOT="0"
KEYWORDS="~amd64 ~arm64"
IUSE="+vulkan +icd-mesa icd-nvidia -icd-amdgpu-pro lto tools +webui"
REQUIRED_USE="
	${PYTHON_REQUIRED_USE}
	icd-amdgpu-pro? ( amd64 )
"

BDEPEND="
	vulkan? ( media-libs/shaderc )
"
DEPEND="
	vulkan? ( dev-util/vulkan-headers )
"
RDEPEND="
	${PYTHON_DEPS}
	vulkan? (
		media-libs/vulkan-loader
		icd-mesa? ( media-libs/mesa[vulkan] )
		icd-nvidia? ( x11-drivers/nvidia-drivers )
		icd-amdgpu-pro? ( amd64? ( media-libs/amdgpu-pro-vulkan ) )
	)
	tools? ( dev-util/vulkan-tools )
"

pkg_setup() {
	python-single-r1_pkg_setup
}

src_unpack() {
	unpack "${P}.tar.gz"

	if use webui; then
		# Avoid npm ci (network during src_compile) and do NOT install any x86_64
		# executable: extract only architecture-independent compiled frontend assets.
		mkdir -p "release-web" || die
		tar -xzf "${DISTDIR}/${P}-release-web-assets.tar.gz" \
			-C "release-web" web/dist || die "Cannot unpack release web UI"
		[[ -f release-web/web/dist/index.html ]] || die "Missing release web UI"
		[[ -f release-web/web/dist/experts.json ]] || die "Missing expert atlas"
	fi
}

src_prepare() {
	eapply "${FILESDIR}/${PN}-2.1.0-libexec-ui.patch"

	default

	if use vulkan; then
		# Remove committed shader binaries so the system glslc rebuilds all
		# required SPIR-V from upstream GLSL. No fallback to old binaries.
		find c/shaders -type f -name '*.spv' -delete || die
	fi
}

src_compile() {
	local makeargs=(
		CC="$(tc-getCC)"
		ARCH=native
		EXTRA_CFLAGS="${CFLAGS} ${CPPFLAGS}"
		EXTRA_LDFLAGS="${LDFLAGS}"
		LTO=$(usex lto)
	)
	use vulkan && makeargs+=( VK=1 )

	mkdir -p "${WORKDIR}/colibri-image" || die
	emake -C c "${makeargs[@]}" \
		PREFIX=/usr DESTDIR="${WORKDIR}/colibri-image" install
}

src_test() {
	local py
	py="$(python_get_PYTHON)"

	"${py}" c/coli --help >/dev/null || die "CLI smoke test failed"
	"${py}" -m compileall -q c/coli c/family_registry.py \
		c/resource_plan.py c/openai_server.py ui || die "Python syntax check failed"
}

src_install() {
	local engine

	[[ -x "${WORKDIR}/colibri-image/usr/bin/coli" ]] || die "Missing staged CLI"
	[[ -x "${WORKDIR}/colibri-image/usr/libexec/${PN}/colibri" ]] || die "Missing staged engine"

	cp -a --no-preserve=ownership "${WORKDIR}/colibri-image/." "${ED}/" || die
	python_fix_shebang "${ED}/usr/bin/coli"

	exeinto "/usr/libexec/${PN}"
	for engine in colibri glm53 inkling kimi_k3 olmoe qwen36 qwen38 \
		deepseek_v41 mimo qwenimage laya gliner_decide deepseek_v4; do
		[[ -x c/${engine} ]] || die "Missing built engine: ${engine}"
		doexe "c/${engine}"
	done

	insinto "/usr/libexec/${PN}"
	# Keep all Python support modules available to both CLI and API gateway.
	doins c/*.py
	# Includes GGUF import/quantization helpers and their non-Python data files.
	doins -r c/tools
	# The lightweight first-party chat UI (coli ui) requires no npm build.
	doins -r ui

	if use vulkan; then
		insinto "/usr/libexec/${PN}/shaders"
		doins c/shaders/*.spv
	fi

	insinto "/usr/libexec/${PN}/web"
	doins -r "${WORKDIR}/release-web/web/dist"

	dodoc README.md GPU_BACKENDS.md THIRD_PARTY_NOTICES.md \
		docs/vulkan.md docs/ENVIRONMENT.md
}

pkg_postinst() {
	einfo "All source-built model engines, the dashboard, and coli ui are installed."
	einfo "Model weights are NOT bundled (download/import them separately at runtime)."
	if use vulkan; then
		einfo "For the Mali GPU, first check vulkaninfo and then try:"
		einfo "  COLI_VULKAN=1 COLI_NO_OMP_TUNE=1 coli serve --model /path/to/model"
	fi
}
