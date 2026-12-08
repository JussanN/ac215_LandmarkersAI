# Shared local/CI deployment CLI environment. Build with the repository at /workspace.
FROM docker:29.7.2-cli AS dockercli
FROM gcr.io/google.com/cloudsdktool/google-cloud-cli:593.0.0-stable
COPY --from=dockercli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=dockercli /usr/local/libexec/docker/cli-plugins /usr/local/libexec/docker/cli-plugins
RUN apt-get update && apt-get install -y --no-install-recommends \
    google-cloud-cli-gke-gcloud-auth-plugin=593.0.0-0 python3 python3-pip curl dnsutils ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && python3 -m pip install --break-system-packages --no-cache-dir uv==0.13.9 \
    && arch=$(dpkg --print-architecture) \
    && curl -fsSL "https://dl.k8s.io/release/v1.36.1/bin/linux/${arch}/kubectl" -o /usr/local/bin/kubectl \
    && curl -fsSL "https://kind.sigs.k8s.io/dl/v0.33.0/kind-linux-${arch}" -o /usr/local/bin/kind \
    && chmod +x /usr/local/bin/kubectl /usr/local/bin/kind
WORKDIR /workspace
ENV UV_CACHE_DIR=/tmp/uv-cache
