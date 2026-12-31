# Instagram チラシ画像リサイズ（v1.0.0）

フライヤー（チラシ）画像や PDF をトリミングせず無加工で最前面に配置し、空きスペースを同画像のガウスぼかしで埋めて Instagram 最適なアスペクト比へ変換する Streamlit オンラインアプリです。

## 主な機能
- **画像・PDF 両対応**: JPG / PNG / WebP / HEIC（iPhone写真） / PDF（複数ページ対応）
- **Instagram 最適プリセット**:
  - 通常投稿（縦長・定番 `4:5` / 1080×1350）
  - 通常投稿（縦長・グリッド対応 `3:4` / 1080×1440）
  - 通常投稿（正方形 `1:1` / 1080×1080）
  - ストーリーズ / リール（`9:16` / 1080×1920・安全領域ガイド表示付き）
  - 通常投稿（横長 `1.91:1` / 1080×566）
- **微調整オプション**: ガウスぼかし強度、背景の明るさ、前面ドロップシャドウ、余白、上下位置微調整、出力形式（JPEG / PNG）
- **PC / スマホ両対応の保存機能**:
  - 単体ダウンロード（JPEG / PNG）
  - スマホ向け「写真に保存」支援（Web Share API 共有ボタン ＋ 長押し保存用完成画像）
  - 複数サイズ一括 ZIP ダウンロード
  - PDF 全ページ一括変換 ZIP ダウンロード

---

## ローカルでの起動方法

```bash
pip install -r requirements.txt
streamlit run app.py
```

---

## Streamlit Community Cloud へのデプロイ手順

1. 本フォルダ一式（`app.py`, `image_processor.py`, `requirements.txt`, `.streamlit/config.toml` 等）を GitHub リポジトリへプッシュします。
2. [Streamlit Community Cloud](https://share.streamlit.io/) にログインし、**「Create app」** をクリックします。
3. 対象リポジトリ・ブランチを選択し、Main file path に `app.py` を指定して **「Deploy」** を押します。
4. ビルド完了後、発行された URL から PC・スマートフォンどちらでも利用できます。
