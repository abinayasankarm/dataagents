# syntax=docker/dockerfile:1.7

# Base stage - shared OS + Python + PDM + SSH server foundation
FROM python:3.11-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PDM_CHECK_UPDATE=false \
    PDM_VENV_IN_PROJECT=1 \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8

# Build toolchain (torch / pandas fallback wheels), git (VCS deps),
# SSH server, and a couple of QoL utilities.
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        ca-certificates \
        curl \
        git \
        libgomp1 \
        openssh-server \
        procps \
        tar \
        tini \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "pdm>=2.19"

# Create non-root user and setup SSH server
RUN useradd -m -s /bin/bash appuser \
    && mkdir -p /var/run/sshd /home/appuser/.ssh \
    && chmod 700 /home/appuser/.ssh \
    && chown -R appuser:appuser /home/appuser/.ssh \
    && ssh-keygen -A \
    && sed -i 's/^#\?PasswordAuthentication.*/PasswordAuthentication yes/' /etc/ssh/sshd_config \
    && sed -i 's/^#\?PubkeyAuthentication.*/PubkeyAuthentication yes/' /etc/ssh/sshd_config

# Create and set workspace permissions for appuser
RUN mkdir -p /workspace && chown -R appuser:appuser /workspace
WORKDIR /workspace
USER appuser

# Copy only dependency metadata first so the heavy install layer is cached
# until pyproject.toml / pdm.lock actually change.
COPY pyproject.toml pdm.lock README.md ./

# Dev stage 
FROM base AS dev

# Install ALL deps from the lockfile, but not the project itself yet.
RUN pdm install --frozen-lockfile --no-self

COPY src/ ./src/
COPY config/ ./config/
COPY tests/ ./tests/

# Install the project (editable by default so bind-mounted edits are live).
RUN pdm install --frozen-lockfile

# Dev SSH password - override with `--build-arg DEV_SSH_PASSWORD=...`.
ARG DEV_SSH_PASSWORD=devpass
RUN echo "appuser:${DEV_SSH_PASSWORD}" | chpasswd

# Make the project venv the default for interactive SSH sessions.
ENV PATH="/workspace/.venv/bin:${PATH}"
RUN printf '%s\n' \
        'source /workspace/.venv/bin/activate 2>/dev/null || true' \
        'cd /workspace' \
        >> /home/appuser/.bashrc

EXPOSE 22
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["/usr/sbin/sshd", "-D", "-e"]

#Prod Stage Production Only
FROM base AS prod

RUN pdm install --prod --frozen-lockfile --no-self

COPY src/ ./src/
COPY config/ ./config/

RUN pdm install --prod --frozen-lockfile --no-editable

ENV PATH="/workspace/.venv/bin:${PATH}"
RUN printf '%s\n' \
        'source /workspace/.venv/bin/activate 2>/dev/null || true' \
        'cd /workspace' \
        >> /home/appuser/.bashrc

EXPOSE 22
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["/usr/sbin/sshd", "-D", "-e"]
