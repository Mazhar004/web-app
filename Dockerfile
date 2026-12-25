# syntax=docker/dockerfile:1

# =============================================================================
# Stage 1 — Build the Tailwind v4 CSS bundle.
# The design system is CSS-first: config + @source globs live in
# assets/css/app.css and point at ../../templates and ../../apps. Those trees
# MUST be present here so the Tailwind CLI can scan them for class names;
# otherwise the emitted assets/dist/app.css would be missing utilities.
# =============================================================================
FROM node:26-slim AS css

WORKDIR /build

# Cache the locked build dependencies until either manifest changes.
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts

# Sources the CSS build needs: the stylesheet plus every tree it scans.
COPY assets/css ./assets/css
COPY templates ./templates
COPY apps ./apps

# Produces ./assets/dist/app.css (minified) via the package.json script.
RUN npm run build:css


# =============================================================================
# Stage 2 — Python runtime.
# =============================================================================
FROM python:3.15-slim AS runtime

# Predictable, container-friendly Python behaviour.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_ENV=prod \
    PORT=8000

WORKDIR /app

# Install Python deps first (cached until requirements.txt changes).
COPY requirements.txt ./
RUN python -m pip install --upgrade pip==26.3.1 \
    && python -m pip install -r requirements.txt \
    && python -m pip check

# Copy only runtime code and public assets. Tailwind source stays in stage 1.
COPY manage.py ./
COPY config ./config
COPY apps ./apps
COPY templates ./templates
COPY assets/img ./assets/img
COPY assets/js ./assets/js

# Compiled CSS from the node stage (assets/dist is git-ignored / .dockerignored,
# so it is brought in here rather than via the COPY above).
COPY --from=css /build/assets/dist ./assets/dist

# Entrypoint: migrate -> collectstatic -> exec gunicorn.
COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh

# Run as an unprivileged user. Ownership is set so a runtime collectstatic can
# write staticfiles/ inside the image layer.
# /data holds the SQLite DB on a mounted volume; create it owned by appuser so
# the named volume inherits writable ownership on first initialization.
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /data \
    && chown -R appuser:appuser /app /data
USER appuser

EXPOSE 8000

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
