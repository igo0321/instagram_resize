"""
Instagram チラシ画像リサイズ用 画像・PDF処理モジュール
"""

from __future__ import annotations

import gc
import io
import zipfile
from dataclasses import dataclass
from typing import Callable, Optional

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

try:
    from pillow_heif import register_heif_opener

    register_heif_opener()
    HEIF_SUPPORTED = True
except ImportError:
    HEIF_SUPPORTED = False

try:
    import fitz  # PyMuPDF

    PDF_SUPPORTED = True
except ImportError:
    fitz = None
    PDF_SUPPORTED = False

# アプリケーションバージョン（大型変更.機能一部変更.修正）
APP_VERSION = "1.0.0"

# Streamlit Community Cloud 等のメモリ上限を考慮した安全制限値
MAX_FILE_SIZE_MB = 20
MAX_INPUT_DIMENSION = 3200
MAX_PDF_BATCH_PAGES = 30


@dataclass(frozen=True)
class InstagramPreset:
    """Instagram 投稿サイズプリセット定義"""

    key: str
    label: str
    short_label: str
    ratio_text: str
    width: int
    height: int
    description: str
    has_safe_zone: bool = False


INSTAGRAM_PRESETS: dict[str, InstagramPreset] = {
    "feed_4_5": InstagramPreset(
        key="feed_4_5",
        label="通常投稿（縦長・定番 4:5）",
        short_label="通常投稿_4x5",
        ratio_text="4:5",
        width=1080,
        height=1350,
        description="フィードで最も表示面積が広く見やすい定番比率",
    ),
    "feed_3_4": InstagramPreset(
        key="feed_3_4",
        label="通常投稿（縦長・グリッド対応 3:4）",
        short_label="通常投稿_3x4",
        ratio_text="3:4",
        width=1080,
        height=1440,
        description="プロフィール一覧の縦長グリッドに収まりやすい比率",
    ),
    "feed_1_1": InstagramPreset(
        key="feed_1_1",
        label="通常投稿（正方形 1:1）",
        short_label="通常投稿_1x1",
        ratio_text="1:1",
        width=1080,
        height=1080,
        description="汎用的なスクエアフォーマット",
    ),
    "story_9_16": InstagramPreset(
        key="story_9_16",
        label="ストーリーズ / リール（9:16）",
        short_label="ストーリーズ_9x16",
        ratio_text="9:16",
        width=1080,
        height=1920,
        description="縦型フルスクリーン（上下UIの重複に注意）",
        has_safe_zone=True,
    ),
    "feed_landscape": InstagramPreset(
        key="feed_landscape",
        label="通常投稿（横長 1.91:1）",
        short_label="通常投稿_横長",
        ratio_text="1.91:1",
        width=1080,
        height=566,
        description="横長チラシ向けのワイドフォーマット",
    ),
}


@dataclass
class ComposeOptions:
    """合成パラメータ設定"""

    blur_radius: int = 32
    bg_brightness: float = 0.85
    add_shadow: bool = True
    margin_percent: int = 0
    vertical_offset_percent: int = 0


def _normalize_image(img: Image.Image) -> Image.Image:
    """
    画像の向き補正・色空間正規化・過大解像度の安全縮小を行う。
    透過情報（RGBA/LA）がある場合は透過を保持する。
    """
    img = ImageOps.exif_transpose(img)

    has_alpha = img.mode in ("RGBA", "LA") or (
        img.mode == "P" and "transparency" in img.info
    )
    if has_alpha:
        img = img.convert("RGBA")
    elif img.mode != "RGB":
        img = img.convert("RGB")

    # 出力は最大 1920px のため、極端に巨大な入力はメモリ保護のため事前縮小
    max_side = max(img.width, img.height)
    if max_side > MAX_INPUT_DIMENSION:
        scale = MAX_INPUT_DIMENSION / float(max_side)
        new_size = (
            max(1, int(round(img.width * scale))),
            max(1, int(round(img.height * scale))),
        )
        img = img.resize(new_size, Image.Resampling.LANCZOS)

    return img


def load_image_from_bytes(file_bytes: bytes) -> Image.Image:
    """バイト列から画像を安全に読み込む。"""
    with Image.open(io.BytesIO(file_bytes)) as raw_img:
        raw_img.load()
        return _normalize_image(raw_img)


