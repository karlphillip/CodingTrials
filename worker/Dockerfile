FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends g++ python3 \
    && rm -rf /var/lib/apt/lists/*
COPY run.py /opt/run.py
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["/usr/bin/python3", "-I", "-B", "/opt/run.py"]
