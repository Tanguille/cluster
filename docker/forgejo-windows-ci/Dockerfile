# Forgejo runner job image for Windows-only Rust tests: cross-compiles with cargo-xwin, then runs
# the test exe in a throwaway Windows Server Core VM (QEMU/KVM) booted from the golden image.
# The workflow tags the image with the cargo-xwin version from the FROM line.
# Node LTS on the same Debian release (trixie) as the cargo-xwin base, for JavaScript actions.
FROM docker.io/library/node:26.15.0-trixie-slim@sha256:d1bc497dd8ceb2b022365a924f667bca16d1cfe64079911ede70f426a8346818 AS node

FROM docker.io/messense/cargo-xwin:0.24.2@sha256:62cdd6e8b73628c7de5c166dd94e044f81ad9fe91026914ffdb9ab14293c4257

# Pinned by VIctory's rust-toolchain.toml; baked in so jobs skip a toolchain download.
ARG RUST_TOOLCHAIN=1.100.1

# Unpinned on purpose: Debian drops superseded versions, and the digest-pinned base fixes the release.
# skipcq: DOK-DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates curl jq openssh-client qemu-system-x86 qemu-utils xorriso \
    && rm -rf /var/lib/apt/lists/*

# The MSVC CRT and Windows SDK otherwise download on every job's first cargo xwin call.
ENV XWIN_CACHE_DIR=/opt/xwin
RUN rustup toolchain install "${RUST_TOOLCHAIN}" --profile minimal \
        --component clippy,rustfmt --target x86_64-pc-windows-msvc \
    && rustup default "${RUST_TOOLCHAIN}" \
    && cargo xwin cache xwin \
    && rm -rf /usr/local/cargo/registry

# JavaScript actions such as actions/checkout run on the job container's node.
COPY --from=node /usr/local/bin/node /usr/local/bin/node

# win-test and build-golden source win-vm.sh from their own directory.
COPY --chmod=0644 win-vm.sh /usr/local/bin/win-vm.sh
COPY --chmod=0755 win-test.sh /usr/local/bin/win-test
COPY --chmod=0755 build-golden.sh /usr/local/bin/build-golden
