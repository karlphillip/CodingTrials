FROM debian:bookworm-slim
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    g++ cmake ninja-build python3 python3-numpy python3-opencv \
    && rm -rf /var/lib/apt/lists/*
COPY launch.py /opt/launch.py
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["/usr/bin/python3","-I","-B","/opt/launch.py"]
