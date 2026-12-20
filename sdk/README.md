# sdk -- the cross-build container

`Dockerfile` defines `bmw-cic-sh4-sdk:qnx632`, a 32-bit Debian box that builds for QNX 6.3.2 on SH-4. The QNX SDK itself is not in the
image and not in this repository: you provide it (see `docs/getting-started.md`) and it is bind-mounted read-only at `/sdk` when a build runs.

    docker build --platform linux/386 -t bmw-cic-sh4-sdk:qnx632 sdk/

`setup-sdk.sh` stages the mounted SDK inside the container; `build-in-container.sh` is the container's entry point.
Every `build.sh` under `car/` and `emulator/guest/` uses this image.
