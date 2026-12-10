#!/usr/bin/env bash
# Fetch the external test/benchmark sources at pinned commits (not vendored).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p third_party
if [ ! -d third_party/riscv-tests/.git ] && [ ! -L third_party/riscv-tests ]; then
  git clone -q https://github.com/riscv-software-src/riscv-tests.git third_party/riscv-tests
  git -C third_party/riscv-tests checkout -q 5cb0e0fb635eb5d5507850b5b7b9aaf807bc9040
  git -C third_party/riscv-tests submodule update -q --init env
fi
if [ ! -d third_party/coremark/.git ] && [ ! -L third_party/coremark ]; then
  git clone -q https://github.com/eembc/coremark.git third_party/coremark
  git -C third_party/coremark checkout -q 1f483d5b8316753a742cbf5590caf5bd0a4e4777
fi
echo "third_party ready"
