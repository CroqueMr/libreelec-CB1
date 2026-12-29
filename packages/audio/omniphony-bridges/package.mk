# SPDX-License-Identifier: GPL-2.0-only

PKG_NAME="omniphony-bridges"
PKG_VERSION="9166d11fa079b7874bffdafdff2722b5be5f848b"
PKG_SHA256="6950359d9d24a1978ad34d7ecaa8b238f227f8df963f82241a31a8cead9f936e"
PKG_LICENSE="GPL-3.0-or-later"
PKG_SITE="https://github.com/harletty/harletty-bridge"
PKG_URL="${PKG_SITE}/archive/${PKG_VERSION}.tar.gz"
PKG_DEPENDS_TARGET="toolchain cargo:host omniphony opus"
PKG_NEED_UNPACK="${ROOT}/packages/audio/omniphony"
PKG_ARCH="x86_64"
PKG_LONGDESC="Harletty Dolby, DTS and IAMF bridges for Omniphony."
PKG_TOOLCHAIN="manual"

make_target() {
  # Upstream resolves bridge_api and spdif via a sibling checkout.
  mkdir -p "${PKG_BUILD}/workspace/bridges"
  ln -sfn "$(get_build_dir omniphony)" "${PKG_BUILD}/workspace/Omniphony"
  tar --exclude=./workspace --exclude=./target -C "${PKG_BUILD}" -cf - . | \
    tar -C "${PKG_BUILD}/workspace/bridges" -xf -
  cargo build --locked --release --target "${TARGET_NAME}" \
    --manifest-path "${PKG_BUILD}/workspace/bridges/Cargo.toml" \
    --target-dir "${PKG_BUILD}/target" \
    -p harletty-dolby-bridge -p harletty-dts-bridge -p harletty-iamf-bridge
}

makeinstall_target() {
  local share="${INSTALL}/usr/share/omniphony/harletty"
  mkdir -p "${INSTALL}/usr/lib/omniphony" "${share}"
  cp "${PKG_BUILD}/target/${TARGET_NAME}/release"/libharletty_*_bridge.so \
     "${INSTALL}/usr/lib/omniphony/"
  cp -a "${PKG_BUILD}/LICENSE" "${PKG_BUILD}/LICENSES" "${share}/"
  find "${PKG_BUILD}/dca" -name 'NOTICE*' -exec cp '{}' "${share}/" \;
}
