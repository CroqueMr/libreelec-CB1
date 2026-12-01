# SPDX-License-Identifier: GPL-2.0-only

PKG_NAME="cb1-secure-update"
PKG_VERSION="1.0"
PKG_LICENSE="GPL-2.0-or-later"
PKG_SITE="https://github.com/CroqueMr/libreelec-CB1"
PKG_URL=""
PKG_DEPENDS_TARGET="toolchain minisign libsodium nlohmann-json Python3"
PKG_DEPENDS_INIT="toolchain gcc:init cb1-secure-update:target minisign:target"
PKG_LONGDESC="Authenticated CB1 software update verifier and manager."
PKG_TOOLCHAIN="manual"
PKG_NEED_UNPACK="${ROOT}/config/cb1-update-root.pub ${ROOT}/config/cb1-update-build.json"

make_target() {
  python3 "${PKG_DIR}/source/validate_build.py" "${ROOT}/config/cb1-update-root.pub" \
    "${ROOT}/config/cb1-update-build.json" "${CUSTOM_VERSION}"
  ${CXX} ${CXXFLAGS} -std=c++17 -Wall -Wextra -Werror \
    "${PKG_DIR}/source/verify.cpp" ${LDFLAGS} \
    -lsodium -o "${PKG_BUILD}/cb1-update-verify"
}

makeinstall_target() {
  mkdir -p "${INSTALL}/usr/bin" "${INSTALL}/usr/lib/cb1-update" \
    "${INSTALL}/etc/cb1-update" "${INSTALL}/usr/share/cb1-update"
  install -m 755 "${PKG_BUILD}/cb1-update-verify" "${INSTALL}/usr/bin/"
  install -m 644 "${ROOT}/config/cb1-update-root.pub" "${INSTALL}/etc/cb1-update/root.pub"
  install -m 644 "${ROOT}/config/cb1-update-build.json" "${INSTALL}/usr/share/cb1-update/build.json"
  install -m 755 "${PKG_DIR}/source/manager.py" "${INSTALL}/usr/bin/cb1-update-manager"
  install -m 644 "${PKG_DIR}/source/archive_contract.py" "${INSTALL}/usr/lib/cb1-update/"
}

make_init() {
  :
}

makeinstall_init() {
  mkdir -p "${INSTALL}/usr/bin" "${INSTALL}/usr/lib" "${INSTALL}/etc/cb1-update"
  cp -P "$(get_install_dir gcc:target)"/usr/lib/libstdc++.so.6* "${INSTALL}/usr/lib/"
  install -m 755 "$(get_install_dir cb1-secure-update:target)/usr/bin/cb1-update-verify" "${INSTALL}/usr/bin/"
  install -m 755 "$(get_install_dir minisign:target)/usr/bin/minisign" "${INSTALL}/usr/bin/"
  install -m 644 "${ROOT}/config/cb1-update-root.pub" "${INSTALL}/etc/cb1-update/root.pub"
}

post_install() {
  enable_service cb1-update-postboot.service
  enable_service cb1-update-health.service
}
