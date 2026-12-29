# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2009-2016 Stephan Raue (stephan@openelec.tv)
# Copyright (C) 2017-present Team LibreELEC (https://libreelec.tv)

PKG_NAME="LibreELEC-settings"
PKG_VERSION="43b834fa64cb4901c86c96275b417e728d34dda7"
PKG_SHA256="fc2ffea6e4fefcfb543b6babe1e21bed7c0cf2c30b495f8434dd07a0e2c3d1ce"
PKG_LICENSE="GPL-2.0-or-later"
PKG_SITE="https://libreelec.tv"
PKG_URL="https://github.com/LibreELEC/service.libreelec.settings/archive/${PKG_VERSION}.tar.gz"
PKG_DEPENDS_TARGET="toolchain Python3 connman dbussy"
. "${ROOT}/packages/sysutils/cb1-secure-update/activation"
PKG_NEED_UNPACK+=" ${ROOT}/packages/sysutils/cb1-secure-update/activation"
if [ "${CB1_SECURE_UPDATE}" = "yes" ]; then
  PKG_VERSION="043ef806b66d17ad67330d2cff5aae8a2e2cc854"
  PKG_SHA256="6aa683a263742f47ee108f632a0fbcfa0bd2a870e519b04e4ea332a955db895f"
  PKG_URL="https://github.com/CroqueMr/service.libreelec.settings/archive/${PKG_VERSION}.tar.gz"
  PKG_DEPENDS_TARGET+=" cb1-secure-update"
fi
PKG_STAMP="${PKG_VERSION}"
PKG_LONGDESC="LibreELEC-settings: is a settings dialog for LibreELEC"

PKG_MAKE_OPTS_TARGET="ADDON_VERSION=${OS_VERSION} \
                      DISTRONAME=${DISTRONAME} \
                      ROOT_PASSWORD=${ROOT_PASSWORD}"

if [ "${DISPLAYSERVER}" = "x11" ]; then
  PKG_DEPENDS_TARGET+=" setxkbmap"
else
  PKG_DEPENDS_TARGET+=" bkeymaps"
fi

post_makeinstall_target() {
  mkdir -p ${INSTALL}/usr/lib/libreelec
    cp ${PKG_DIR}/scripts/* ${INSTALL}/usr/lib/libreelec
    sed -e "s/@DISTRONAME@/${DISTRONAME}/g" \
      -i ${INSTALL}/usr/lib/libreelec/backup-restore
    sed -e "s/@DISTRONAME@/${DISTRONAME}/g" \
      -i ${INSTALL}/usr/lib/libreelec/factory-reset

  ADDON_INSTALL_DIR=${INSTALL}/usr/share/kodi/addons/service.libreelec.settings
  # WindowXML looks in the active skin's directory before loading Default.
  python3 -B "${PKG_DIR}/abyss.py" "${ADDON_INSTALL_DIR}/resources/skins"
  python_compile ${ADDON_INSTALL_DIR}/resources/lib/
}

post_install() {
  enable_service backup-restore.service
  enable_service factory-reset.service
}
