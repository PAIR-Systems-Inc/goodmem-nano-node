#!/usr/bin/env bash
set -euo pipefail
project=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
echo "Build directory: $work"
cp "$project"/build/{guest-init,boot.sh,make-base.sh} "$work/"
mkdir "$work"/{alpine,encoder}
cp "$project"/encoder/{Dockerfile,encoder.py,fetch-model.sh,model.sha256} "$work/encoder/"
"$work/encoder/fetch-model.sh"
docker build -t goodmem-nano-potion:2m "$work/encoder"
cd "$work"
builder=$(docker create --entrypoint /bin/sh docker:27-dind -ec 'apk add --no-cache linux-virt mkinitfs e2fsprogs && mkinitfs -F "ata base ext4 virtio" -o /boot/nano-initrd $(ls /lib/modules | head -1)')
trap 'docker rm -v "$builder" >/dev/null' EXIT
docker start -a "$builder"
docker export "$builder" | tar --no-same-owner --exclude='dev/*' --exclude='usr/local/libexec/docker/cli-plugins' -xf - -C alpine
for ref in ghcr.io/pair-systems-inc/goodmem/server:v1.0.332 pgvector/pgvector:0.8.1-pg17; do
    docker image inspect "$ref" >/dev/null 2>&1 || docker pull "$ref"
done
./make-base.sh "$work/alpine" | tee provisioning.log
grep -q NANO_BASE_READY provisioning.log
e2image -ra base.raw allocated.raw
mkdir vm
qemu-img convert -f raw -O qcow2 -c -o compression_type=zstd allocated.raw vm/node.qcow2
cp root/boot/* vm/
qemu-img check vm/node.qcow2
echo "Rebuilt VM: $work/vm"
