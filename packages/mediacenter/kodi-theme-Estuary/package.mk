# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2009-2016 Stephan Raue (stephan@openelec.tv)
# Copyright (C) 2016-present Team LibreELEC (https://libreelec.tv)

PKG_NAME="kodi-theme-Estuary"
PKG_VERSION="fea353fc79adc1d25dec5a9caafef0b2983d61c6"
PKG_LICENSE="GPL-2.0-only AND CC-BY-SA-4.0 AND ISC AND MIT AND OFL-1.1"
PKG_SITE="https://github.com/CroqueMr/CB1-Abyss-Skin"
PKG_URL="${PKG_SITE}/archive/${PKG_VERSION}.tar.gz"
PKG_SHA256="5e66ff8b70f4e63965c234b7bd718a198033271351cf8b31a9e2e999c8f8f67f"
PKG_SOURCE_DIR="CB1-Abyss-Skin-${PKG_VERSION}"
PKG_DEPENDS_TARGET="kodi"
PKG_DEPENDS_UNPACK="kodi"
# PKG_DEPENDS_UNPACK already tracks Kodi's global package directory.
PKG_NEED_UNPACK="${PROJECT_DIR}/${PROJECT}/patches/kodi ${PROJECT_DIR}/${PROJECT}/packages/kodi"
PKG_NEED_UNPACK+=" ${PROJECT_DIR}/Generic/filesystem/usr/share/kodi/media/cb1"
if [ -n "${DEVICE}" ]; then
  PKG_NEED_UNPACK+=" ${PROJECT_DIR}/${PROJECT}/devices/${DEVICE}/patches/kodi"
fi
PKG_LONGDESC="Kodi Mediacenter default theme."
PKG_TOOLCHAIN="manual"

makeinstall_target() {
  mkdir -p ${INSTALL}/usr/share/kodi/addons/
  cp -a "$(get_install_dir kodi)/.noinstall/skin.estuary" "${INSTALL}/usr/share/kodi/addons/"
  local kodi_bin="$(get_install_dir kodi)/usr/lib/kodi/kodi.bin"
  local engine=""
  if [ "${PROJECT}" = "Generic" ] && [ -f "${kodi_bin}" ]; then
    engine="${kodi_bin}"
    python3 -B "${PKG_DIR}/locales/install.py" "${INSTALL}/usr/share/kodi/addons"
  fi
  local skin_src="${CB1_ABYSS_SOURCE:-${PKG_BUILD}}"
  CB1_ABYSS_SOURCE="${skin_src}" CB1_SKIN_KODI="${engine}" python3 -B "${PKG_DIR}/assemble.py" \
    "${INSTALL}/usr/share/kodi/addons/skin.estuary" \
    "${INSTALL}/usr/share/kodi/addons/skin.abyss"
  if [ -f "${skin_src}/resource.uisounds.ink/addon.xml" ]; then
    cp -a "${skin_src}/resource.uisounds.ink" "${INSTALL}/usr/share/kodi/addons/"
  fi
  # A Player Info add-on can cover media/cb1 with its own dialog resources.
  if [ "${PROJECT}" = "Generic" ]; then
    local media="${PROJECT_DIR}/Generic/filesystem/usr/share/kodi/media/cb1"
    local palettes="${INSTALL}/usr/share/kodi/system/cb1/palettes"
    # Reuse Kodi's CJK glyphs after the wizard switches the UI language.
    local fonts="${INSTALL}/usr/share/kodi/system/cb1/fonts"
    local lang
    mkdir -p "${fonts}"
    for lang in ja ko zh; do
      ln -sf ../../../media/Fonts/arial.ttf "${fonts}/${lang}.ttf"
    done
    mkdir -p "${palettes}"
    cp "${media}"/{Vert,Ink,Altair,Frost,Boreal}.xml "${palettes}/"
  fi
  # Kodi reads system and profile keymaps, not skin resources. Esc must
  # first offer Back to the active settings control, as the remote does.
  mkdir -p "${INSTALL}/usr/share/kodi/system/keymaps"
  cp "${INSTALL}/usr/share/kodi/addons/skin.abyss/resources/keymaps/abyss-escape.xml" \
     "${INSTALL}/usr/share/kodi/system/keymaps/zz-cb1-escape.xml"
}
