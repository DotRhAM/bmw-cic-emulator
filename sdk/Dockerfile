# syntax=docker/dockerfile:1.4
#
# bmw-cic-sh4-sdk -- QNX 6.3.2 SH-4 (SH7785) cross-build box for BMW CIC probes.
#
# The SDK's host tools are 32-bit i386 Linux ELF, so the whole build runs under
# a 32-bit Debian base.  On an arm64 host this needs emulation (Docker Desktop
# provides it); --platform pins the image to the 32-bit variant because a
# linux/amd64 base would be rejected by i386/debian.
#
# The SDK itself is NOT baked into the image: it is bind-mounted read-only at
# /sdk at run time and staged into /opt/QNXsdk inside the container by
# setup-sdk.sh.  The host tree is never written to.
FROM --platform=linux/386 i386/debian:bullseye

ENV DEBIAN_FRONTEND=noninteractive \
    QNX_HOST=/opt/QNXsdk/host/linux/x86 \
    QNX_TARGET=/opt/QNXsdk/target/qnx6 \
    QCC_CONF_PATH=/opt/QNXsdk/host/linux/x86/etc/qcc
ENV PATH=/opt/QNXsdk/host/linux/x86/usr/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

# `file` is only used to render elfcheck.txt; coreutils/sed ship in the base.
RUN apt-get update \
 && apt-get install -y --no-install-recommends file \
 && rm -rf /var/lib/apt/lists/*

COPY setup-sdk.sh build-in-container.sh /usr/local/bin/
RUN chmod 0755 /usr/local/bin/setup-sdk.sh /usr/local/bin/build-in-container.sh

WORKDIR /build
ENTRYPOINT ["/usr/local/bin/build-in-container.sh"]
