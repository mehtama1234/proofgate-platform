# Run the Rattle + AnTT Formal Verification Lab inside x86-64 Linux Docker
# Prerequisite: Docker Desktop running (start Docker Desktop, then run this script).

$ErrorActionPreference = "Stop"
$LabRoot = Split-Path -Parent $PSScriptRoot

Write-Host "[1/4] Checking Docker engine..."
docker info --format "{{.OSType}} {{.Architecture}} CPUs={{.NCPU}} Mem={{.MemTotal}}"

Write-Host "[2/4] Building Linux AnTT lab image (ubuntu:24.04 + rust nightly-2026-08-15)..."
docker build -t rattle-antt-lab "$PSScriptRoot"

Write-Host "[3/4] Bootstrapping AnTT proof checker inside Linux container (named volume for native ext4 speed)..."
docker run --rm -it `
  -v rattle-linux-workspace:/workspace `
  -v "${LabRoot}\verified-ringbuf\standalone-proof:/proofs-ringbuf:ro" `
  -v "${LabRoot}\verified-codec\standalone-proof:/proofs-codec:ro" `
  -v "${LabRoot}\verified-escrow\standalone-proof:/proofs-escrow:ro" `
  -e CARGO_PROFILE_RELEASE_LTO=thin `
  -e CARGO_PROFILE_RELEASE_CODEGEN_UNITS=8 `
  rattle-antt-lab bash -lc '
    set -euo pipefail
    if [ ! -d /workspace/rattle/.git ]; then
      git clone --depth 1 https://github.com/anthropics/rattle.git /workspace/rattle
    fi
    if [ ! -x /workspace/rattle/antt/target/release/antt ]; then
      cd /workspace/rattle/antt
      time cargo build --release -p antt
    fi
    echo "=== [4/4] Running AnTT Cubical Kernel on verified_ringbuf + verified_codec + verified_escrow ==="
    cd /proofs-ringbuf && time /workspace/rattle/antt/target/release/antt check --no-cache src
    cd /proofs-codec   && time /workspace/rattle/antt/target/release/antt check --no-cache src
    cd /proofs-escrow  && time /workspace/rattle/antt/target/release/antt check --no-cache src
    echo "=== SUCCESS: All RingBuf, Codec & Escrow proofs accepted by AnTT kernel! ==="
  '