def get_pdf_page_count(pdf_bytes: bytes) -> int:
    """PDFの総ページ数を返す。"""
    if not PDF_SUPPORTED or fitz is None:
        raise RuntimeError(
            "PDF処理ライブラリ（PyMuPDF）がインストールされていません。"
        )
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        return len(doc)
    finally:
        doc.close()


def render_pdf_page(
    pdf_bytes: bytes,
    page_index: int = 0,
    target_long_edge: int = 2400,
) -> Image.Image:
    """
    PDFの指定ページを高品質なRGB画像としてレンダリングする。
    ページサイズに応じてズーム倍率を動的計算し、巨大な印刷用PDFでのメモリ超過を防ぐ。
    """
    if not PDF_SUPPORTED or fitz is None:
        raise RuntimeError(
            "PDF処理ライブラリ（PyMuPDF）がインストールされていません。"
        )

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        total_pages = len(doc)
        if total_pages == 0:
            raise ValueError("PDFにページが含まれていません。")
        if not (0 <= page_index < total_pages):
            raise IndexError(
                f"ページ番号が範囲外です（指定: {page_index + 1}, 総ページ数: {total_pages}）。"
            )

        page = doc[page_index]
        rect = page.rect
        long_edge_pt = max(rect.width, rect.height, 1.0)
        # 72pt = 1 inch。出力の鮮明さとメモリ消費のバランスを取り、長辺が target_long_edge 程度になる倍率を算出
        zoom = min(4.0, max(1.0, target_long_edge / long_edge_pt))
        matrix = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=matrix, colorspace=fitz.csRGB, alpha=False)

        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        return _normalize_image(img)
    finally:
        doc.close()


def _prepare_rgb_for_background(img: Image.Image) -> Image.Image:
    """透過画像であっても背景生成時に黒ずまないよう白地合成してRGB化する。"""
    if img.mode == "RGBA":
        white_bg = Image.new("RGB", img.size, (255, 255, 255))
        white_bg.paste(img, mask=img.split()[3])
        return white_bg
    return img.convert("RGB")


def _create_drop_shadow(
    fg_img: Image.Image,
    canvas_size: tuple[int, int],
    paste_x: int,
    paste_y: int,
) -> Image.Image:
    """前面フライヤー用の自然なドロップシャドウレイヤー（RGBA）を生成する。"""
    shadow_layer = Image.new("RGBA", canvas_size, (0, 0, 0, 0))
    shadow_offset_y = max(6, int(canvas_size[1] * 0.008))
    shadow_blur = max(14, int(min(canvas_size) * 0.022))

    if fg_img.mode == "RGBA":
        alpha = fg_img.split()[3]
        shadow_alpha = alpha.point(lambda p: int(p * 0.42))
        shadow_shape = Image.new("RGBA", fg_img.size, (0, 0, 0, 0))
        shadow_shape.putalpha(shadow_alpha)
    else:
        shadow_shape = Image.new("RGBA", fg_img.size, (0, 0, 0, 110))

    shadow_layer.paste(shadow_shape, (paste_x, paste_y + shadow_offset_y))
    return shadow_layer.filter(ImageFilter.GaussianBlur(radius=shadow_blur))


