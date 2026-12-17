"""OCR via Pillow + pytesseract with orientation detection."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from app.core.config import get_settings
from app.core.logging import get_logger
from app.extraction.native import TextBlock

logger = get_logger(__name__)
settings = get_settings()


@dataclass
class OcrPageResult:
    page_number: int
    width: float
    height: float
    blocks: List[TextBlock] = field(default_factory=list)
    text: str = ""
    rotation: int = 0
    mean_confidence: Optional[float] = None
    image_bytes: Optional[bytes] = None  # PNG preview


def _configure_tesseract() -> None:
    if settings.TESSERACT_CMD:
        try:
            import pytesseract

            pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD
        except Exception:
            pass
    if settings.TESSDATA_PREFIX:
        import os

        os.environ.setdefault("TESSDATA_PREFIX", settings.TESSDATA_PREFIX)


def detect_and_correct_orientation(image):
    """Return (image, rotation_degrees_applied)."""
    from PIL import ImageOps

    rotation = 0
    try:
        import pytesseract

        _configure_tesseract()
        osd = pytesseract.image_to_osd(image)
        # Parse "Rotate: N"
        for line in osd.splitlines():
            if "Rotate:" in line:
                deg = int(line.split("Rotate:")[-1].strip())
                if deg in (90, 180, 270):
                    # Pillow rotate is counter-clockwise; tesseract Rotate means clockwise needed
                    image = image.rotate(-deg, expand=True)
                    rotation = deg
                break
    except Exception:
        # Fallback: EXIF / transpose
        try:
            image = ImageOps.exif_transpose(image) or image
        except Exception:
            pass
    return image, rotation


def render_pdf_page(path: str, page_index: int, dpi: int | None = None):
    import fitz
    from PIL import Image

    dpi = dpi or settings.OCR_DPI
    doc = fitz.open(path)
    try:
        page = doc[page_index]
        mat = fitz.Matrix(dpi / 72.0, dpi / 72.0)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        return img, float(page.rect.width), float(page.rect.height)
    finally:
        doc.close()


def load_image(path: str):
    from PIL import Image

    img = Image.open(path)
    img = img.convert("RGB")
    return img


def _image_to_data_blocks(
    image,
    page_number: int,
    pdf_width: float,
    pdf_height: float,
) -> Tuple[List[TextBlock], str, Optional[float]]:
    import pytesseract

    _configure_tesseract()
    data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
    img_w, img_h = image.size
    sx = pdf_width / img_w if img_w else 1.0
    sy = pdf_height / img_h if img_h else 1.0

    n = len(data.get("text", []))
    blocks: List[TextBlock] = []
    confidences: List[float] = []
    lines: Dict[Tuple[int, int], List[dict]] = {}

    for i in range(n):
        text = (data["text"][i] or "").strip()
        if not text:
            continue
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1.0
        if conf < 0:
            continue
        confidences.append(conf)
        key = (int(data["block_num"][i]), int(data["line_num"][i]))
        lines.setdefault(key, []).append(
            {
                "text": text,
                "left": int(data["left"][i]),
                "top": int(data["top"][i]),
                "width": int(data["width"][i]),
                "height": int(data["height"][i]),
                "conf": conf,
            }
        )

    block_no = 0
    for key in sorted(lines.keys()):
        words = lines[key]
        text = " ".join(w["text"] for w in words)
        left = min(w["left"] for w in words)
        top = min(w["top"] for w in words)
        right = max(w["left"] + w["width"] for w in words)
        bottom = max(w["top"] + w["height"] for w in words)
        mean_c = sum(w["conf"] for w in words) / len(words)
        blocks.append(
            TextBlock(
                text=text,
                bbox={
                    "x0": left * sx,
                    "y0": top * sy,
                    "x1": right * sx,
                    "y1": bottom * sy,
                },
                page_number=page_number,
                block_no=block_no,
                conf=mean_c,
            )
        )
        block_no += 1

    full = "\n".join(b.text for b in blocks)
    mean_conf = sum(confidences) / len(confidences) if confidences else None
    return blocks, full, mean_conf


def _to_png_bytes(image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


IDENTIFIER_WHITELIST = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789:-"


def reread_labelled_identifiers(res: OcrPageResult, label: str = "GSTIN") -> Dict[str, List[str]]:
    """Re-OCR lines containing `label` at higher scale with an alphanumeric whitelist.

    Returns {first-pass token: [re-read tokens]} so callers can compare independent readings of
    the same printed identifier instead of trusting a single noisy pass.
    """
    import re

    import pytesseract
    from PIL import Image

    if not res.image_bytes:
        return {}
    _configure_tesseract()
    token_re = re.compile(rf"{label}[^:\n]{{0,20}}:\s*([A-Za-z0-9\-]{{6,20}})", re.I)
    img = Image.open(io.BytesIO(res.image_bytes)).convert("L")
    sx = img.size[0] / res.width if res.width else 1.0
    sy = img.size[1] / res.height if res.height else 1.0
    out: Dict[str, List[str]] = {}
    for block in res.blocks:
        first = token_re.search(block.text)
        if not first:
            continue
        b = block.bbox
        pad = 6
        crop = img.crop(
            (max(0, b["x0"] * sx - pad), max(0, b["y0"] * sy - pad), b["x1"] * sx + pad, b["y1"] * sy + pad)
        )
        readings: List[str] = []
        for scale in (2, 3):
            scaled = crop.resize((crop.size[0] * scale, crop.size[1] * scale), Image.LANCZOS)
            try:
                text = pytesseract.image_to_string(
                    scaled, config=f"--psm 6 -c tessedit_char_whitelist={IDENTIFIER_WHITELIST}"
                )
            except Exception:
                continue
            m = token_re.search(text)
            if m:
                readings.append(m.group(1).upper())
        out.setdefault(first.group(1).upper(), []).extend(readings)
    return out


def ocr_image_file(path: str, page_number: int = 1) -> OcrPageResult:
    image = load_image(path)
    image, rotation = detect_and_correct_orientation(image)
    w, h = image.size
    # Treat pixel coords as "page" coords for images
    blocks, text, mean_conf = _image_to_data_blocks(image, page_number, float(w), float(h))
    return OcrPageResult(
        page_number=page_number,
        width=float(w),
        height=float(h),
        blocks=blocks,
        text=text,
        rotation=rotation,
        mean_confidence=mean_conf,
        image_bytes=_to_png_bytes(image),
    )


def ocr_pdf_page(path: str, page_index: int) -> OcrPageResult:
    image, pdf_w, pdf_h = render_pdf_page(path, page_index)
    image, rotation = detect_and_correct_orientation(image)
    blocks, text, mean_conf = _image_to_data_blocks(image, page_index + 1, pdf_w, pdf_h)
    return OcrPageResult(
        page_number=page_index + 1,
        width=pdf_w,
        height=pdf_h,
        blocks=blocks,
        text=text,
        rotation=rotation,
        mean_confidence=mean_conf,
        image_bytes=_to_png_bytes(image),
    )
