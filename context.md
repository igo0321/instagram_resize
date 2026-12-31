# 制作過程書（context.md）

## プロジェクト基本情報
- **プロジェクト名**: Instagram チラシ画像リサイズツール
- **作業フォルダ**: `b:\Dropbox\プログラム\instagramチラシ画像リサイズ`
- **現在のステータス**: v1.0.0 初回実装・テスト完了（ローカル確認・Streamlit Community Cloud デプロイ準備完了）
- **現在のバージョン**: v1.0.0

---

## 作業ログ・意思決定の記録

### 2026-12-31：初期ヒアリング・要件定義およびプラン策定
- **ユーザーからの要望**:
  - フライヤー画像を Instagram 用画像に比率調整するオンラインアプリを作成したい。
  - 前面はフライヤー画像を無加工で配置し、背景にはフライヤー画像をガウスぼかし等で加工して空きスペースを埋める。
  - Streamlit 上での稼働を想定しているが、他に適した稼働サービスがあれば提案してほしい。
  - 使用手順：①画像またはPDFアップロード → ②Instagram用の比率選択（リール、ストーリーズ、通常投稿など） → ③PC・スマホ両対応 → ④ダウンロード。
  - 今後の運用や拡張性に備えた提案も含め、コード生成前にプランを提案してほしい。
- **実施内容**:
  - 作業フォルダを確認（空の状態）。
  - 仕様計画書（`implementation_plan.md`）および制作過程書（`context.md`）を作成。
  - 稼働サービスの比較（Streamlit Community Cloud / Hugging Face Spaces / ブラウザ完結型 + Cloudflare Pages 等）、画像処理・PDF処理の技術方針、実務向け拡張機能、懸案事項を整理。
- **次のアクション（承認待ち）**:
  - ユーザーに要件定義・稼働サービス比較・拡張提案・懸案事項を提示し、採用する構成（Streamlit かブラウザ完結型か）および実装範囲の承認を得る。
  - 承認後、初期実装（v1.0.0）のソースコード生成を開始する。

### 2026-12-31：v1.0.0 初回実装・テスト完了
- **ユーザー決定事項**:
  - 稼働構成：Streamlit および Streamlit Community Cloud を採用。
  - 初期実装に含める追加機能：複数サイズ ZIP ダウンロード、PDF 全ページ一括変換、「写真に保存」支援機能。
  - 今回見送り：背景モードの拡張（単色・グラデーション等）。
- **実施内容**:
  - `image_processor.py` を作成（`APP_VERSION = "1.0.0"`）。画像読み込み・EXIF補正・CMYK変換・PyMuPDF による PDF レンダリング・ガウスぼかし背景合成・ドロップシャドウ・セーフゾーンガイド・複数サイズZIP・PDF全ページ一括ZIPを実装。
  - `app.py` を作成。PC/スマホ両対応レスポンシブUI、ファイル/設定変更時の古いZIP自動無効化、スマホ向け「写真に保存」タブ（Web Share API 共有ボタン＋ガイドなし完成画像の長押し保存エリア）を実装。
  - Streamlit Community Cloud デプロイ用ファイル（`requirements.txt`, `.streamlit/config.toml`, `.gitignore`, `README.md`）および単体テスト（`test_image_processor.py`）を作成。
  - 検証実施：
    - `py_compile` による全Pythonファイルの構文チェック OK。
    - `unittest` にて画像合成（RGB/RGBA/CMYK）、全プリセット出力サイズ、セーフゾーン、JPEG/PNG出力、複数サイズZIPのテスト OK（ローカル環境には `PyMuPDF` 未導入のため PDF テストのみスキップ）。
    - Python 3.12（Streamlit 1.53.1）の `AppTest` にて `app.py` の起動・描画に例外がないことを確認。`st.image` の最新パラメータ（`width="stretch"`）へ統一済み。
- **今後の申し送り**:
  - ローカルで PDF・HEIC を含めて実機確認する場合は `py -3.12 -m pip install -r requirements.txt` 実行後に `py -3.12 -m streamlit run app.py` で起動可能。
  - GitHub へプッシュすれば Streamlit Community Cloud からそのままデプロイ可能。
