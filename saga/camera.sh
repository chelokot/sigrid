#!/bin/bash
set -e
lsmod | grep -q "^v4l2loopback " && exit
LOOPBACK=0.15.4
KERNEL=$(uname -r)
HOME_OF_MODULE="$HOME/.cache/sigrid-camera/$KERNEL"
MODULE="$HOME_OF_MODULE/v4l2loopback.ko"
if [ ! -f "$MODULE" ]; then
  BUILD=$(mktemp -d "$HOME/.cache/sigrid-build.XXXXXX")
  trap 'rm -rf "$BUILD"' EXIT
  RELEASE=${KERNEL%.*} ARCH=${KERNEL##*.}
  curl -fsSL "https://kojipkgs.fedoraproject.org/packages/kernel/${RELEASE%%-*}/${RELEASE#*-}/$ARCH/kernel-devel-$KERNEL.rpm" -o "$BUILD/devel.rpm"
  curl -fsSL "https://github.com/umlaeute/v4l2loopback/archive/refs/tags/v$LOOPBACK.tar.gz" | tar xz -C "$BUILD"
  podman exec --user "$USER" -w "$BUILD" dev sh -c "rpm2cpio devel.rpm | cpio -idm --quiet && make -s -C usr/src/kernels/$KERNEL M=$BUILD/v4l2loopback-$LOOPBACK modules"
  mkdir -p "$HOME_OF_MODULE"
  cp "$BUILD/v4l2loopback-$LOOPBACK/v4l2loopback.ko" "$MODULE"
fi
lsmod | grep -q '^videodev ' || pkexec modprobe videodev
lsmod | grep -q '^v4l2loopback ' || ${ROOT:-pkexec} insmod "$MODULE" devices=1 video_nr=9 card_label=Sigrid exclusive_caps=1
