# HANDOVER.md — 八重山 水深マップ＆撮影3Dビューア (`yaeyamadepth`)

> **GitHub リポジトリ**: https://github.com/katoakira1114-png/yaeyamadepth （public / GitHub Pages公開中）
> **公開URL**: https://katoakira1114-png.github.io/yaeyamadepth/
> **ローカルパス**: `C:\Users\81909\Desktop\yaeyamadepth`
> **直近ベースコミット**: `184eafe` (`main` / PR #26)

---

## 1. 目的と現在の状態・最新バージョン

- **目的**: 石垣島・八重山海域の推定水深マップ（海図＋Sentinel-2衛星由来、UTM 51N / EPSG:32651）と海底3D立体表示・航跡/地点/写真記録・撮影3Dビュー（Gaussian Splat＋GLB、`walk3d.js`）・カメラ+センサー収録（`capture.js`：歩き / 海面曳航モード）・LINE等への地点+鍵リンク共有を提供するオフライン対応PWAおよび Android Capacitor WebView アプリ。
- **現在の状態**: **稼働中（PWA & Android APKビルド可能、PR #26 `184eafe` までマージ済み、海面曳航撮影・3D重ね合わせ・LINE地点共有対応、撮影3Dの市街地データ再構築中）**
- **最新バージョン（`sw.js`）**:
  - `SHELL = 'shell-v57'`
  - `DATA = 'yaeyama-data-v1'`
  - `OTA = 'ota'`

---

## 2. フォルダ構成と主要ファイルの役割

```
yaeyamadepth/
├── index.html                  # メインUIシェル
├── app.js                      # 2D水深マップ表示・GPS現在地水深・AES-GCM復号 (`data/*.enc`)
├── view3d.js                   # Three.js による海底6km圏 3D地形ビューア
├── layers3d.js                 # 石垣島拡張3Dレイヤ（陸上衛星色、10m以浅海底色、建物、港湾航空写真、`data/v3/*`）
├── extras.js                   # 航跡記録・地点登録（音声入力）・写真位置紐付け・GPXエクスポート
├── basemap.js                  # 2D地図の背景（地理院タイルの航空写真・標準地図をUTM格子に合わせて描く、見た所と「この範囲を保存」を端末に保存）
├── walk3d.js                   # 「撮影3D」ビューア（Gaussian splat + GLB、GitHub Pages / data/cap から読込）
├── capture.js                  # 動画＋スマホセンサー（ジャイロ/加速度/磁気/GPS）同時記録モジュール
├── native.js                   # Capacitor Android 固有機能（バックグラウンド航跡・共有・戻るボタン）
├── sw.js                       # Service Worker（offline キャッシュ管理）
├── manifest.webmanifest        # PWAマニフェスト / icon-*.png, apple-touch-icon.png
├── files.json                  # 収録ファイル一覧（tools_gen_files.py で生成）
├── tools_gen_files.py          # files.json 生成スクリプト
├── README.md                   # Webアプリ利用者・設置マニュアル
├── lib/                        # 同梱 Three.js ライブラリ（three.module.min.js 等）
├── data/                       # 水深・地形・撮影3Dデータ（計 436ファイル, 約68MB超）
│   ├── c/                      # カラー・水深等データ
│   ├── cap/                    # 撮影3Dシーン index.json 等（倉庫v3等）
│   ├── h/                      # 高度・標高系タイル
│   └── v3/                     # 石垣島3D拡張レイヤ（tex.jpg, bottom.webp, bld.json 等）
├── android-app/                # Capacitor 7 Android プロジェクト（オフラインGradle構成済み）
│   ├── build.ps1               # Windows用ワンコマンド APK ビルドスクリプト（JDK 21 自動取得）
│   ├── BUILD_ANDROID.md        # 人・AIエージェント向け Android ビルド厳守事項
│   ├── capacitor.config.json   # applicationId: jp.yaeyama.depthmap
│   ├── android/                # Android Gradle プロジェクト
│   └── vendor/                 # npm 不要の同梱 Capacitor プラグイン群（build/ 生成物は .gitignore 除外）
├── yaeyama-depth.apk           # [Git除外] ビルド済み Android APK（約44.0MB / 43,971,765 bytes）
└── android-app/.jdk21/         # [Git除外] build.ps1 が取得する Eclipse Temurin JDK 21（約327.9MB）
```

---

## 3. 動かし方（セットアップ・実行・ビルド・デプロイ）

> 前提環境: Windows（PowerShell）、ローカル確認用 Python 3、Android APK ビルド時は Android Studio + Android SDK Platform 35（Node.js 不要）。

### 3-1. ローカルでのWeb版動作確認
`sw.js` や ES Modules のため、ローカルHTTPサーバー経由で開く（注: `http://localhost` では一部スマホセンサー・PWA挙動が異なる）。
```powershell
cd C:\Users\81909\Desktop\yaeyamadepth
python -m http.server 8000
# ブラウザで http://localhost:8000/ を開く
```

### 3-2. Web版デプロイ（GitHub Pages）
GitHub Pages（`main` ブランチ `/`、`https_enforced: true`）が稼働中。
- `data/` を更新した場合は必要に応じて `python tools_gen_files.py` を実行し、`sw.js` のキャッシュ番号（`SHELL` や `DATA`）を更新して `git push origin main`。

### 3-3. Android APK のビルドと実機転送（Windows）
`android-app\BUILD_ANDROID.md` に準拠:
```powershell
cd C:\Users\81909\Desktop\yaeyamadepth
powershell -ExecutionPolicy Bypass -File android-app\build.ps1
```
- リポジトリ直下に `yaeyama-depth.apk` が生成される（初回のみ Java 17〜23 が見つからない場合 `android-app\.jdk21` へ自動ダウンロード）。
- USBデバッグ接続済み端末へのインストール:
  ```powershell
  & "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" install -r yaeyama-depth.apk
  ```

---

## 4. 外部サービスとデータの場所

- **GitHub リポジトリ**: `https://github.com/katoakira1114-png/yaeyamadepth`（public）
- **GitHub Pages 公開URL**: `https://katoakira1114-png.github.io/yaeyamadepth/`
- **ローカルパス**: `C:\Users\81909\Desktop\yaeyamadepth`
- **出典クレジット（`README.md` / `DATA`）**: 海釣図V、Copernicus Sentinel-2（ESA）、© OpenStreetMap contributors、国土地理院等
- **関連リポジトリ／姉妹プロジェクト**:
  - `depth deta`（全国SDBパイプライン・`yaeyama-handoff`）
  - `3d video`（水中・沿岸動画3D再構成、`capture.js` の動画を COLMAP / 3DGS 等で処理）
- **除外した大きなファイル（`.gitignore` 対象）**:
  - `yaeyama-depth.apk`（43,971,765 bytes ≒ 44.0MB）
  - `android-app/.jdk21/`（約327.9MB）
  - `android-app/vendor/**/build/`（Gradle ビルドキャッシュ）

---

## 5. 必要なシークレット

- **リポジトリ内に環境変数ファイル・APIキー等のシークレットは不要**。
- `data/*.enc` 暗号化データの復号用合言葉はアプリ初回起動時にユーザーが直接入力する設計（コード・リポジトリ内に平文で書かないこと）。
- Git / Android の署名はローカルPCのデバッグキーを使用（上書きアップデート互換のため keystore を変更・新規作成しない）。

---

## 6. 設計上の決定事項と理由

1. **Web資産そのまま + Capacitor `vendor/` 同梱方式**:
   - Webアプリ（`index.html`, `app.js`, `data/` 等）を編集せずにそのまま Android WebView に取り込む構成。Node.js / `npm install` 依存を排するため `android-app/vendor/` に Capacitor プラグインソースを直置きしている。
2. **撮影3Dデータ (`data/cap`) のリモートフェッチ (`walk3d.js`)**:
   - 容量肥大を避けるため Android APK 内には `data/cap` を同梱せず、Androidアプリ実行時は `https://katoakira1114-png.github.io/yaeyamadepth/` から取得して Cache API (`yaeyama-data-v1`) に保存する（PR #11 `4d77922`）。
3. **UTM 51N（EPSG:32651）ベース格子と任意暗号化**:
   - PNG右半分の合成水深値（0.1m単位）等を利用。必要時のみ `key.json` + AES-GCM (`.enc`) で保護し、未暗号化データもフォールバックで読めるように統一済み（PR #8 `5f3498c`）。

---

## 7. やりかけの作業・次のタスク・既知の問題・未確認点

### オープン中の PR / 直近のやりかけ作業
- **PR #25 (`claude/project-thread-75mxsz`)**: 「海底の色（衛星そのまま・補正色）を八重山全域に広げる」（Open）— 内容確認とマージ判断が未完了。
- **撮影3D 市街地データ作り直し中**: `80a7232` (PR #12) で道路形状崩壊のため市街地 v1 を一時削除し、深度付きデータで再生成中（その後 `#13`〜`#26` で海面曳航モード・倉庫 v2/v3・水深3D重ね合わせ・LINE地点リンク共有を実装済み）。
- **ローカル APK 再ビルド推奨**: 本ハンドオーバー作業で `origin/main` (`184eafe` / `#26`) を取り込んだため、ローカルPC上の既存 `yaeyama-depth.apk` は `#12` 以前のビルド。最新コード入りのAPKが必要な場合は `android-app\build.ps1` を再実行すること。

### 未確認の点
- （未確認）`yaeyamedepth` 公開リポジトリ上への海図由来データ公開可否・ライセンス運用状況については `README.md` 上の注意喚起に従ってオーナー管理となっている。

---

## 8. 会話ベース・非明文化の好み／前提

- **水深データ生成側（`depth deta` / SDBパイプライン等）と表示側（`yaeyamadepth`）を分離**して管理している。
- 実釣・調査フィールドで圏外（機内モード）運用できること、Android実機でのオフライン安定性が最重視される。

---

## 9. このプロジェクトの絶対ルール

1. **Androidビルド作業時のルール（`android-app/BUILD_ANDROID.md` より）**:
   - Androidビルド時はルートの Web資産（`*.html`, `*.js`, `lib/`, `data/`, `sw.js`, `manifest`）を勝手変更しない。
   - **`npx cap sync` / `npx cap update` / `npx cap add` / `npm install` を実行しない**（`vendor/` を指す Gradle 設定が壊れる）。
   - Capacitor / Gradle / プラグインバージョン、`applicationId`（`jp.yaeyama.depthmap`）、デバッグ署名を変更しない。
2. **APK ファイルおよび復号用合言葉を公開・コミットしない**:
   - `yaeyama-depth.apk` は配布・公開せず、復号合言葉をコードに書かない、`*.enc` / `key.json` を勝手に復号・改変しない。
3. **航行・潜水の安全判断用途ではない注意書きを保持する**。
