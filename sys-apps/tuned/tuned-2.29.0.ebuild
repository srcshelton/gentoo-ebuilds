# Copyright 1999-2026 Gentoo Authors
# Distributed under the terms of the GNU General Public License v2

EAPI=8

PYTHON_COMPAT=( python3_{11..14} )

inherit optfeature python-single-r1 tmpfiles toolchain-funcs xdg-utils

DESCRIPTION="Daemon for monitoring and adaptive tuning of system devices"
HOMEPAGE="https://github.com/redhat-performance/tuned"
SRC_URI="https://github.com/redhat-performance/tuned/archive/v${PV}.tar.gz -> ${P}.tar.gz"

LICENSE="GPL-2"
SLOT="0"
KEYWORDS="~amd64 ~arm64"
IUSE="bash-completion +dbus gtk ppd selinux +server systemd-boot +systemtap +tmpfiles zsh-completion"
REQUIRED_USE="${PYTHON_REQUIRED_USE}"

DEPEND="
	${PYTHON_DEPS}
	ppd? (
		$(python_gen_cond_dep '
			dev-python/pyinotify[${PYTHON_USEDEP}]
		')
	)
	server? (
		$(python_gen_cond_dep '
			dev-python/configobj[${PYTHON_USEDEP}]
			dev-python/decorator[${PYTHON_USEDEP}]
			dev-python/pyudev[${PYTHON_USEDEP}]
		')
	)
	$(python_gen_cond_dep '
		dev-python/dbus-python[${PYTHON_USEDEP}]
		dev-python/pygobject:3[${PYTHON_USEDEP}]
		dev-python/python-linux-procfs[${PYTHON_USEDEP}]
	')"
RDEPEND="
	${DEPEND}
	dbus? ( sys-apps/dbus )
	gtk? ( x11-libs/gtk+[introspection] )
	ppd? ( !sys-power/power-profiles-daemon )
	selinux? ( sec-policy/selinux-tuned )
	server? (
		app-emulation/virt-what
		systemtap? ( dev-debug/systemtap )
		sys-apps/ethtool
		sys-power/powertop
	)"

src_prepare() {
	default

	use bash-completion ||
		sed -i \
			-e '/BASH_COMPLETIONS/d' \
				Makefile || die
	use zsh-completion ||
		sed -i \
			-e '/ZSH_COMPLETIONS/d' \
				Makefile || die
	use gtk ||
		sed -i \
			-e '/\/applications/d' \
			-e '/\/ui\//d' \
				Makefile || die
	use systemd-boot ||
		sed -i \
			-e '/KERNELINSTALLHOOKDIR/d' \
				Makefile || die
	sed -i \
		-e "/^PYTHON/s:/usr/bin/python3:${EPREFIX}/usr/bin/${EPYTHON}:" \
		-e "/^export DOCDIR/s/$/&\-\$(VERSION)/g" \
		-e "/\$(DESTDIR)\/run\/tuned/d" \
		-e "/\$(DESTDIR)\/var\/lib\/tuned/d" \
		-e "/\$(DESTDIR)\/var\/log\/tuned/d" \
			Makefile || die
	sed -i \
		-e '/STORAGE/s:=/run/:=/var/run:' \
			functions || die
	sed -i \
		-e '/sysctl/s:/run/sysctl\.d:/lib/sysctl\.d:' \
			man/tuned-main.conf.5 tuned/plugins/plugin_sysctl.py || die
	sed -i \
		-e '/PID/s:/run/tuned:/var/run/tuned:' \
			man/tuned.8 || die
	sed -i \
		-e '/sock/s:/run/tuned:/var/run/tuned:' \
			tests/beakerlib/Expose-TuneD-API-to-the-Unix-Domain-Socket/runtest.sh \
				tuned/exports/unix_socket_exporter.py || die
	sed -i \
		-e '/PID_FILE/s:/run/tuned:/var/run/tuned:' \
			tests/beakerlib/bz1798183-RFE-support-post-loaded-profile/runtest.sh || die
	sed \
		-e '/sysctl/s:/run/sysctl\.d:/lib/sysctl\.d:' \
		-e '/sock/s:/run/tuned:/var/run/tuned:' \
			tuned-main.conf > "${T}"/tuned-main.conf || die
	sed -i \
		-e 's:/run/tuned:/var/run/tuned:' \
			tuned.service tuned.spec tuned.tmpfiles || die
	sed -i \
		-e '/_FILE/s:/run/tuned:/var/run/tuned:' \
		-e '/CFG_DEF_UNIX_SOCKET_PATH/s:/run/tuned:/var/run/tuned:' \
			tuned/consts.py || die

	cp "${FILESDIR}/${PN}.initd" "${T}"/
	use dbus ||
		sed -i "${T}/${PN}.initd" \
			-e '/command_args/s:-d :-d --no-dbus :' \
			-e '/need dbus$/s:need:use:'
}

src_compile() { :; }

src_test() {
	eunittest tests/unit
}

src_install() {
	default

	local sitedir="$(python_get_sitedir)"
	local myemakeargs=(
		DESTDIR="${ED}"
		DOCDIR="/usr/share/doc/${PF}"
		PKG_CONFIG="$(tc-getPKG_CONFIG)"
		PYTHON_SITELIB="${sitedir#${EPREFIX}}"
		rewrite_shebang=true
	)
	emake "${myemakeargs[@]}" install $(usev ppd install-ppd)

	einstalldocs

	rm \
			"${ED%/}/usr/share/doc/${P}/AUTHORS" \
			"${ED%/}/usr/share/doc/${P}/COPYING" \
			"${ED%/}/usr/share/doc/${P}/README.NFV" \
			"${ED%/}/usr/share/doc/${P}/TODO" ||
		die

	insinto /etc/tuned/
	if ! use dbus; then
		rm -r "${ED%/}/usr/share/polkit-1" "${ED%/}/usr/share/dbus-1" || die
		awk --assign i=0 \
			'/^# enable_dbus = 1$/ && !i {print "enable_dbus = 0"; i=1} 1' \
			"${T}"/tuned-main.conf |
		awk --assign i=0 \
			'/^# enable_unix_socket = 0$/ && !i {print "enable_unix_socket = 1"; i=1} 1' |
		newins - tuned-main.conf
	else
		doins "${T}"/tuned-main.conf
	fi
	[[ -s "${ED%/}"/etc/tuned/tuned-main.conf ]] ||
		die "Failed to create /etc/tuned/tuned-main.conf"

	if use ppd; then
		emake DESTDIR="${ED}" install-ppd
	else
		rm "${ED%/}/etc/tuned/ppd_base_profile" || die
	fi

	if ! use gtk; then
		rm "${ED%/}/usr/sbin/tuned-gui" || die
		rm "${ED%/}/usr/share/man/man8/tuned-gui.8" || die
		rm -r "${ED%/}/usr/share/icons" || die
	fi

	if ! use server; then
		rm -r "${ED%/}/usr/lib/tuned" || die
		rm \
				"${ED%/}/usr/share/man/man8/varnetload.8" \
				"${ED%/}/usr/share/man/man8/tuned.8" \
				"${ED%/}/usr/share/man/man8/scomes.8" \
				"${ED%/}/usr/share/man/man8/netdevstat.8" \
				"${ED%/}/usr/share/man/man8/diskdevstat.8" ||
			die
		rm \
				"${ED%/}/usr/sbin/varnetload" \
				"${ED%/}/usr/sbin/tuned" \
				"${ED%/}/usr/sbin/scomes" \
				"${ED%/}/usr/sbin/netdevstat" \
				"${ED%/}/usr/sbin/diskdevstat" ||
			die
		rm -r "${ED%/}/usr/bin" "${ED%/}/usr/libexec" || die
		rm -r "${ED%/}/etc/modprobe.d" "${ED%/}/etc/grub.d" || die
	fi

	# 934664
	keepdir /etc/tuned/profiles

	rm -r "${ED}"/run "${ED}"/var || die

	use server && newinitd "${T}/${PN}.initd" "${PN}"
	python_fix_shebang "${ED}"
	python_optimize
}

pkg_postinst() {
	use tmpfiles && tmpfiles_process "${PN}.conf"
	xdg_icon_cache_update

	if use server; then
		optfeature_header
		optfeature "Virtual machine detection" app-emulation/virt-what
		optfeature "Detailed system monitoring" dev-debug/systemtap
		optfeature "Optimize Wi-Fi power management" net-wireless/wireless-tools
		optfeature "Get hardware info" sys-apps/dmidecode
		optfeature "Optimize for power saving by spinning-down rotational disks" sys-apps/hdparm
		optfeature "Optimize network txqueuelen" sys-apps/iproute2
		optfeature "Generate custom profiles based on powertop recommendations" sys-power/powertop

		# tuned-gui.py calls systemctl
		has_version sys-apps/systemd && optfeature "GTK gui" x11-libs/gtk+:3[introspection]
	fi
}

# vim: set diffopt=filler,iwhite:
