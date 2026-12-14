# SPDX-License-Identifier: GPL-2.0-only
# Copyright (C) 2023-present Team LibreELEC (https://libreelec.tv)

PKG_NAME="libplacebo"
PKG_VERSION="e2972fdd09adacd383656738d7d280f0cd84a761"
PKG_SHA256="2dc029b7686455054fb5e76dd8c084cbf4fa4159f33364c5b7f9afc8b3611811"
PKG_LICENSE="GPL-3.0-or-later"
PKG_SITE="https://code.videolan.org/videolan/libplacebo"
PKG_URL="https://github.com/haasn/libplacebo/archive/${PKG_VERSION}.tar.gz"
PKG_DEPENDS_TARGET="toolchain glad:host Jinja2:host"
PKG_DEPENDS_UNPACK="vulkan-headers"
PKG_LONGDESC="Reusable library for GPU-accelerated image/video processing primitives and shaders"
PKG_BUILD_FLAGS=""

CB1_PLACEBO_SOURCE_REPOSITORY="https://github.com/CroqueMr/libplacebo"
CB1_PLACEBO_SOURCE_COMMIT="5f00846ac146d6afd8dd024ca070230994913e89"
CB1_PLACEBO_SOURCE_SHA256="92f53ec7e5f5f83cd6e27d30cfc584ed3eb14452aa7a3ed56d69845b2949bb16"

if [ "${PROJECT}" = "Generic" ] && [ "${TARGET_ARCH}" = "x86_64" ]; then
  PKG_VERSION="7.387.0"
  # The pinned fork contains the equivalent CB1 shader and renderer patches.
  PKG_URL="${CB1_PLACEBO_SOURCE_REPOSITORY}/archive/${CB1_PLACEBO_SOURCE_COMMIT}.tar.gz"
  PKG_SOURCE_NAME="${PKG_NAME}-${CB1_PLACEBO_SOURCE_COMMIT}.tar.gz"
  PKG_SHA256="${CB1_PLACEBO_SOURCE_SHA256}"
  PKG_SKIP_PATCHES="yes"
fi

PKG_MESON_OPTS_TARGET="-Ddefault_library=shared \
                       -Dprefer_static=true \
                       -Dvulkan=disabled \
                       -Dvk-proc-addr=disabled \
                       -Dd3d11=disabled \
                       -Dglslang=disabled \
                       -Dshaderc=disabled \
                       -Dlcms=disabled \
                       -Ddovi=enabled \
                       -Dlibdovi=disabled \
                       -Ddemos=false"

if [ "${OPENGLES_SUPPORT}" = "yes" ]; then
  PKG_DEPENDS_TARGET+=" ${OPENGLES}"
  PKG_MESON_OPTS_TARGET+=" -Dopengl=enabled -Dgl-proc-addr=enabled"
elif [ "${OPENGL_SUPPORT}" = "yes" ]; then
  PKG_DEPENDS_TARGET+=" ${OPENGL}"
  PKG_MESON_OPTS_TARGET+=" -Dopengl=enabled -Dgl-proc-addr=enabled"
else
  PKG_MESON_OPTS_TARGET+=" -Dopengl=disabled -Dgl-proc-addr=disabled"
fi

post_unpack() {
  if [ "${PKG_SKIP_PATCHES}" = "yes" ]; then
    patch --batch --forward --fuzz=0 -p1 -d "${PKG_BUILD}" < "${PKG_DIR}/cb1-v2-r130.patch" ||
      die "libplacebo V2 R1.3.0 overlay failed"
    patch --batch --forward --fuzz=0 -p1 -d "${PKG_BUILD}" < "${PKG_DIR}/cb1-studio-source-peak.patch" ||
      die "libplacebo Studio source peak overlay failed"
    patch --batch --forward --fuzz=0 -p1 -d "${PKG_BUILD}" < "${PKG_DIR}/cb1-dynamic-compression.patch" ||
      die "libplacebo dynamic highlight compression overlay failed"
    patch --batch --forward --fuzz=0 -p1 -d "${PKG_BUILD}" < "${PKG_DIR}/cb1-studio-dynamic-spline.patch" ||
      die "libplacebo Studio dynamic spline overlay failed"
    patch --batch --forward --fuzz=0 -p1 -d "${PKG_BUILD}" < "${PKG_DIR}/cb1-dynamic-compression-shoulder.patch" ||
      die "libplacebo CB1 dynamic compression shoulder overlay failed"
    patch --batch --forward --fuzz=0 -p1 -d "${PKG_BUILD}" < "${PKG_DIR}/cb1-lldv-source-black-offset.patch" ||
      die "libplacebo CB1 LLDV source-black overlay failed"
    patch --batch --forward --fuzz=0 -p1 -d "${PKG_BUILD}" < "${PKG_DIR}/cb1-lldv-mid-contrast.patch" ||
      die "libplacebo CB1 LLDV mid-contrast overlay failed"
    patch --batch --forward --fuzz=0 -p1 -d "${PKG_BUILD}" < "${PKG_DIR}/cb1-dynamic-adaptation-speed.patch" ||
      die "libplacebo CB1 adaptation speed overlay failed"
    patch --batch --forward --fuzz=0 -p1 -d "${PKG_BUILD}" < "${PKG_DIR}/cb1-studio-video-analyzer.patch" ||
      die "libplacebo CB1 Studio video analyzer overlay failed"
    patch --batch --forward --fuzz=0 -p1 -d "${PKG_BUILD}" < "${PKG_DIR}/cb1-st2094-fixed.patch" ||
      die "libplacebo CB1 fixed ST 2094-10 overlay failed"
    patch --batch --forward --fuzz=0 -p1 -d "${PKG_BUILD}" < "${PKG_DIR}/cb1-mastering-peak.patch" ||
      die "Could not apply the CB1 mastering-peak mapping overlay"
    patch --batch --forward --fuzz=0 -p1 -d "${PKG_BUILD}" < "${PKG_DIR}/cb1-fixed-sdr-gamut.patch" ||
      die "Could not apply the CB1 fixed SDR gamut overlay"
    patch --batch --forward --fuzz=0 -p1 -d "${PKG_BUILD}" < "${PKG_DIR}/cb1-dynamic-expansion.patch" ||
      die "libplacebo CB1 dynamic highlight expansion overlay failed"
    patch --batch --forward --fuzz=0 -p1 -d "${PKG_BUILD}" < "${PKG_DIR}/cb1-expansion-output-bound.patch" ||
      die "libplacebo CB1 expansion output bound overlay failed"
  fi
}

pre_configure_target() {
  # Normalize __FILE__ and debug paths; do not change rendering or optimization flags.
  export TARGET_CFLAGS+=" -I$(get_build_dir vulkan-headers)/include -ffile-prefix-map=${ROOT}=/usr/src/libreelec"
  export TARGET_CXXFLAGS+=" -ffile-prefix-map=${ROOT}=/usr/src/libreelec"
}

post_makeinstall_target() {
  sed 's/^Libs:.*-lplacebo/& -lstdc++/' -i ${INSTALL}/usr/lib/pkgconfig/libplacebo.pc
}
