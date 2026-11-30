#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
ram=${1:-256}
port=${NANO_PORT:-29490}
# Snapshot mode keeps the distribution image pristine. An explicit overlay persists writes.
disk=zram.qcow2
options=(-snapshot)
if [[ -n ${NANO_OVERLAY:-} ]]; then
    if [[ ! -e "$NANO_OVERLAY" ]]; then
        qemu-img create -q -f qcow2 -F qcow2 -b "$PWD/$disk" "$NANO_OVERLAY"
    fi
    disk="$NANO_OVERLAY"
    options=()
fi
exec qemu-system-x86_64 -enable-kvm -cpu host -smp 1 -m "$ram" \
    -nographic -monitor none -no-reboot -kernel ../vm/vmlinuz-virt -initrd ../vm/nano-initrd \
    -append 'root=/dev/vda rootfstype=ext4 rw modules=virtio_blk,ext4 console=ttyS0 quiet init=/sbin/nano-init panic=1' \
    -drive "file=$disk,format=qcow2,if=virtio" "${options[@]}" \
    -nic "user,model=virtio-net-pci,restrict=on,hostfwd=tcp:127.0.0.1:$port-:9090"