def compose_instagram_image(
    source_img: Image.Image,
    preset: InstagramPreset,
    options: Optional[ComposeOptions] = None,
) -> Image.Image:
    """
    フライヤー画像を無加工（トリミングなし・縦横比維持）で最前面に配置し、
    背景を同画像のガウスぼかしで埋めた Instagram 用画像を生成する。
    """
    if options is None:
        options = ComposeOptions()

    target_w, target_h = preset.width, preset.height

    # 1. 背景レイヤー生成（Coverフィット + ガウスぼかし + 明度調整）
    bg_source = _prepare_rgb_for_background(source_img)
    background = ImageOps.fit(
        bg_source,
        (target_w, target_h),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    )

    if options.blur_radius > 0:
        background = background.filter(
            ImageFilter.GaussianBlur(radius=options.blur_radius)
        )

    if abs(options.bg_brightness - 1.0) > 0.001:
        enhancer = ImageEnhance.Brightness(background)
        background = enhancer.enhance(options.bg_brightness)

    canvas = background.convert("RGBA")

    # 2. 前面フライヤーの配置サイズ算出（無加工・トリミングなし・縦横比維持）
    margin_ratio = max(0.0, min(0.25, options.margin_percent / 100.0))
    avail_w = max(1, int(round(target_w * (1.0 - margin_ratio * 2.0))))
    avail_h = max(1, int(round(target_h * (1.0 - margin_ratio * 2.0))))

    scale = min(avail_w / float(source_img.width), avail_h / float(source_img.height))
    fg_w = max(1, int(round(source_img.width * scale)))
    fg_h = max(1, int(round(source_img.height * scale)))

    fg_resized = source_img.resize((fg_w, fg_h), Image.Resampling.LANCZOS)

    # 3. 配置座標（中央配置 + 上下微調整、キャンバス外にはみ出さないようクランプ）
    paste_x = (target_w - fg_w) // 2
    base_y = (target_h - fg_h) // 2
    offset_px = int(round(target_h * (options.vertical_offset_percent / 100.0)))
    paste_y = max(0, min(target_h - fg_h, base_y + offset_px))

    # 4. ドロップシャドウ合成（オプション）
    if options.add_shadow:
        shadow_layer = _create_drop_shadow(
            fg_resized, (target_w, target_h), paste_x, paste_y
        )
        canvas = Image.alpha_composite(canvas, shadow_layer)

    # 5. 最前面へ無加工フライヤーを合成
    if fg_resized.mode == "RGBA":
        fg_layer = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
        fg_layer.paste(fg_resized, (paste_x, paste_y), fg_resized)
        canvas = Image.alpha_composite(canvas, fg_layer)
    else:
        canvas.paste(fg_resized, (paste_x, paste_y))

    return canvas.convert("RGB")


def apply_safe_zone_overlay(img: Image.Image) -> Image.Image:
    """
    ストーリーズ / リール（9:16）用のセーフゾーン（UI重複目安）を
    プレビュー画像にのみ重ねて返す。書き出し画像には使用しない。
    クラウド環境のフォント欠損による文字化けを防ぐため、図形・枠線のみで描画する。
    """
    w, h = img.size
    base = img.convert("RGBA")
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    top_h = int(h * 0.14)  # 上部：アカウント情報・プログレスバー領域
    bottom_h = int(h * 0.20)  # 下部：キャプション・返信欄・音楽表示領域
    right_w = int(w * 0.14)  # 右下：いいね・コメント・シェアアイコン領域
    right_top = int(h * 0.52)

    # 重複しやすい領域を半透明の赤でハイライト
    danger_fill = (239, 68, 68, 72)
    border_color = (239, 68, 68, 210)
    safe_border_color = (34, 197, 94, 220)

    draw.rectangle([0, 0, w, top_h], fill=danger_fill)
    draw.rectangle([0, h - bottom_h, w, h], fill=danger_fill)
    draw.rectangle([w - right_w, right_top, w, h - bottom_h], fill=danger_fill)

    # 境界線
    line_w = max(3, int(w * 0.004))
    draw.line([(0, top_h), (w, top_h)], fill=border_color, width=line_w)
    draw.line([(0, h - bottom_h), (w, h - bottom_h)], fill=border_color, width=line_w)
    draw.rectangle(
        [w - right_w, right_top, w - 1, h - bottom_h],
        outline=border_color,
        width=line_w,
    )

    # 安全領域（セーフゾーン）の内側枠を緑のラインで表示
    pad = max(8, int(w * 0.015))
    draw.rectangle(
        [pad, top_h + pad, w - right_w - pad, h - bottom_h - pad],
        outline=safe_border_color,
        width=line_w,
    )

    return Image.alpha_composite(base, overlay).convert("RGB")


def image_to_bytes(
    img: Image.Image,
    output_format: str = "JPEG",
    jpeg_quality: int = 92,
) -> tuple[bytes, str, str]:
    """
    画像をバイト列に変換し、(bytes, 拡張子, MIMEタイプ) を返す。
    チラシ文字の滲みを抑えるため JPEG では subsampling=0 を使用する。
    """
    buf = io.BytesIO()
    fmt = output_format.upper()
    if fmt == "PNG":
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue(), "png", "image/png"

    # デフォルト JPEG
    img.convert("RGB").save(
        buf,
        format="JPEG",
        quality=jpeg_quality,
        optimize=True,
        subsampling=0,
    )
    return buf.getvalue(), "jpg", "image/jpeg"


