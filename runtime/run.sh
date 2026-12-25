#!/bin/bash
# 作業環境の準備と、手での確認。作る・消すは管理役（manager/）に頼む
#   run.sh build [種類] | start | web | stop | list | up 名前 | exec 名前 コマンド… | down 名前
set -euo pipefail; cd "$(dirname "$0")"
# コンテナを動かす場所。colima は専用の仮想マシン、desktop は Docker Desktop。指定がなければ、専用の仮想マシンが作ってあれば colima にする（dev.mjs と tests/where.py も同じ決め方）
P="${FILEDESK_PROFILE:-filedesk}"; [[ "$P" =~ ^[A-Za-z0-9_-]+$ ]] || { echo "FILEDESK_PROFILE の形が正しくありません" >&2; exit 1; }
RT="${FILEDESK_RUNTIME:-$([ -d "$HOME/.colima/$P" ] && echo colima || echo desktop)}"
export DOCKER_CONFIG="$HOME/.config/filedesk/docker"; mkdir -p "$DOCKER_CONFIG"
case "$RT" in   # RELAY は AI への中継（コンテナから見た Mac の IP アドレス:ポート）、NET と WNET は作業環境と Web アプリのネットワーク
colima) export DOCKER_HOST="unix://$HOME/.colima/$P/docker.sock"; RELAY=192.168.5.2:8110; NET=bridge; WNET=bridge ;;
desktop) export DOCKER_HOST="unix://$HOME/.docker/run/docker.sock"; RELAY=192.168.65.254:8110; NET=filedesk; WNET=filedesk-web; BR=br-filedesk; WBR=br-filedesk-web
  [ -e "$DOCKER_CONFIG/config.json" ] || echo '{"cliPluginsExtraDirs":["/Applications/Docker.app/Contents/Resources/cli-plugins"]}' > "$DOCKER_CONFIG/config.json" ;;   # イメージの作成に使う buildx の場所
*) echo "FILEDESK_RUNTIME は colima か desktop にしてください" >&2; exit 1 ;;
esac
RELAY="${FILEDESK_RELAY:-$RELAY}"; [[ "$RELAY" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}:[0-9]{1,5}$ ]] || { echo "FILEDESK_RELAY の形が正しくありません" >&2; exit 1; }
I=qwen-workspace:dev; MI=qwen-manager:dev; M=qw-manager; AI=filedesk-app:dev; A=qw-web; APP=..   # Web アプリ（Next.js）は1つ上のフォルダ
# プロキシが必要な環境では、~/.config/filedesk/env に PROXY=http://… の形で書く（イメージの作成だけに使う）
PX="$(sed -n "s/^PROXY=//p" "$HOME/.config/filedesk/env" 2>/dev/null || true)"
# 通信の規則。作業環境から出られるのは AI への中継だけにし、ほかへの通信は断る
# colima: 専用の仮想マシンなので、すべてのコンテナに効かせる。仮想マシンを分けても、ほかのサービスには届いてしまうため
guard_colima() { colima ssh -p "$P" -- sudo sh -c '
  set -e; iptables -N QWEN 2>/dev/null || iptables -F QWEN
  iptables -A QWEN -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
  iptables -A QWEN -d '"${RELAY%:*}"' -p tcp --dport '"${RELAY#*:}"' -j RETURN
  iptables -A QWEN -j REJECT
  iptables -C DOCKER-USER -j QWEN 2>/dev/null || iptables -I DOCKER-USER -j QWEN
  iptables -N QWENIN 2>/dev/null || iptables -F QWENIN
  iptables -A QWENIN -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
  iptables -A QWENIN -j REJECT
  for i in docker0 br-+; do iptables -C INPUT -i $i -j QWENIN 2>/dev/null || iptables -I INPUT -i $i -j QWENIN; done
  mkdir -p /run/qwen; touch /run/qwen/guard.ok' </dev/null; }   # guard.ok はメモリ上。仮想マシンが再起動すると消え、規則がないまま作業環境を作れないようにする
# desktop: ほかの用途のコンテナと同居するので、専用のネットワーク（$NET と $WNET）だけに効かせ、Web アプリからはどこへもつなげない（受けた接続への返事だけ）。規則は仮想マシンの中に入れるので、このときだけ特権のあるコンテナを使う
net() {   # 名前 ブリッジの名前
  docker network inspect "$1" >/dev/null 2>&1 || docker network create -o com.docker.network.bridge.name="$2" -o com.docker.network.bridge.enable_icc=false "$1" >/dev/null
  [ "$(docker network inspect -f '{{index .Options "com.docker.network.bridge.name"}}' "$1")" = "$2" ] || { echo "ネットワーク $1 の設定が違います。docker network rm $1 のあと、やり直してください" >&2; exit 1; }
}
guard_desktop() {
  net "$NET" "$BR"; net "$WNET" "$WBR"
  docker run --rm --privileged --pid=host --network none -v /run/qwen:/run/qwen --entrypoint sh "$MI" -c '
  set -e; rm -f /run/qwen/guard.ok; nsenter -t 1 -m -n sh -c "$1"; touch /run/qwen/guard.ok' sh '
  set -e; iptables -N QWEN 2>/dev/null || iptables -F QWEN
  iptables -A QWEN -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
  iptables -A QWEN -d '"${RELAY%:*}"' -p tcp --dport '"${RELAY#*:}"' -j RETURN
  iptables -A QWEN -j REJECT
  iptables -C DOCKER-USER -i '"$BR"' -j QWEN 2>/dev/null || iptables -I DOCKER-USER -i '"$BR"' -j QWEN
  iptables -N QWENIN 2>/dev/null || iptables -F QWENIN
  iptables -A QWENIN -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
  iptables -A QWENIN -j REJECT
  iptables -C DOCKER-USER -i '"$WBR"' -j QWENIN 2>/dev/null || iptables -I DOCKER-USER -i '"$WBR"' -j QWENIN
  for i in '"$BR $WBR"'; do iptables -C INPUT -i $i -j QWENIN 2>/dev/null || iptables -I INPUT -i $i -j QWENIN; done' </dev/null; }   # guard.ok はメモリ上。Docker Desktop が再起動すると消え、規則がないまま作業環境を作れないようにする
call() { docker exec "$M" python3 -I /opt/manager.py call "$@"; }
find_id() { docker ps -a -f "label=qwen.owner=$1" -f label=qwen.role=work --format '{{.Label "qwen.id"}}'; }
c="${1:-}"; T="${2:-}"
case "$c" in up|exec|down) n="${2:?名前を指定してください}"; [[ "$n" =~ ^[a-z0-9]{1,20}$ ]] || { echo "名前は英小文字と数字だけ" >&2; exit 1; } ;; esac
case "$c" in
build)   # 続けて workspace・manager・web のどれかを書くと、それだけを作る。3つは互いに関係がないので同時に作る
  ps=(); for x in "$I workspace" "$MI manager" "$AI $APP"; do set -- $x; k="${1#qwen-}"; k="${k%:dev}"; [ "$1" != "$AI" ] || k=web
    [ -z "$T" ] || [ "$T" = "$k" ] || continue
    m=(); [ "$k" != workspace ] || m=(--build-arg "MODEL_ID=${MODEL_ID:-}" --build-arg "MODEL_NAME=${MODEL_NAME:-}" --build-arg "MODEL_CONTEXT=${MODEL_CONTEXT:-}")
    docker build -q --network host ${m[@]+"${m[@]}"} --build-arg HTTP_PROXY=$PX --build-arg HTTPS_PROXY=$PX --build-arg http_proxy=$PX --build-arg https_proxy=$PX -t "$1" "$2" & ps+=($!)
  done; [ "${#ps[@]}" -gt 0 ] || { echo "workspace、manager、web のどれかを指定してください" >&2; exit 1; }
  for p in "${ps[@]}"; do wait "$p"; done ;;
