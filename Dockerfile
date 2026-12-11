FROM python:3.12-slim
RUN useradd --system --uid 10001 --home-dir /app broker && mkdir /data && chown broker /data
WORKDIR /app
COPY broker broker
COPY config config
RUN pip install --no-cache-dir pyyaml==6.0.2
USER broker
EXPOSE 8080
CMD ["python", "-m", "broker"]
