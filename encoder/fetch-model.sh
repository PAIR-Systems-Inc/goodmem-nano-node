#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p model
revision=389b9f64be5aa4ae7a6bc6fe95ef20ce485ae5da
for asset in config.json tokenizer.json model.safetensors; do
    curl --fail --location --retry 2 --silent --show-error "https://huggingface.co/minishlab/potion-base-2M/resolve/$revision/$asset" -o "model/$asset"
done
sha256sum -c model.sha256
