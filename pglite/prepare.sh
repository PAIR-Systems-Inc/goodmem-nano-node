#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
image=ghcr.io/pair-systems-inc/goodmem/server:v1.0.332
id=$(docker create "$image")
trap 'docker rm -v "$id" >/dev/null; rm -f "$work/goodmem-server.jar"; rmdir "$work"' EXIT
docker cp "$id:/app/goodmem-server.jar" "$work/goodmem-server.jar"
javac --release 21 -proc:none -cp "$work/goodmem-server.jar" Migrate.java
