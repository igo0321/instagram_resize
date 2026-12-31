"""
image_processor.py の単体テスト
"""

from __future__ import annotations

import io
import unittest
import zipfile

from PIL import Image

from image_processor import (
    APP_VERSION,
    INSTAGRAM_PRESETS,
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
)


def _make_sample_image_bytes(
    size: tuple[int, int] = (800, 1200),
    mode: str = "RGB",
    fmt: str = "PNG",
) -> bytes:
    color = (220, 80, 120, 200) if mode == "RGBA" else (220, 80, 120)
    img = Image.new(mode, size, color)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


class TestImageProcessor(unittest.TestCase):
    def test_version_format(self) -> None:
        parts = APP_VERSION.split(".")
        self.assertEqual(len(parts), 3)
        self.assertTrue(all(p.isdigit() for p in parts))

    def test_compose_all_presets_rgb_and_rgba(self) -> None:
        for mode in ("RGB", "RGBA"):
            raw = _make_sample_image_bytes(size=(900, 1400), mode=mode, fmt="PNG")
            img = load_image_from_bytes(raw)
            options = ComposeOptions(
                blur_radius=28,
                bg_brightness=0.85,
                add_shadow=True,
                margin_percent=4,
                vertical_offset_percent=-5,
            )
            for preset in INSTAGRAM_PRESETS.values():
                composed = compose_instagram_image(img, preset, options)
                self.assertEqual(composed.size, (preset.width, preset.height))
                self.assertEqual(composed.mode, "RGB")

    def test_cmyk_image_conversion(self) -> None:
        cmyk_img = Image.new("CMYK", (600, 800), (10, 80, 20, 0))
        buf = io.BytesIO()
        cmyk_img.save(buf, format="JPEG")
        loaded = load_image_from_bytes(buf.getvalue())
        self.assertEqual(loaded.mode, "RGB")

    def test_safe_zone_overlay_preserves_size(self) -> None:
        img = load_image_from_bytes(_make_sample_image_bytes((600, 900)))
        composed = compose_instagram_image(img, INSTAGRAM_PRESETS["story_9_16"])
        guided = apply_safe_zone_overlay(composed)
        self.assertEqual(guided.size, composed.size)
        self.assertEqual(guided.mode, "RGB")

    def test_image_to_bytes_jpeg_and_png(self) -> None:
        img = Image.new("RGB", (200, 200), (50, 100, 150))
        jpg_bytes, jpg_ext, jpg_mime = image_to_bytes(img, "JPEG")
        self.assertEqual(jpg_ext, "jpg")
        self.assertEqual(jpg_mime, "image/jpeg")
        self.assertGreater(len(jpg_bytes), 100)

        png_bytes, png_ext, png_mime = image_to_bytes(img, "PNG")
        self.assertEqual(png_ext, "png")
        self.assertEqual(png_mime, "image/png")
        self.assertGreater(len(png_bytes), 100)

    def test_create_multi_size_zip(self) -> None:
        img = load_image_from_bytes(_make_sample_image_bytes((1000, 700)))
        keys = ["feed_4_5", "story_9_16", "feed_1_1"]
        zip_bytes = create_multi_size_zip(
            source_img=img,
            preset_keys=keys,
            base_name="イベントチラシ.png",
            options=ComposeOptions(),
            output_format="JPEG",
        )
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            names = zf.namelist()
            self.assertEqual(len(names), 3)
            for name in names:
                self.assertTrue(name.endswith(".jpg"))

    @unittest.skipUnless(PDF_SUPPORTED, "PyMuPDF が未インストールのためスキップ")
    def test_pdf_render_and_batch_zip(self) -> None:
        import fitz

        # 2ページのサンプルPDFをメモリ上で生成
        doc = fitz.open()
        for idx in range(2):
            page = doc.new_page(width=595, height=842)
            page.insert_text((72, 100), f"Flyer Page {idx + 1}", fontsize=24)
        pdf_bytes = doc.tobytes()
        doc.close()

        self.assertEqual(get_pdf_page_count(pdf_bytes), 2)
        p1 = render_pdf_page(pdf_bytes, page_index=0)
        self.assertEqual(p1.mode, "RGB")
        self.assertGreater(p1.width, 500)

        # 全ページ × 2サイズ一括ZIPテスト
        zip_bytes, count = create_pdf_all_pages_zip(
            pdf_bytes=pdf_bytes,
            preset_keys=["feed_4_5", "story_9_16"],
            base_name="spring_flyer.pdf",
            options=ComposeOptions(),
            output_format="JPEG",
        )
        self.assertEqual(count, 2)
        with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
            names = zf.namelist()
            self.assertEqual(len(names), 4)


if __name__ == "__main__":
    unittest.main()
