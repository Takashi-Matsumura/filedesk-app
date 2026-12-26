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

Web アプリ、管理役、作業環境は、コンテナとして動き、互いにソケットファイルでつながる。コンテナを動かす場所は、次のどちらかを使う。

| | Colima（本番向け） | Docker Desktop（開発向け） |
|---|---|---|
| 仮想マシン | ファイルデスク専用 | ほかの用途のコンテナと共用 |
| 通信の規則 | 仮想マシンのすべてのコンテナに効く | 専用のネットワーク `filedesk` と `filedesk-web` だけに効く |
| 管理役が乗っ取られたとき | 専用の仮想マシンの中に限られる | ほかのコンテナやデータも操作される |

管理役は Docker を操作できるため、社内で使うときは、ほかの用途と共用しない Colima の仮想マシンで動かすこと。

## 必要なもの

- Apple シリコンの Mac（作業環境のイメージは arm64 用）
- [Colima](https://github.com/abiosoft/colima) と Docker CLI、または [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- Node.js 24、[Caddy](https://caddyserver.com/)（中継の例を使う場合）
- OpenAI 互換の API（`/v1/chat/completions`）を持ち、ツール呼び出しに対応した AI サーバー

## 動かす

```bash
# 1. コンテナを動かす場所を用意する（作業環境は1つにつき最大4GB を使う。メモリに合わせて、下の LIMIT で人数を絞る）
#    Colima: 専用の仮想マシンを作る（CPU とメモリは Mac に合わせる）
colima start -p filedesk --cpu 4 --memory 16 --disk 60 --mount none --activate=false
#    Docker Desktop: 起動するだけでよい
open -a Docker

# 2. AI サーバーへの中継を動かす（動かしたままにする）
UPSTREAM=127.0.0.1:8100 caddy run --config runtime/relay/Caddyfile

# 3. 別のターミナルで、イメージを作って起動する
MODEL_ID=AIサーバーでのモデル名 runtime/run.sh build
runtime/run.sh start   # 通信の規則と管理役
runtime/run.sh web     # http://127.0.0.1:8120
```

専用の仮想マシン（`~/.colima/filedesk`）があれば Colima、なければ Docker Desktop を使う。`start` のときに、どちらを使うかが表示される。両方あるときに Docker Desktop を使うには、すべてのコマンドに `FILEDESK_RUNTIME=desktop` を付ける。

止めるときは `runtime/run.sh stop`。`start` や `web` をやり直すと、利用中の作業環境は使えなくなる。仮想マシンや Docker Desktop を再起動したときは、`start` からやり直す。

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
| `FILEDESK_RUNTIME` | コンテナを動かす場所。`colima` か `desktop`（`npm run dev` と試験でも使う） | 専用の仮想マシンがあれば `colima`、なければ `desktop` |
| `FILEDESK_PROFILE` | Colima の仮想マシンの名前（`npm run dev` と試験でも使う） | `filedesk` |
| `FILEDESK_RELAY` | コンテナから見た中継の `IPアドレス:ポート` | Colima は `192.168.5.2:8110`、Docker Desktop は `192.168.65.254:8110`（どちらもコンテナから見た Mac） |
| `MODEL_ID` | AI サーバーでのモデルの名前。`build` のときに指定する | `opencode.json` のまま |
| `MODEL_NAME` | 画面に出すモデルの名前。`build` のときに指定する | `MODEL_ID` と同じ |
| `MODEL_CONTEXT` | モデルの文脈の長さ（トークン数）。`build` のときに指定する | `opencode.json` のまま |
| `LIMIT` | 同時に使える人数。`start` のときに指定する | 4 |
| `IDLE` | 使わないまま消すまでの秒数。`web` のときに指定する | 3600 |
| `AWAY` | 画面が閉じられたとみなすまでの秒数。まだ依頼していなければ、ここで消す。依頼したあとのものは、満員で始められない人がいて、この 3 倍がたち、受け取っていない結果がないときだけ消す。`web` のときに指定する | 300 |

イメージの作成にプロキシが必要なら、`~/.config/filedesk/env` に `PROXY=http://ホスト:ポート` と書く。

Web アプリが読む環境変数は `FILEDESK_HOSTS`（受け付ける接続先の名前。`,` 区切り）、`FILEDESK_IDLE`、`FILEDESK_AWAY`、`FILEDESK_RUN_DIR`。

## 確かめる

```bash
npx --no-install next typegen && npx --no-install tsc --noEmit
npm run lint
node runtime/tests/ui-check.mjs     # 答えの表示と ZIP。Node.js 22.18 以降で動かす
node runtime/tests/tidy-check.mjs   # 閉じられた作業環境の片付け。コンテナは使わない。同じフォルダの開発サーバは先に止める
```

`start` と `web` のあと、利用中の人がいないときに次を動かす。`web-check.py` には openpyxl が必要。

```bash
cd runtime
python3 tests/isolation-check.py                       # 利用者どうしの分離。管理役と Web アプリを止めるので、終わったら web をやり直す
python3 tests/web-check.py                             # Web アプリの全体
./run.sh up test
./run.sh exec test python3 - < tests/workspace-check.py  # 使えることと、拒否されること
./run.sh exec test python3 - < tests/xl-test.py          # 道具 xl
./run.sh exec test python3 - < tests/preview-test.py     # プレビュー
docker run --rm -i --network none --tmpfs /work:uid=1000 --entrypoint python3 qwen-workspace:dev - < tests/proof-test.py   # 「検算済み」の印と注意
./run.sh down test
```

`isolation-check.py` の、仮想マシンのファイルに目印が残らないことの確認は、Colima でだけ行う。

AI の答えの正しさは、[検証問題](bench/README.md)で調べる。Gemma 4 12B での検証の記録は [docs/model-check.md](docs/model-check.md) に、そこから分かったことと本番での再検証の手順は[テクニカルレポート](docs/technical-report.md)にある。

## 主なファイル

- `app/`: 画面と受付（API）
- `lib/server/`: ファイルの受け渡し、秘密度ラベルの確認、利用の状態
- `proxy.ts`: 接続先の確認と CSP
- `runtime/run.sh`: イメージの作成、通信の規則、起動
- `runtime/manager/`: 管理役
- `runtime/workspace/`: 作業環境。`xl` は Excel の道具、`preview.py` は受け取る前の表示、`AGENTS.md` は AI への指示
- `runtime/relay/`: AI サーバーへの中継の例
- `bench/`: 検証問題と自動採点（開発用。本番のイメージには入らない）

## ライセンス

[MIT](LICENSE)
