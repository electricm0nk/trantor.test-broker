FROM python:3.12-slim
RUN useradd --system --uid 10001 --home-dir /app broker && mkdir /data && chown broker /data
RUN apt-get update && apt-get install -y --no-install-recommends openssh-client && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY broker broker
COPY config config
RUN pip install --no-cache-dir pyyaml==6.0.2
USER broker
EXPOSE 8080
CMD ["python", "-m", "broker"]
