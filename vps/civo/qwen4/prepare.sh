#!/usr/bin/env bash
set -euo pipefail

runner_root="${QWEN4_RUNNER_ROOT:-$HOME/.local/share/qwen4-q5-ik}"
model_dir="$HOME/models/qwen4-openuncensored"
runner_repo=https://github.com/ikawrakow/ik_llama.cpp.git
runner_revision=0ca5f15b31c296215f49ed1f48c98bb59b9382ef
model_repo=https://huggingface.co/Abiray/Qwen4-35B-A3B-Uncensored-abliterated-i1-GGUF

fetch_model() {
    local name=$1 revision=$2 size=$3 digest=$4 destination part
    destination="$model_dir/$name"
    part="$destination.part"
    if [[ -f "$destination" ]]; then
        printf '%s  %s\n' "$digest" "$destination" | sha256sum --check
        return
    fi
    if [[ ! -f "$part" || $(stat -c %s "$part") != "$size" ]]; then
        curl --fail --location --retry 4 --continue-at - \
            --output "$part" "$model_repo/resolve/$revision/$name"
    fi
    if [[ $(stat -c %s "$part") != "$size" ]]; then
        printf 'Unexpected size for %s. The partial file was kept.\n' "$name" >&2
        return 1
    fi
    printf '%s  %s\n' "$digest" "$part" | sha256sum --check
    mv -- "$part" "$destination"
}

case "${1:-}" in
    build)
        source_dir="$runner_root/source"
        if [[ ! -e "$source_dir/.git" ]]; then
            git init "$source_dir"
        fi
        if ! git -C "$source_dir" rev-parse --verify HEAD >/dev/null 2>&1; then
            git -C "$source_dir" fetch --depth=1 "$runner_repo" "$runner_revision"
            git -C "$source_dir" checkout --detach FETCH_HEAD
        fi
        if [[ $(git -C "$source_dir" rev-parse HEAD) != "$runner_revision" \
            || -n $(git -C "$source_dir" status --porcelain --untracked-files=no) ]]; then
            printf 'Use a clean runner checkout at %s.\n' "$runner_revision" >&2
            exit 1
        fi
        cmake -S "$source_dir" -B "$runner_root/build" \
            -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON -DGGML_BLAS=OFF \
            -DGGML_CUDA=OFF -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF \
            -DLLAMA_BUILD_EXAMPLES=ON -DLLAMA_BUILD_SERVER=ON
        cmake --build "$runner_root/build" --target llama-server --parallel "${BUILD_JOBS:-6}"
        ;;
    models)
        mkdir -p "$model_dir"
        exec 9>"$model_dir/.download.lock"
        flock -n 9
        fetch_model Qwen4-35B-A3B-Uncensored-i1-Q5_K_M.gguf \
            f9ebb3e9b658c49927a4b7b45891cf0bc307ef2c 40877348704 \
            f1fc07294c87a4e72da469a3f390960d71e7425824d47249b3b1ac007c4e9319
        fetch_model mmproj-Qwen4-35B-A3B-Uncensored-BF16.gguf \
            9ef94367bf7e043ce53960a144c55015f6e3777f 902822656 \
            a721a75ca87c96335e17dc0fb2d791a4c2d6e27b19a0ea21eda986758a15fc32
        ;;
    *)
        printf 'Usage: %s {build|models}\n' "$0" >&2
        exit 2
        ;;
esac
