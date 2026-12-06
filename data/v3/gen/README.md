# 生成した模様画像（歩いて見る・VR 用）

繰り返し貼る継ぎ目なしの模様（約4m四方、1024px、WebP）。実測ではなく、見た目を補うための画像です。

- 作成: Antigravity（Google）の画像生成 `gemini-3.1-flash-image`（Nano Banana）、2026-12-06
- 依頼文とプロンプト全文: katoakira1114-png/yaeyama-handoff の antigravity-bridge ブランチ
  (to_antigravity/T001.md・T002.md、from_antigravity/T001/report.md・T002/report.md)
- 継ぎ目処理は Antigravity 側（Pillow）、PNG→WebP（品質82）はこちらで変換

海底: sand, reef, rubble, rock, seagrass, mud / 海岸・陸: beach, grass / 道路: asphalt, concrete_road / 未使用（陸の種類分けで使う予定）: coral_gravel, field_soil
