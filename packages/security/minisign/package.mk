# SPDX-License-Identifier: GPL-2.0-only

PKG_NAME="minisign"
PKG_VERSION="0.12"
PKG_SHA256="796dce1376f9bcb1a19ece729c075c47054364355fe0c0c1ebe5104d508c7db0"
PKG_LICENSE="ISC"
PKG_SITE="https://github.com/jedisct1/minisign"
PKG_URL="https://github.com/jedisct1/minisign/archive/refs/tags/${PKG_VERSION}.tar.gz"
PKG_DEPENDS_TARGET="toolchain libsodium"
PKG_LONGDESC="Verify Ed25519 signatures with Minisign."
PKG_TOOLCHAIN="cmake"
