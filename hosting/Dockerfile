# Hyphenated Music Studio on a server. Built and started by compose.yml in this folder.
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libsndfile1 git build-essential \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt requirements-separation.txt ./
RUN pip install --no-cache-dir uv && pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir --no-deps basic-pitch && pip install --no-cache-dir -r requirements-separation.txt
COPY LICENSE THIRD-PARTY-LICENSES.md music_studio.py ./
COPY assets assets
COPY stemforge stemforge
COPY scripts scripts
RUN useradd --create-home --uid 1000 studio && mkdir -p /data && chown -R studio /data /app
USER studio
# engines, songs and the login live outside the container, so updating it keeps them
ENV HYPHENATED_ENGINES=/data/engines HYPHENATED_SONGS=/data/songs HYPHENATED_LOGIN=/data/login.json \
    HYPHENATED_SEPARATION=/data/separation \
    UV_CACHE_DIR=/data/cache/uv UV_PYTHON_INSTALL_DIR=/data/python HF_HOME=/data/cache/huggingface UV_LINK_MODE=copy
VOLUME /data
CMD ["python", "music_studio.py", "--bind", "0.0.0.0"]
