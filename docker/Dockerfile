# Matches tf's test image (tests/docker/Dockerfile there): same base, tools and browser, so its size and load time match.
FROM node:24-trixie-slim
RUN apt-get update \
  && apt-get install -y --no-install-recommends ca-certificates fd-find g++ git just make python3 ripgrep \
  && rm -rf /var/lib/apt/lists/*
ENV PNPM_HOME=/opt/pnpm
ENV COREPACK_HOME=/opt/corepack
ENV PATH=$PNPM_HOME/bin:$PNPM_HOME:$PATH
ENV HOME=/tmp/home
RUN corepack enable \
  && corepack install --global pnpm@12.16.1 \
  && mkdir -p /tmp/warm && cd /tmp/warm && echo '{"scripts":{"warm":"true"}}' > package.json && pnpm run warm \
  && rm -rf /tmp/warm \
  && chmod -R a+rX /opt/corepack
RUN chmod -R a+rwX /tmp/node-compile-cache || true
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright
RUN HOME=/root pnpm dlx playwright-core@1.65.2 install --with-deps --only-shell chromium \
  && rm -rf /var/lib/apt/lists/* /root/.cache /root/.local \
  && chmod -R a+rX /opt/ms-playwright
