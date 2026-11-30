#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
rootdir=${1:?Path to extracted Alpine Docker root filesystem}
test ! -e base.raw
mkdir -p root/boot media
cp "$rootdir/boot/vmlinuz-virt" "$rootdir/boot/nano-initrd" root/boot/
cp guest-init "$rootdir/sbin/nano-init"
docker save -o media/stack.tar ghcr.io/pair-systems-inc/goodmem/server:v1.0.332 pgvector/pgvector:0.8.1-pg17 goodmem-nano-potion:2m
xorriso -as mkisofs -quiet -iso-level 3 -R -o payload.iso media
truncate -s 4G base.raw
mkfs.ext4 -q -F -m 0 -d "$rootdir" base.raw
./boot.sh 2048 -drive file=payload.iso,format=raw,if=virtio,readonly=on
