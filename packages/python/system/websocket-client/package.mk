# SPDX-License-Identifier: GPL-2.0-only

PKG_NAME="websocket-client"
PKG_VERSION="1.8.0"
PKG_SHA256="3239df9f44da632f96012472805d40a23281a991027ce11d2f45a6f24ac4c3da"
PKG_LICENSE="Apache-2.0"
PKG_SITE="https://github.com/websocket-client/websocket-client"
PKG_URL="https://files.pythonhosted.org/packages/e6/30/fba0d96b4b5fbf5948ed3f4681f7da2f9f64512e1d303f94b4cc174c24a5/websocket_client-${PKG_VERSION}.tar.gz"
PKG_SOURCE_DIR="websocket_client-${PKG_VERSION}"
PKG_DEPENDS_TARGET="toolchain Python3 setuptools:host"
PKG_LONGDESC="WebSocket client for the optional webOS display control in CB1 Remote."
PKG_TOOLCHAIN="python"

post_makeinstall_target() {
  python_remove_source
}
