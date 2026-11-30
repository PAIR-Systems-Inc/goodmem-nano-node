#!/bin/bash
set -eu
cd "$(dirname "$0")"
ram=${1:-1024}
shift || true
exec qemu-system-x86_64 -enable-kvm -cpu host -smp 1 -m "$ram" -nographic -no-reboot -monitor none -kernel root/boot/vmlinuz-virt -initrd root/boot/nano-initrd -append 'root=/dev/vda rootfstype=ext4 rw modules=virtio_blk,ext4 console=ttyS0 quiet init=/sbin/nano-init panic=1' -drive file=base.raw,format=raw,if=virtio -nic user,model=virtio-net-pci,restrict=on,hostfwd=tcp:127.0.0.1:${NANO_PORT:-29490}-:9090 "$@"