start)
  echo "動かす場所: $RT"; (cd / && "guard_$RT"); docker rm -f "$A" "$M" >/dev/null 2>&1 || true
  # 管理役にはネットワークがない。Docker を操作できるので、窓口のソケットは Web アプリだけに渡す。自動の再起動はしない（規則を入れてから起動するため）
  docker run -d --name "$M" --network none --read-only --cap-drop ALL --cap-add CHOWN --cap-add DAC_OVERRIDE --cap-add FOWNER --security-opt no-new-privileges --memory 256m --pids-limit 100 \
    --log-opt max-size=1m --log-opt max-file=3 --restart no -e RELAY="$RELAY" -e NET="$NET" ${LIMIT:+-e LIMIT=$LIMIT} -v /run/qwen:/run/qwen -v /var/run/docker.sock:/var/run/docker.sock "$MI" >/dev/null
  for i in $(seq 50); do call GET /workspaces >/dev/null 2>&1 && break; [ "$i" = 50 ] && { docker logs "$M" >&2; exit 1; }; sleep 0.2; done ;;
web)   # Web アプリ。この Mac の 127.0.0.1:8120 だけで待ち受ける。名前の問い合わせは Docker が代わりに外へ出し、通信の規則が効かないので、--dns で止める
  docker exec "$M" test -e /run/qwen/guard.ok 2>/dev/null || { echo "通信先を絞る規則が入っていません。先に run.sh start を実行してください" >&2; exit 1; }
  docker rm -f "$A" >/dev/null 2>&1 || true
  docker run -d --name "$A" --network "$WNET" --dns 127.0.0.1 --user 1700:1500 -p 127.0.0.1:8120:8120 --read-only --cap-drop ALL --security-opt no-new-privileges --memory 512m --memory-swap 512m --pids-limit 200 \
    --log-opt max-size=1m --log-opt max-file=3 --restart no -v /run/qwen:/run/qwen:ro ${IDLE:+-e FILEDESK_IDLE=$IDLE} ${AWAY:+-e FILEDESK_AWAY=$AWAY} "$AI" >/dev/null ;;
stop) docker rm -f "$A" "$M" >/dev/null 2>&1 || true ;;
list) call GET /workspaces ;;
up) o="$(call POST /workspaces "{\"owner\":\"$n\"}")" || { echo "$o" >&2; exit 1; } ;;   # 成功したときの返事にはパスワードがあるので、画面に出さない
exec) shift 2; i="$(find_id "$n")"; exec docker exec -i "qw-${i:?作業環境がありません}" "$@" ;;
down) i="$(find_id "$n")"; [ -z "$i" ] || call DELETE "/workspaces/$i" >/dev/null ;;
*) sed -n 2,3p "$0"; exit 1 ;;
esac
