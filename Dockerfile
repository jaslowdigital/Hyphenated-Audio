# Run Hyphenated-Audio as a website:
#   docker build -t hyphenated-audio .
#   docker run -p 7860:7860 -e STEMFORGE_PASSWORD=choose-one -v "$PWD/output:/app/output" hyphenated-audio
FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt requirements-separation.txt ./
ARG WITH_SEPARATION=1
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir --no-deps basic-pitch \
    && if [ "$WITH_SEPARATION" = "1" ]; then pip install --no-cache-dir -r requirements-separation.txt; fi

COPY . .
ENV GRADIO_ANALYTICS_ENABLED=False \
    STEMFORGE_HOST=0.0.0.0
EXPOSE 7860
CMD ["python", "app.py", "--no-browser"]
