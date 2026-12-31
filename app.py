"""
Instagram チラシ画像リサイズ オンラインアプリ（Streamlit）
"""

from __future__ import annotations

import base64
import json

import streamlit as st
import streamlit.components.v1 as components

from image_processor import (
    APP_VERSION,
    HEIF_SUPPORTED,
    INSTAGRAM_PRESETS,
    MAX_FILE_SIZE_MB,
    MAX_PDF_BATCH_PAGES,
    PDF_SUPPORTED,
    ComposeOptions,
    apply_safe_zone_overlay,
    compose_instagram_image,
    create_multi_size_zip,
    create_pdf_all_pages_zip,
    get_pdf_page_count,
    image_to_bytes,
    load_image_from_bytes,
    render_pdf_page,
    sanitize_filename_stem,
)

# ページ基本設定
st.set_page_config(
    page_title="Instagram チラシ画像リサイズ",
    page_icon="📐",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# PC / スマホ両対応のカスタムスタイル
st.markdown(
    """
    <style>
        .block-container {
            padding-top: 1.4rem;
            padding-bottom: 2.5rem;
            max-width: 1120px;
        }
        .app-header {
            background: linear-gradient(135deg, #fdf2f8 0%, #eff6ff 100%);
            border: 1px solid #e2e8f0;
            border-radius: 14px;
            padding: 1.1rem 1.3rem;
            margin-bottom: 1.2rem;
        }
        .app-title {
            font-size: 1.55rem;
            font-weight: 800;
            color: #0f172a;
            margin: 0 0 0.3rem 0;
            line-height: 1.3;
        }
        .app-subtitle {
            font-size: 0.92rem;
            color: #475569;
            margin: 0;
            line-height: 1.5;
        }
        .version-badge {
            display: inline-block;
            background: #0f172a;
            color: #ffffff;
            font-size: 0.72rem;
            font-weight: 600;
            padding: 0.12rem 0.55rem;
            border-radius: 999px;
            vertical-align: middle;
            margin-left: 0.5rem;
        }
        .privacy-note {
            font-size: 0.8rem;
            color: #64748b;
            margin-top: 0.45rem;
        }
        .step-badge {
            display: inline-block;
            background: #2563eb;
            color: #ffffff;
            font-size: 0.78rem;
            font-weight: 700;
            padding: 0.15rem 0.6rem;
            border-radius: 999px;
            margin-right: 0.4rem;
        }
        .save-photo-card {
            background: #f8fafc;
            border: 1px dashed #94a3b8;
            border-radius: 12px;
            padding: 0.9rem 1rem;
            margin-top: 0.6rem;
            font-size: 0.88rem;
            color: #334155;
            line-height: 1.6;
        }
        .stDownloadButton > button,
        .stButton > button {
            width: 100%;
            min-height: 46px;
            font-weight: 700;
            border-radius: 10px;
        }
        @media (max-width: 768px) {
            .block-container {
                padding-top: 0.8rem;
                padding-left: 0.8rem;
                padding-right: 0.8rem;
            }
            .app-title {
                font-size: 1.25rem;
            }
            .app-header {
                padding: 0.9rem 1rem;
            }
        }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner=False, max_entries=8)
def cached_load_image(file_bytes: bytes):
    """画像読み込みをキャッシュしてスライダー操作時の再読込を高速化する。"""
    return load_image_from_bytes(file_bytes)


@st.cache_data(show_spinner=False, max_entries=8)
def cached_pdf_page_count(pdf_bytes: bytes) -> int:
    """PDFページ数取得をキャッシュする。"""
    return get_pdf_page_count(pdf_bytes)


@st.cache_data(show_spinner=False, max_entries=8)
def cached_render_pdf_page(pdf_bytes: bytes, page_index: int):
    """PDFページレンダリングをキャッシュする。"""
    return render_pdf_page(pdf_bytes, page_index=page_index)


def render_mobile_save_photo_widget(
    img_bytes: bytes,
    filename: str,
    mime_type: str,
) -> None:
    """
    スマートフォン向けの「写真に保存」支援コンポーネント。
    - 対応ブラウザ（iOS Safari / Android Chrome等）では Web Share API の共有シートを呼び出し、
      「画像を保存」から直接写真アプリへ保存できるボタンを表示する。
    - 共有シート非対応・制限環境でも確実に保存できるよう、長押し保存可能な完成画像も直接表示する。
    """
    b64_data = base64.b64encode(img_bytes).decode("ascii")
    safe_filename_js = json.dumps(filename)
    safe_mime_js = json.dumps(mime_type)

    html_code = f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Hiragino Sans', 'Noto Sans JP', sans-serif; color: #1e293b;">
        <button id="shareSaveBtn" style="
            width: 100%;
            padding: 12px 16px;
            background: linear-gradient(135deg, #e1306c 0%, #f56040 100%);
            color: #ffffff;
            border: none;
            border-radius: 10px;
            font-size: 15px;
            font-weight: 700;
            cursor: pointer;
            box-shadow: 0 2px 6px rgba(225, 48, 108, 0.25);
            margin-bottom: 10px;
        ">📱 共有メニューから「写真に保存」</button>
        <div id="shareMsg" style="font-size: 12.5px; color: #475569; margin-bottom: 10px; line-height: 1.5;">
            ※ iPhone / Android では上のボタンを押して「画像を保存」を選ぶか、<strong>下の画像を長押しして「写真に保存」</strong>を選んでください。
        </div>
        <div style="text-align: center; background: #f1f5f9; padding: 10px; border-radius: 12px; border: 1px solid #cbd5e1;">
            <img
                src="data:{mime_type};base64,{b64_data}"
                alt="保存用完成画像（長押しで写真に保存）"
                style="max-width: 100%; max-height: 460px; border-radius: 8px; box-shadow: 0 4px 12px rgba(15, 23, 42, 0.12); -webkit-touch-callout: default; user-select: auto;"
            />
            <div style="font-size: 12px; color: #64748b; margin-top: 6px;">
                ▲ この画像を長押し →「写真に追加 / 画像を保存」（ガイド線なしの完成画像です）
            </div>
        </div>
    </div>
    <script>
    (function() {{
        const btn = document.getElementById('shareSaveBtn');
        const msg = document.getElementById('shareMsg');
        const b64 = "{b64_data}";
        const fileName = {safe_filename_js};
        const mimeType = {safe_mime_js};

        function b64ToFile(base64Str, name, type) {{
            const binary = atob(base64Str);
            const len = binary.length;
            const bytes = new Uint8Array(len);
            for (let i = 0; i < len; i++) {{
                bytes[i] = binary.charCodeAt(i);
            }}
            return new File([bytes], name, {{ type: type }});
        }}

        btn.addEventListener('click', async function() {{
            try {{
                const file = b64ToFile(b64, fileName, mimeType);
                if (navigator.share && navigator.canShare && navigator.canShare({{ files: [file] }})) {{
                    await navigator.share({{
                        files: [file],
                        title: 'Instagram用フライヤー画像',
                    }});
                    msg.innerText = '共有メニューを開きました。「画像を保存」または Instagram を選択してください。';
                    msg.style.color = '#15803d';
                }} else {{
                    msg.innerText = 'このブラウザでは共有ボタンに対応していません。下の画像を長押しして「写真に追加 / 画像を保存」を選んでください（PCの場合は上のダウンロードボタンをご利用ください）。';
                    msg.style.color = '#b45309';
                }}
            }} catch (err) {{
                if (err && err.name === 'AbortError') {{
                    return;
                }}
                msg.innerText = '共有メニューを開けませんでした。下の画像を長押しして「写真に追加 / 画像を保存」をご利用ください。';
                msg.style.color = '#b45309';
            }}
        }});
    }})();
    </script>
    """
    components.html(html_code, height=580, scrolling=True)


def main() -> None:
    # ヘッダー表示
    st.markdown(
        f"""
        <div class="app-header">
            <div class="app-title">
                📐 Instagram チラシ画像リサイズ
                <span class="version-badge">v{APP_VERSION}</span>
            </div>
            <p class="app-subtitle">
                フライヤー画像・PDFを切らずにそのまま最前面へ配置し、空きスペースを自然なガウスぼかし背景で埋めて Instagram 最適サイズへ変換します。
            </p>
            <div class="privacy-note">
                🔒 アップロードされたファイルはサーバーに保存されず、メモリ上のみで安全に処理されます。
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ステップ1：ファイルアップロード
    st.markdown(
        '<span class="step-badge">STEP 1</span><strong>フライヤー画像 または PDF をアップロード</strong>',
        unsafe_allow_html=True,
    )

    allowed_types = ["jpg", "jpeg", "png", "webp"]
    if HEIF_SUPPORTED:
        allowed_types.extend(["heic", "heif"])
    if PDF_SUPPORTED:
        allowed_types.append("pdf")

    uploaded_file = st.file_uploader(
        label="対応形式：JPG / PNG / WebP / HEIC / PDF（最大20MB）",
        type=allowed_types,
        accept_multiple_files=False,
        help="スマホの写真フォルダやPCからチラシ画像・PDFを選択してください。",
    )

    if uploaded_file is None:
        st.info(
            "👆 まずは上のエリアからチラシ画像またはPDFを選択してください。\n\n"
            "・**前面無加工**: 文字やデザインが切れないよう縦横比を維持して配置します。\n"
            "・**背景ぼかし**: 同じチラシをガウスぼかしで広げ、違和感のない背景を自動生成します。\n"
            "・**一括書き出し**: 複数サイズの一括ZIP保存・PDF全ページ一括変換・スマホでの「写真に保存」に対応しています。"
        )
        return

    file_bytes = uploaded_file.getvalue()
    file_size_mb = len(file_bytes) / (1024 * 1024)
    if file_size_mb > MAX_FILE_SIZE_MB:
        st.error(
            f"ファイルサイズが上限（{MAX_FILE_SIZE_MB}MB）を超えています（現在: {file_size_mb:.1f}MB）。"
            "少し軽量化してから再度アップロードしてください。"
        )
        return

    is_pdf = uploaded_file.name.lower().endswith(".pdf")
    total_pdf_pages = 1
    selected_page_index = 0

    try:
        if is_pdf:
            total_pdf_pages = cached_pdf_page_count(file_bytes)
            if total_pdf_pages <= 0:
                st.error("PDFにページが見つかりませんでした。")
                return
        else:
            source_img = cached_load_image(file_bytes)
    except Exception as exc:
        st.error(f"ファイルの読み込みに失敗しました: {exc}")
        return

    # メインレイアウト（PC：2カラム、スマホ：自動で縦積み）
    col_controls, col_preview = st.columns([1, 1.25], gap="large")

    with col_controls:
        # PDF の場合はページ選択UIを表示
        if is_pdf:
            st.markdown(
                f'<span class="step-badge">PDF</span><strong>表示・単体出力するページ（全 {total_pdf_pages} ページ）</strong>',
                unsafe_allow_html=True,
            )
            if total_pdf_pages > 1:
                selected_page_num = st.selectbox(
                    "プレビューするページ番号",
                    options=list(range(1, total_pdf_pages + 1)),
                    format_func=lambda p: f"{p} ページ目",
                    index=0,
                )
                selected_page_index = selected_page_num - 1
            else:
                st.caption("1ページのPDFを読み込みました。")

            try:
                source_img = cached_render_pdf_page(file_bytes, selected_page_index)
            except Exception as exc:
                st.error(f"PDFページの変換に失敗しました: {exc}")
                return

        st.markdown(
            '<span class="step-badge">STEP 2</span><strong>Instagram の用途・比率を選択</strong>',
            unsafe_allow_html=True,
        )

        preset_keys = list(INSTAGRAM_PRESETS.keys())
        selected_preset_key = st.radio(
            label="出力サイズ",
            options=preset_keys,
            format_func=lambda k: INSTAGRAM_PRESETS[k].label,
            index=0,
            label_visibility="collapsed",
        )
        selected_preset = INSTAGRAM_PRESETS[selected_preset_key]
        st.caption(
            f"📏 出力サイズ: **{selected_preset.width} × {selected_preset.height} px**（{selected_preset.description}）"
        )

        show_safe_zone = False
        if selected_preset.has_safe_zone:
            show_safe_zone = st.toggle(
                "ストーリーズ / リール 安全領域ガイドを表示（プレビューのみ）",
                value=True,
                help="Instagramのアイコンやキャプションと重なりやすい領域を赤枠で表示します。保存される画像には含まれません。",
            )

        # 詳細調整（折りたたんでシンプルな初期画面を維持）
        with st.expander("⚙️ 詳細調整（ぼかし・影・余白・出力形式）", expanded=False):
            blur_radius = st.slider(
                "背景のガウスぼかし強度",
                min_value=0,
                max_value=80,
                value=32,
                step=2,
                help="数値を上げるほど背景が柔らかくぼけます。",
            )
            bg_brightness_pct = st.slider(
                "背景の明るさ（%）",
                min_value=30,
                max_value=130,
                value=85,
                step=5,
                help="少し暗め（80〜90%）にすると前面のチラシがクッキリ見やすくなります。",
            )
            add_shadow = st.toggle(
                "前面フライヤーに自然な影（ドロップシャドウ）をつける",
                value=True,
                help="白地のチラシなどがぼかし背景に溶け込むのを防ぎます。",
            )
            margin_percent = st.slider(
                "前面フライヤー周囲の余白（%）",
                min_value=0,
                max_value=20,
                value=0,
                step=1,
                help="0%で最大サイズ表示。少し余白を持たせたい場合に調整します。",
            )
            vertical_offset_percent = st.slider(
                "上下位置の微調整（%）",
                min_value=-25,
                max_value=25,
                value=0,
                step=1,
                help="ストーリーズ等で上下のUIを避けたいときに位置をずらせます（マイナスで上、プラスで下）。",
            )
            output_format = st.radio(
                "出力ファイル形式",
                options=["JPEG", "PNG"],
                format_func=lambda f: (
                    "JPEG（推奨・軽量＆高画質）"
                    if f == "JPEG"
                    else "PNG（可逆圧縮・容量やや大）"
                ),
                horizontal=True,
            )

        options = ComposeOptions(
            blur_radius=blur_radius,
            bg_brightness=bg_brightness_pct / 100.0,
            add_shadow=add_shadow,
            margin_percent=margin_percent,
            vertical_offset_percent=vertical_offset_percent,
        )

    # 画像合成の実行
    with st.spinner("画像を生成しています..."):
        composed_img = compose_instagram_image(source_img, selected_preset, options)
        output_bytes, ext, mime_type = image_to_bytes(
            composed_img, output_format=output_format
        )

    safe_stem = sanitize_filename_stem(uploaded_file.name)
    page_suffix = f"_p{selected_page_index + 1:02d}" if (is_pdf and total_pdf_pages > 1) else ""
    download_filename = (
        f"{safe_stem}{page_suffix}_{selected_preset.short_label}"
        f"_{selected_preset.width}x{selected_preset.height}.{ext}"
    )

    with col_preview:
        st.markdown(
            '<span class="step-badge">STEP 3</span><strong>プレビュー確認 ＆ 保存</strong>',
            unsafe_allow_html=True,
        )

        preview_img = (
            apply_safe_zone_overlay(composed_img)
            if (selected_preset.has_safe_zone and show_safe_zone)
            else composed_img
        )

        st.image(
            preview_img,
            caption=f"プレビュー（{selected_preset.label} / {selected_preset.width}×{selected_preset.height}px）",
            width="stretch",
        )

        if selected_preset.has_safe_zone and show_safe_zone:
            st.caption(
                "🟥 赤色の半透明エリア：Instagramのアカウント名・いいねボタン・返信欄が重なりやすい目安 ／ "
                "🟩 緑枠内：安全に表示される領域（※ガイド線は保存画像に含まれません）"
            )

        # 保存アクションをタブで整理（迷わず目的の保存方法へアクセス可能）
        tab_labels = ["⬇️ 画像をダウンロード", "📱 スマホ「写真に保存」", "📦 ZIP 一括書き出し"]
        tab_download, tab_photo, tab_zip = st.tabs(tab_labels)

        with tab_download:
            file_kb = len(output_bytes) / 1024
            st.download_button(
                label=f"⬇️ 完成画像をダウンロード（{ext.upper()} / 約 {file_kb:.0f} KB）",
                data=output_bytes,
                file_name=download_filename,
                mime=mime_type,
                type="primary",
            )
            st.caption(
                f"ファイル名: `{download_filename}`（ガイド線なしの完成画像が保存されます）"
            )

        with tab_photo:
            render_mobile_save_photo_widget(
                img_bytes=output_bytes,
                filename=download_filename,
                mime_type=mime_type,
            )

        with tab_zip:
            # ファイルや設定変更時に古いZIPが残らないよう署名を管理
            current_zip_sig = (
                uploaded_file.name,
                len(file_bytes),
                selected_page_index,
                options.blur_radius,
                options.bg_brightness,
                options.add_shadow,
                options.margin_percent,
                options.vertical_offset_percent,
                output_format,
            )

            st.markdown("#### 1. 複数サイズをまとめて ZIP ダウンロード")
            st.caption(
                "現在選択中の画像（PDFの場合は表示中のページ）から、チェックしたサイズを一括生成します。"
            )
            default_multi = ["feed_4_5", "story_9_16"]
            selected_multi_keys = st.multiselect(
                "一括出力するサイズを選択",
                options=preset_keys,
                default=default_multi,
                format_func=lambda k: INSTAGRAM_PRESETS[k].label,
                key="multi_size_select",
            )

            multi_sig = (current_zip_sig, tuple(selected_multi_keys))
            if st.session_state.get("multi_zip_sig") != multi_sig:
                st.session_state.pop("multi_zip_bytes", None)
                st.session_state.pop("multi_zip_name", None)

            if st.button(
                "📦 選択サイズをまとめて ZIP 作成",
                disabled=len(selected_multi_keys) == 0,
                key="btn_multi_zip",
            ):
                prog = st.progress(0.0, text="ZIP作成の準備中...")

                def _on_multi_progress(ratio: float, text: str) -> None:
                    prog.progress(min(1.0, max(0.0, ratio)), text=text)

                try:
                    multi_zip_bytes = create_multi_size_zip(
                        source_img=source_img,
                        preset_keys=selected_multi_keys,
                        base_name=uploaded_file.name,
                        options=options,
                        output_format=output_format,
                        page_suffix=page_suffix,
                        progress_callback=_on_multi_progress,
                    )
                    st.session_state["multi_zip_bytes"] = multi_zip_bytes
                    st.session_state["multi_zip_name"] = (
                        f"{safe_stem}{page_suffix}_instagram_multi.zip"
                    )
                    st.session_state["multi_zip_sig"] = multi_sig
                    st.success(
                        f"{len(selected_multi_keys)} サイズの ZIP を作成しました！下のボタンからダウンロードしてください。"
                    )
                except Exception as exc:
                    st.error(f"ZIP作成中にエラーが発生しました: {exc}")

            if "multi_zip_bytes" in st.session_state:
                st.download_button(
                    label="⬇️ 複数サイズ ZIP をダウンロード",
                    data=st.session_state["multi_zip_bytes"],
                    file_name=st.session_state["multi_zip_name"],
                    mime="application/zip",
                    type="primary",
                    key="dl_multi_zip",
                )

            # PDF アップロード時のみ「PDF全ページ一括変換」を表示
            if is_pdf:
                st.divider()
                st.markdown(
                    f"#### 2. PDF 全ページを一括変換（全 {total_pdf_pages} ページ）"
                )
                if total_pdf_pages > MAX_PDF_BATCH_PAGES:
                    st.warning(
                        f"メモリ保護のため、一括変換は先頭 {MAX_PDF_BATCH_PAGES} ページまでが対象となります。"
                    )

                pdf_batch_mode = st.radio(
                    "一括変換の出力サイズ",
                    options=["current", "multi"],
                    format_func=lambda m: (
                        f"現在選択中のサイズのみ（{selected_preset.label}）"
                        if m == "current"
                        else f"上で選んだ複数サイズすべて（{len(selected_multi_keys)} サイズ）"
                    ),
                    key="pdf_batch_mode",
                )

                target_pdf_keys = (
                    [selected_preset_key]
                    if pdf_batch_mode == "current"
                    else selected_multi_keys
                )

                pdf_sig = (current_zip_sig, tuple(target_pdf_keys))
                if st.session_state.get("pdf_zip_sig") != pdf_sig:
                    st.session_state.pop("pdf_zip_bytes", None)
                    st.session_state.pop("pdf_zip_name", None)

                if st.button(
                    f"📄 PDF 全{min(total_pdf_pages, MAX_PDF_BATCH_PAGES)}ページを一括 ZIP 変換",
                    disabled=len(target_pdf_keys) == 0,
                    key="btn_pdf_all_zip",
                ):
                    prog_pdf = st.progress(0.0, text="PDFの一括変換を開始しています...")

                    def _on_pdf_progress(ratio: float, text: str) -> None:
                        prog_pdf.progress(min(1.0, max(0.0, ratio)), text=text)

                    try:
                        pdf_zip_bytes, processed_count = create_pdf_all_pages_zip(
                            pdf_bytes=file_bytes,
                            preset_keys=target_pdf_keys,
                            base_name=uploaded_file.name,
                            options=options,
                            output_format=output_format,
                            max_pages=MAX_PDF_BATCH_PAGES,
                            progress_callback=_on_pdf_progress,
                        )
                        st.session_state["pdf_zip_bytes"] = pdf_zip_bytes
                        st.session_state["pdf_zip_name"] = (
                            f"{safe_stem}_pdf_all_{processed_count}pages.zip"
                        )
                        st.session_state["pdf_zip_sig"] = pdf_sig
                        st.success(
                            f"PDF 全 {processed_count} ページの変換が完了しました！下のボタンからダウンロードしてください。"
                        )
                    except Exception as exc:
                        st.error(f"PDF一括変換中にエラーが発生しました: {exc}")

                if "pdf_zip_bytes" in st.session_state:
                    st.download_button(
                        label="⬇️ PDF 一括変換 ZIP をダウンロード",
                        data=st.session_state["pdf_zip_bytes"],
                        file_name=st.session_state["pdf_zip_name"],
                        mime="application/zip",
                        type="primary",
                        key="dl_pdf_zip",
                    )


if __name__ == "__main__":
    main()