def sanitize_filename_stem(filename: str) -> str:
    """ダウンロード用ファイル名のベース部分を安全な文字列に整形する。"""
    stem = filename.rsplit(".", 1)[0] if "." in filename else filename
    safe = "".join(c if c not in r'\/:*?"<>|' else "_" for c in stem).strip()
    return safe or "flyer"


def create_multi_size_zip(
    source_img: Image.Image,
    preset_keys: list[str],
    base_name: str,
    options: ComposeOptions,
    output_format: str = "JPEG",
    page_suffix: str = "",
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> bytes:
    """
    1枚の画像を複数の Instagram プリセットサイズで一括生成し、ZIP バイト列を返す。
    """
    valid_keys = [k for k in preset_keys if k in INSTAGRAM_PRESETS]
    if not valid_keys:
        raise ValueError("出力サイズを1つ以上選択してください。")

    safe_stem = sanitize_filename_stem(base_name)
    zip_buf = io.BytesIO()
    total = len(valid_keys)

    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, key in enumerate(valid_keys, start=1):
            preset = INSTAGRAM_PRESETS[key]
            if progress_callback:
                progress_callback(
                    (idx - 1) / total,
                    f"生成中 ({idx}/{total}): {preset.label}",
                )

            composed = compose_instagram_image(source_img, preset, options)
            img_bytes, ext, _ = image_to_bytes(composed, output_format=output_format)
            arcname = f"{safe_stem}{page_suffix}_{preset.short_label}_{preset.width}x{preset.height}.{ext}"
            zf.writestr(arcname, img_bytes)

            del composed, img_bytes

        if progress_callback:
            progress_callback(1.0, "ZIPファイルの作成が完了しました。")

    gc.collect()
    return zip_buf.getvalue()


def create_pdf_all_pages_zip(
    pdf_bytes: bytes,
    preset_keys: list[str],
    base_name: str,
    options: ComposeOptions,
    output_format: str = "JPEG",
    max_pages: int = MAX_PDF_BATCH_PAGES,
    progress_callback: Optional[Callable[[float, str], None]] = None,
) -> tuple[bytes, int]:
    """
    PDF の全ページを指定サイズ（1種または複数種）で一括リサイズし、
    (ZIPバイト列, 処理ページ数) を返す。
    メモリ消費を抑えるため 1 ページずつ処理・解放を行う。
    """
    valid_keys = [k for k in preset_keys if k in INSTAGRAM_PRESETS]
    if not valid_keys:
        raise ValueError("出力サイズを1つ以上選択してください。")

    total_pages = get_pdf_page_count(pdf_bytes)
    process_pages = min(total_pages, max_pages)
    if process_pages == 0:
        raise ValueError("PDFにページが含まれていません。")

    safe_stem = sanitize_filename_stem(base_name)
    zip_buf = io.BytesIO()
    total_steps = process_pages * len(valid_keys)
    current_step = 0

    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for page_idx in range(process_pages):
            page_img = render_pdf_page(pdf_bytes, page_index=page_idx)
            page_label = f"p{page_idx + 1:02d}"

            for key in valid_keys:
                preset = INSTAGRAM_PRESETS[key]
                current_step += 1
                if progress_callback:
                    progress_callback(
                        (current_step - 1) / total_steps,
                        f"変換中: {page_idx + 1}/{process_pages}ページ目 - {preset.ratio_text}",
                    )

                composed = compose_instagram_image(page_img, preset, options)
                img_bytes, ext, _ = image_to_bytes(
                    composed, output_format=output_format
                )

                # 複数サイズ一括の場合はサイズ別フォルダ分けして整理しやすくする
                if len(valid_keys) > 1:
                    arcname = (
                        f"{preset.short_label}/"
                        f"{safe_stem}_{page_label}_{preset.short_label}_{preset.width}x{preset.height}.{ext}"
                    )
                else:
                    arcname = (
                        f"{safe_stem}_{page_label}_{preset.short_label}_{preset.width}x{preset.height}.{ext}"
                    )

                zf.writestr(arcname, img_bytes)
                del composed, img_bytes

            del page_img
            gc.collect()

        if progress_callback:
            progress_callback(1.0, f"全{process_pages}ページのZIP作成が完了しました。")

    return zip_buf.getvalue(), process_pages
