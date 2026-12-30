# SPDX-License-Identifier: GPL-2.0-only

PKG_NAME="omniphony-companion"
PKG_VERSION="ef4351b1d68bf1755d6642427a2cd346b3765d98"
PKG_SHA256="6793c92819331b10b9fb8ccebf29536c077315f887f4e7fe633c037fd5f90f3b"
PKG_LICENSE="GPL-3.0-or-later"
PKG_SITE="https://github.com/mgth/omniphony-companion"
PKG_URL="${PKG_SITE}/archive/${PKG_VERSION}.tar.gz"
PKG_DEPENDS_TARGET="toolchain cargo:host alsa-lib"
PKG_ARCH="x86_64"
PKG_LONGDESC="Omniphony Companion microphone capture and acoustic calibration."
PKG_TOOLCHAIN="manual"

make_target() {
  cargo build --locked --release --target "${TARGET_NAME}" \
    --manifest-path "${PKG_BUILD}/Cargo.toml" \
    --target-dir "${PKG_BUILD}/target" -p companion-cli --no-default-features
}

makeinstall_target() {
  mkdir -p "${INSTALL}/usr/bin" "${INSTALL}/usr/share/omniphony/companion"
  cp "${PKG_BUILD}/target/${TARGET_NAME}/release/omniphony-companion" "${INSTALL}/usr/bin/"
  cp "${PKG_BUILD}/LICENSE" "${INSTALL}/usr/share/omniphony/companion/"
}
