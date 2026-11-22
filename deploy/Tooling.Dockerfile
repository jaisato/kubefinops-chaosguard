FROM docker:29.0.2-cli AS docker
FROM ubuntu:24.04
ARG TARGETARCH
RUN apt-get update && apt-get install -y --no-install-recommends bash ca-certificates curl git unzip && rm -rf /var/lib/apt/lists/*
COPY --from=docker /usr/local/bin/docker /usr/local/bin/docker
RUN set -eux; \
    curl -fsSL "https://github.com/kubernetes-sigs/kind/releases/download/v0.30.0/kind-linux-${TARGETARCH}" -o /usr/local/bin/kind; \
    curl -fsSL "https://dl.k8s.io/release/v1.34.2/bin/linux/${TARGETARCH}/kubectl" -o /usr/local/bin/kubectl; \
    curl -fsSL "https://get.helm.sh/helm-v3.19.2-linux-${TARGETARCH}.tar.gz" | tar xz --strip-components=1 -C /usr/local/bin "linux-${TARGETARCH}/helm"; \
    curl -fsSL "https://github.com/opentofu/opentofu/releases/download/v1.11.8/tofu_1.11.8_linux_${TARGETARCH}.tar.gz" | tar xz -C /usr/local/bin tofu; \
    chmod +x /usr/local/bin/kind /usr/local/bin/kubectl
