
# SPDX-License-Identifier: Apache-2.0

# Sandbox image with the Salesforce CLI. node lands in /usr/local/bin, which
# matches the binaries in salesforce.yaml.
FROM nvcr.io/nvidia/base/ubuntu:24.04
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ca-certificates curl xz-utils \
 && curl -fsSL https://nodejs.org/dist/v22.21.1/node-v22.21.1-linux-x64.tar.xz | tar xJ -C /usr/local --strip-components=1 \
 && npm install -g @salesforce/cli \
 && npm cache clean --force && rm -rf /var/lib/apt/lists/*
ENV SF_DISABLE_TELEMETRY=true
