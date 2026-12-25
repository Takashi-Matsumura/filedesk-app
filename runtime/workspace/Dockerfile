# 作業環境のイメージ。1人に1つ起動し、終わったら消す。ネットワークなしで動かす（run.sh）
FROM ubuntu:24.04
ARG VER=2.5.1
ARG SUM=6afc1b953127381518082622e338aec53d4f11f4840d99c3123e3b8845f23372
RUN apt-get update -q && DEBIAN_FRONTEND=noninteractive apt-get install -y -q --no-install-recommends \
      ca-certificates curl git ripgrep socat tini unzip \
      python3-openpyxl python3-pandas python3-xlrd python3-docx python3-pil \
      libreoffice-calc-nogui libreoffice-writer-nogui libreoffice-impress-nogui poppler-utils fonts-noto-cjk \
 && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL --retry 3 -o /tmp/o.tgz https://github.com/anomalyco/opencode/releases/download/v$VER/opencode-linux-arm64.tar.gz \
 && echo "$SUM  /tmp/o.tgz" | sha256sum -c --quiet && tar -xzf /tmp/o.tgz -C /usr/local/bin opencode && rm /tmp/o.tgz
# Ubuntu 版の openpyxl 3.1.2 は、更新日時を「…+00:00Z」と誤って書き、Excel が修復の警告を出す。直したうえで、正しく書けることを確かめる
RUN F=/usr/lib/python3/dist-packages/openpyxl/packaging/core.py && grep -q 'value.isoformat(timespec="seconds")' $F \
 && sed -i 's/value\.isoformat(timespec="seconds")/value.replace(tzinfo=None).isoformat(timespec="seconds")/' $F \
 && python3 -c 'import io, re, zipfile, openpyxl; b = io.BytesIO(); openpyxl.Workbook().save(b); x = zipfile.ZipFile(b).read("docProps/core.xml").decode(); assert len(re.findall(r">\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ<", x)) == 2, x'
RUN userdel -r ubuntu 2>/dev/null; useradd -u 1000 -m -d /home/worker -s /bin/bash worker
COPY opencode.json AGENTS.md /opt/qwen/opencode/
# AI サーバーでのモデルの名前、画面に出す名前、文脈の長さ（トークン数）。指定しないものは opencode.json のまま
ARG MODEL_ID=
ARG MODEL_NAME=
ARG MODEL_CONTEXT=
RUN python3 -c 'import json, sys; p = "/opt/qwen/opencode/opencode.json"; d = json.load(open(p)); m = d["providers"]["local"]["models"]["qwen4"]; i, n, c = sys.argv[1:]; \
 m.update({"modelID": i, "name": n or i} if i else {"name": n} if n else {}); c and m["limit"].update(context=int(c), output=min(m["limit"]["output"], int(c) // 4)); json.dump(d, open(p, "w"), ensure_ascii=False, indent=2)' "$MODEL_ID" "$MODEL_NAME" "$MODEL_CONTEXT"
COPY desk.py preview.py /opt/qwen/
COPY xl start.sh /usr/local/bin/
COPY fonts.conf /etc/fonts/local.conf
RUN chmod 644 /etc/fonts/local.conf && fc-cache -f
ENV LANG=C.UTF-8 TZ=Asia/Tokyo HOME=/home/worker PYTHONDONTWRITEBYTECODE=1 XDG_CONFIG_HOME=/opt/qwen \
    OPENCODE_DISABLE_MODELS_FETCH=1 OPENCODE_DISABLE_AUTOUPDATE=1 GIT_CONFIG_COUNT=2 \
    GIT_CONFIG_KEY_0=user.name GIT_CONFIG_VALUE_0=worker GIT_CONFIG_KEY_1=user.email GIT_CONFIG_VALUE_1=worker@localhost
USER 1000
WORKDIR /work
ENTRYPOINT ["tini", "-g", "--", "start.sh"]
