FROM ghcr.io/bizcodepub/base-debian-python3:0.2.0 AS base

WORKDIR /app

# Copy only the built wheel (or tar.gz) and any runtime dependencies
# Enable BuildKit: export DOCKER_BUILDKIT=1 or podman build --build-arg BUILDKIT_INLINE_CACHE=1
COPY dist/aia_cli-*-py3-none-any.whl /app/
RUN pip install --break-system-packages /app/aia_cli-*-py3-none-any.whl

# # Install the wheel
# RUN pip install --upgrade pip && \
#     pip install aia_cli-0.0.108-py3-none-any.whl

# (Optional) Copy any other files needed at runtime
# COPY other_files /app/other_files

# Set entrypoint or default command if needed
CMD ["aia"]