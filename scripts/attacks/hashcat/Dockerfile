FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends hashcat pocl-opencl-icd ocl-icd-libopencl1 \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /tmp
ENTRYPOINT ["hashcat"]
