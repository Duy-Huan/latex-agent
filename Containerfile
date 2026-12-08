# syntax=docker/dockerfile:1
# Rootless Podman / OCI Containerfile for LeafGit
# Note: Podman ignores HEALTHCHECK for OCI images; docker-compose.yml repeats it.
# Includes: Python 3.12+, Node.js 20+, dylantmoore/overleaf-cli, TeX Live (Overleaf-compatible), git, ripgrep

FROM fedora:41

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LEAFGIT_CONFIG_DIR=/home/leafgit/.config/leafgit \
    LEAFGIT_HOST=0.0.0.0 \
    LEAFGIT_PORT=8765

# Install Python, Node.js (for dylantmoore/overleaf-cli), Git, Ripgrep, and TeX Live
# Uses texlive-scheme-medium + IEEE/ACM/Elsevier/biblatex/biber (~1.8GB vs ~6GB for texlive-full)
RUN dnf -y install --setopt=install_weak_deps=False \
        python3 \
        python3-pip \
        nodejs \
        npm \
        git \
        ripgrep \
        curl \
        ca-certificates \
        texlive-scheme-medium \
        latexmk \
        texlive-xetex \
        texlive-luatex \
        texlive-biblatex \
        biber \
        texlive-ieeetran \
        texlive-acmart \
        texlive-elsarticle \
        texlive-algorithm2e \
        texlive-algorithmicx \
        texlive-booktabs \
        texlive-hyperref \
        texlive-pgf \
        texlive-standalone \
        texlive-subfig \
        texlive-xcolor \
        texlive-collection-fontsrecommended \
    && dnf clean all \
    && rm -rf /var/cache/dnf

# Install dylantmoore/overleaf-cli globally so `overleaf` is available in $PATH.
# Pinned because container/patch_overleaf_cli.py edits its source.
RUN npm install -g git+https://github.com/dylantmoore/overleaf-cli.git#3deb40f3b49ca4c80f41db95bd1cb216cafc6a4a \
    && npm cache clean --force
COPY container/patch_overleaf_cli.py /tmp/patch_overleaf_cli.py
RUN python3 /tmp/patch_overleaf_cli.py "$(npm root -g)/overleaf-cli" && rm /tmp/patch_overleaf_cli.py

# Create non-root user for rootless Podman execution
RUN useradd -m -u 1000 -s /bin/bash leafgit \
    && mkdir -p /app /workspace/papers /home/leafgit/.config/leafgit /home/leafgit/.config/overleaf-cli \
    && chown -R leafgit:leafgit /app /workspace /home/leafgit

# Install GitHub CLI and OpenSSH client in a separate layer to keep TeX Live cached
RUN dnf -y install --setopt=install_weak_deps=False \
        gh \
        git-lfs \
        openssh-clients \
    && git lfs install --system \
    && dnf clean all \
    && rm -rf /var/cache/dnf

WORKDIR /app

# Sign-in locations on the config volume (declared late to keep the TeX Live layer cached)
ENV NOTEBOOKLM_HOME=/home/leafgit/.config/leafgit/notebooklm \
    LEAFGIT_GIT_CREDENTIALS=/home/leafgit/.config/leafgit/git-credentials \
    GH_CONFIG_DIR=/home/leafgit/.config/leafgit/gh

# Install LeafGit Python package
COPY --chown=leafgit:leafgit pyproject.toml README.md ./
COPY --chown=leafgit:leafgit leafgit ./leafgit

RUN pip3 install --no-cache-dir --upgrade pip \
    && pip3 install --no-cache-dir '.[notebooklm]' 'notebooklm-py==0.8.7'

# Sign-ins live on the config volume, so they survive re-creating the container
RUN git config --system credential.helper "store --file=$LEAFGIT_GIT_CREDENTIALS"

USER leafgit

EXPOSE 8765

LABEL org.opencontainers.image.source="https://github.com/Duy-Huan/leafgit" \
      org.opencontainers.image.licenses="MIT"

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS -o /dev/null http://127.0.0.1:${LEAFGIT_PORT}/ || exit 1

CMD ["lgit", "ui", "--host", "0.0.0.0", "--port", "8765"]
