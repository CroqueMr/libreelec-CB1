# SPDX-License-Identifier: GPL-2.0-only

PKG_NAME="omniphony"
PKG_VERSION="7afbe485f11a30b56c007d5fbd9565799adf544f"
PKG_SHA256="c6f997109cc3df81600b87e7e196f504132334081433035c2bbad48ff6a71cb1"
PKG_LICENSE="GPL-3.0-or-later"
PKG_SITE="https://github.com/mgth/Omniphony"
PKG_URL="https://github.com/CroqueMr/Omniphony/archive/${PKG_VERSION}.tar.gz"
PKG_SOURCE_NAME="omniphony-${PKG_VERSION}.tar.gz"
PKG_DEPENDS_TARGET="toolchain cargo:host dbus"
PKG_ARCH="x86_64"
PKG_LONGDESC="Omniphony immersive audio renderer for a host-owned PCM output."
PKG_TOOLCHAIN="manual"

make_target() {
  cargo build --locked --release --target "${TARGET_NAME}" \
    --manifest-path "${PKG_BUILD}/omniphony-renderer/Cargo.toml" \
    --target-dir "${PKG_BUILD}/target" -p orender_ffi -p reference_bridge
  cargo build --locked --release --target "${TARGET_NAME}" \
    --manifest-path "${PKG_BUILD}/omniphony-tracker/Cargo.toml" \
    --target-dir "${PKG_BUILD}/tracker-target"
}

makeinstall_target() {
  local lib="${PKG_BUILD}/target/${TARGET_NAME}/release"
  local share="${INSTALL}/usr/share/omniphony"
  mkdir -p "${INSTALL}/usr/lib/omniphony" "${share}"
  mkdir -p "${INSTALL}/usr/bin" "${INSTALL}/usr/lib/systemd/system/kodi.service.d"
  cp "${PKG_BUILD}/tracker-target/${TARGET_NAME}/release/omniphony-tracker" "${INSTALL}/usr/bin/"
  cp "${PKG_DIR}/40-omniphony-tracker.conf" "${INSTALL}/usr/lib/systemd/system/kodi.service.d/"
  cp "${lib}/liborender.so" "${INSTALL}/usr/lib/liborender.so.0"
  cp "${lib}/libreference_bridge.so" "${INSTALL}/usr/lib/omniphony/"
  cp -a "${PKG_BUILD}/layouts" "${PKG_BUILD}/LICENSE" "${share}/"
  mkdir -p "${INSTALL}/usr/share/orender"
  ln -s ../omniphony/layouts "${INSTALL}/usr/share/orender/layouts"
  cp -a "${PKG_DIR}/config" "${share}/"
  mkdir -p "${SYSROOT_PREFIX}/usr/include/omniphony"
  cp "${PKG_BUILD}/omniphony-renderer/orender_ffi/include/orender.h" \
     "${SYSROOT_PREFIX}/usr/include/omniphony/"
}
