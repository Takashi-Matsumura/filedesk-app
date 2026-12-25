# 管理役のイメージ。Docker を操作できるのはこのプログラムだけにする
FROM ubuntu:24.04
RUN apt-get update -q && apt-get install -y -q --no-install-recommends python3-minimal libpython3-stdlib tini && rm -rf /var/lib/apt/lists/*
COPY manager.py /opt/manager.py
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENTRYPOINT ["tini", "--", "python3", "-I", "/opt/manager.py"]
