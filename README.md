# ファイルデスク（試作）

ブラウザから Excel などのファイルを渡し、手元で動かす AI に作業を頼み、結果を受け取る Web アプリ。ファイルも依頼も、外部の AI サービスには送らない。

> [!WARNING]
> **試作です。ログインの機能がありません。** この Mac の中（`127.0.0.1`）だけで使い、LAN やインターネットには公開しないでください。AI の結果は、必ず人が確かめてから使ってください。

## 特長

- 利用者ごとに、使い捨ての作業環境（コンテナ）を作る。終了するか、しばらく使わないと、ファイルと会話ごと消す
- 作業環境にはネットワークがない。通信できるのは、中継を通した AI への依頼だけ
- Office ファイルの秘密度ラベル（Microsoft Purview）を、受け渡しのときに必ず確かめる。元のファイルと違うラベルでは渡さない
- openpyxl で失われるグラフ、図形、ピボットテーブルを元に戻す道具（`xl`）を備える

## しくみ

```
ブラウザ ─ Web アプリ ─┬─ 管理役 ─ Docker（作業環境を作る・消す）
                       └─ 作業環境（OpenCode、LibreOffice、Python）─ 中継 ─ AI サーバー
```

Web アプリ、管理役、作業環境は、Docker Desktop のコンテナとして動き、互いにソケットファイルでつながる。管理役は Docker を操作できるため、乗っ取られると、同じ Docker Desktop にあるほかのコンテナやデータも操作される。通信の規則は専用のネットワーク `filedesk` と `filedesk-web` だけに効き、ほかのコンテナの通信には影響しない。

## 必要なもの

- Apple シリコンの Mac（作業環境のイメージは arm64 用）
- [Docker Desktop](https://www.docker.com/products/docker-desktop/)、Node.js 24、[Caddy](https://caddyserver.com/)（中継の例を使う場合）
- OpenAI 互換の API（`/v1/chat/completions`）を持ち、ツール呼び出しに対応した AI サーバー

## 動かす

```bash
# 1. Docker Desktop を起動する（作業環境は1つにつき最大4GB を使う。メモリの割り当てに合わせて、下の LIMIT で人数を絞る）
open -a Docker

# 2. AI サーバーへの中継を動かす（動かしたままにする）
UPSTREAM=127.0.0.1:8100 caddy run --config runtime/relay/Caddyfile

# 3. 別のターミナルで、イメージを作って起動する
MODEL_ID=AIサーバーでのモデル名 runtime/run.sh build
runtime/run.sh start   # 通信の規則と管理役
runtime/run.sh web     # http://127.0.0.1:8120
```

止めるときは `runtime/run.sh stop`。`start` や `web` をやり直すと、利用中の作業環境は使えなくなる。Docker Desktop を再起動したときは、`start` からやり直す。

使っている AI の名前と接続の状態は、始めたあとの画面の下に出る。モデルのその他の設定は `runtime/workspace/opencode.json` で変える。

### 開発サーバー

```bash
npm ci
runtime/run.sh start
npm run dev            # http://localhost:3000
```

`runtime/run.sh web` の Web アプリとは同時に動かせない。

## 設定

`runtime/run.sh` に渡す環境変数:

| 名前 | 内容 | 指定しないとき |
|---|---|---|
| `FILEDESK_RELAY` | コンテナから見た中継の `IPアドレス:ポート` | `192.168.65.254:8110`（Docker Desktop から見た Mac） |
| `MODEL_ID` | AI サーバーでのモデルの名前。`build` のときに指定する | `opencode.json` のまま |
| `MODEL_NAME` | 画面に出すモデルの名前。`build` のときに指定する | `MODEL_ID` と同じ |
| `MODEL_CONTEXT` | モデルの文脈の長さ（トークン数）。`build` のときに指定する | `opencode.json` のまま |
| `LIMIT` | 同時に使える人数。`start` のときに指定する | 4 |
| `IDLE` | 使わないまま消すまでの秒数。`web` のときに指定する | 3600 |

イメージの作成にプロキシが必要なら、`~/.config/filedesk/env` に `PROXY=http://ホスト:ポート` と書く。

Web アプリが読む環境変数は `FILEDESK_HOSTS`（受け付ける接続先の名前。`,` 区切り）、`FILEDESK_IDLE`、`FILEDESK_RUN_DIR`。

## 確かめる

```bash
npx --no-install next typegen && npx --no-install tsc --noEmit
npm run lint
```

`start` と `web` のあと、利用中の人がいないときに次を動かす。`web-check.py` には openpyxl が必要。

```bash
cd runtime
python3 tests/isolation-check.py                       # 利用者どうしの分離。管理役と Web アプリを止めるので、終わったら web をやり直す
python3 tests/web-check.py                             # Web アプリの全体
./run.sh up test
./run.sh exec test python3 - < tests/workspace-check.py  # 使えることと、拒否されること
./run.sh exec test python3 - < tests/xl-test.py          # 道具 xl
./run.sh down test
```

モデルごとの結果の比較は [docs/model-check.md](docs/model-check.md) に残す。

## 主なファイル

- `app/`: 画面と受付（API）
- `lib/server/`: ファイルの受け渡し、秘密度ラベルの確認、利用の状態
- `proxy.ts`: 接続先の確認と CSP
- `runtime/run.sh`: イメージの作成、通信の規則、起動
- `runtime/manager/`: 管理役
- `runtime/workspace/`: 作業環境。`xl` は Excel の道具、`AGENTS.md` は AI への指示
- `runtime/relay/`: AI サーバーへの中継の例

## ライセンス

[MIT](LICENSE)
