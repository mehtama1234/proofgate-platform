# Rattle + AnTT Formal Verification Lab Container (x86-64 Linux)
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
ENV RUSTUP_HOME=/usr/local/rustup
ENV CARGO_HOME=/usr/local/cargo
ENV PATH=/usr/local/cargo/bin:/workspace/rattle/antt/target/release:$PATH

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    ca-certificates \
    curl \
    git \
    python3 \
    ripgrep \
    && rm -rf /var/lib/apt/lists/*

# Install Rustup with the exact toolchain pinned by anthropics/rattle/antt/rust-toolchain.toml
RUN curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --default-toolchain nightly-2026-08-15 --profile minimal \
    && rustup component add rustfmt clippy

WORKDIR /workspace
