#!/usr/bin/env bash
set -euo pipefail

: "${RUNTIME_DIRECTORY:?Start this launcher through the Qwen4 systemd unit}"
: "${LLAMA_API_KEY:?Set LLAMA_API_KEY in the service environment file}"
umask 077
install -d -m 0700 "$RUNTIME_DIRECTORY/slots"
printf '%s\n' "$LLAMA_API_KEY" > "$RUNTIME_DIRECTORY/api.key"
unset LLAMA_API_KEY

runner="${QWEN4_RUNNER_ROOT:-$HOME/.local/share/qwen4-q5-ik}/build/bin"
models="$HOME/models/qwen4-openuncensored"
export LD_LIBRARY_PATH="$runner${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "$runner/llama-server" \
    --model "$models/Qwen4-35B-A3B-Uncensored-i1-Q5_K_M.gguf" \
    --mmproj "$models/mmproj-Qwen4-35B-A3B-Uncensored-BF16.gguf" \
    --alias qwen4-35b-a3b-q5 --host 127.0.0.1 --port 8080 \
    --jinja --reasoning auto --ctx-size 131072 --parallel 1 \
    --threads 8 --threads-batch 8 --batch-size 1024 --ubatch-size 512 \
    --flash-attn on --cache-type-k q8_0 --cache-type-v q8_0 --indexer-cache-type-k f16 \
    --cache-ram 0 --ctx-checkpoints 1 --ctx-checkpoints-interval 0 --ctx-checkpoints-tolerance 8 \
    --gpu-layers 0 --no-mmap --defer-ple -rtr --spec-type mtp:n_max=2,p_min=0.0 \
    --api-key-file "$RUNTIME_DIRECTORY/api.key" --metrics --slot-save-path "$RUNTIME_DIRECTORY/slots/"
