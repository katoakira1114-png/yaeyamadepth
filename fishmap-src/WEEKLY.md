# 魚マップの毎週の更新（Claude 用の手順）

毎週月曜 5 時台（日本時間）に Claude が行う作業。4 時台に GitHub Actions（`fishmap-harvest`）が
`fishmap-inbox` ブランチの `inbox/<日付>.json` に候補を書いているので、それを確かめて足す。

## 1. 候補を集める
0. `gh api repos/katoakira1114-png/yaeyamadepth/actions/workflows/fishmap-harvest.yml/runs?per_page=1` で今朝の実行を確かめ、
   動いていなければ `gh api -X POST .../actions/workflows/fishmap-harvest.yml/dispatches -f ref=main` で起動して終わるのを待つ。
1. `git fetch --depth 1 origin fishmap-inbox` して、最新の `inbox/*.json` を読む。`report` に `error` が続く情報源は
   `sources.json` で `enabled: false` にするか URL を直す。
2. 追加でさがす（Actions では拾えないもの）:
   - WebSearch（standard）で「石垣島 釣果」「石垣島 釣り ブログ」「石垣島 ダイビング ログ」「西表島 釣り」「八重山 魚 目撃」などを直近 2 週間で。
   - ユーザーのパソコンの内蔵ブラウザが使えるときは、アングラーズの石垣島エリア一覧（描画されたページだけ。/api は使わない）と
     魚速 `plus.uosoku.com/search?lo=石垣島`。
   - 新しく見つけた、よく更新される釣具店・ダイビングショップ・個人ブログの RSS は `sources.json` に足す（集め方を毎週広げる）。

   - 過去ログの遡り: `-f inputs[backfill]=30` のように dispatch すると、`backfill_only` の情報源（あくあの時間・南ぬ島の過去記事）を読む。
     一度に 30 ページずつ進め、何ページまで読んだかをプロジェクトのメモに書く。
   - iNaturalist・GBIF の候補には座標（lat/lng）・誤差（acc_m）・ライセンスがある。誤差 1 km 以内なら `SPOTS` に足してピンにし、
     ぼかされた記録（obscured）や誤差の大きい記録はエリアだけにする。写真は CC ライセンスのものだけ載せる。
   - Instagram・Facebook はログインして自動で巡回しない（Meta の規約で自動収集は禁止）。ユーザーが共有してくれた投稿と、
     ショップの公式アカウントを公式 API（Business Discovery、ユーザーが Meta アプリを作った場合）で読む分だけ使う。

## 2. 確かめて足す
- 候補の URL を開き、日付・魚・場所を本文で確かめる。場所が地名レベルでわかるものは `SPOTS` のキー、わからなければエリアだけ。
- 釣果は `build_data.py` の `RECORDS`、ダイビング・シュノーケルの目撃は `SIGHTINGS` に 1 行ずつ。
- 写真があれば写真の URL と、写っている背景（堤防・橋・山の形など）を `EXTRA` に書く。
- 釣った人・ゲストの名前は書かない。同じ記録を二重に足さない（URL で確認）。
- 浅場（サーフ・河口・干潟・リーフ・ビーチ）の記録を優先して探す。
- サンゴ（ハードコーラル）・ソフトコーラル・イソギンチャクも種名とポイントが書かれていれば `SIGHTINGS` に足す（「カラフルサンゴ」のような種名のないものは足さない）。
  新しい種名は `taxa.py` の科に入れる（入れないと「その他・分類未確定」になる）。
- 来歴（出どころ・集め方・場所の決め方）は `provenance()` が情報源の名前から付ける。新しい情報源は `VIA` に足す。

## 3. 反映
1. `cd fishmap-src && python3 build_data.py`（`data/fish.json` も更新される）。`updated` の日付を今日に。
2. リポジトリ直下で `python3 tools_gen_files.py`。
3. ブランチ `claude/fishmap-weekly-<日付>` で commit・push し、PR を作る。
4. 自動マージが許可されていれば（プロジェクトのメモに記録）、そのまま PR をマージする。許可がなければ承認カードを出す。
5. 八重山魚マップ（artifact）も同じ `catches.json` で公開し直す。
6. 何件足したか、どの情報源から多かったかを短く報告する。
