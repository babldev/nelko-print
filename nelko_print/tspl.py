"""Image/PDF rasterization and TSPL2 BITMAP payload generation for 203 DPI 4x6 printers."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from PIL import Image, ImageOps

# Standard 203 DPI 4x6 inch label dimensions:
# 4 in * 203 dpi = 812 dots -> 800 dots (100 bytes) centered with x=6
# 6 in * 203 dpi = 1218 dots -> 1200 dots centered with y=9
DEFAULT_WIDTH_DOTS = 800
DEFAULT_HEIGHT_DOTS = 1200
DEFAULT_OFFSET_X = 6
DEFAULT_OFFSET_Y = 9


@dataclass(frozen=True)
class PreparedPage:
    image_bw: Image.Image
    tspl_payload: bytes
    white_ratio: float


def load_input_pages(path: Path, dpi: int = 203) -> list[Image.Image]:
    """Load one or more PIL Images from a PDF or raster image file."""
    if not path.is_file():
        raise FileNotFoundError(f"Input file not found: {path}")

    if path.suffix.lower() == ".pdf":
        pdftoppm = shutil.which("pdftoppm")
        if not pdftoppm:
            raise RuntimeError(
                "Printing PDFs requires 'pdftoppm' (install with: sudo apt install poppler-utils)."
            )
        with tempfile.TemporaryDirectory(prefix="nelko_pdf_") as tmpdir:
            out_prefix = Path(tmpdir) / "page"
            subprocess.run(
                [pdftoppm, "-png", "-r", str(dpi), str(path), str(out_prefix)],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            png_files = sorted(Path(tmpdir).glob("page-*.png"))
            if not png_files:
                raise RuntimeError(f"No pages rendered from PDF: {path}")
            pages: list[Image.Image] = []
            for png in png_files:
                with Image.open(png) as im:
                    pages.append(im.copy())
            return pages

    with Image.open(path) as im:
        return [im.copy()]


def fit_to_label(
    image: Image.Image,
    target_w: int = DEFAULT_WIDTH_DOTS,
    target_h: int = DEFAULT_HEIGHT_DOTS,
    auto_rotate: bool = True,
) -> Image.Image:
    """Convert image to white-backed grayscale and fit onto target_w x target_h preserving aspect."""
    # Respect EXIF orientation if present
    img = ImageOps.exif_transpose(image)

    # Flatten transparency onto white background
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bg, rgba).convert("L")
    else:
        img = img.convert("L")

    # Auto-rotate landscape content to portrait 4x6
    if auto_rotate and img.width > img.height:
        img = img.rotate(90, expand=True)

    # Scale to fit inside target_w x target_h without distortion
    if img.size != (target_w, target_h):
        fitted = ImageOps.contain(img, (target_w, target_h), method=Image.Resampling.LANCZOS)
        canvas = Image.new("L", (target_w, target_h), 255)
        paste_x = (target_w - fitted.width) // 2
        paste_y = (target_h - fitted.height) // 2
        canvas.paste(fitted, (paste_x, paste_y))
        return canvas

    return img


def binarize(image_l: Image.Image, threshold: int = 140, dither: bool = False) -> Image.Image:
    """Convert grayscale image to 1-bit monochrome (0=black, 255=white)."""
    if dither:
        return image_l.convert("1", dither=Image.Dither.FLOYDSTEINBERG)
    return image_l.point(lambda p: 0 if p < threshold else 255, mode="1")


def build_tspl_page(
    image: Image.Image,
    *,
    density: int = 8,
    speed: int = 4,
    copies: int = 1,
    threshold: int = 140,
    dither: bool = False,
    auto_rotate: bool = True,
    allow_dark: bool = False,
    target_w: int = DEFAULT_WIDTH_DOTS,
    target_h: int = DEFAULT_HEIGHT_DOTS,
    offset_x: int = DEFAULT_OFFSET_X,
    offset_y: int = DEFAULT_OFFSET_Y,
) -> PreparedPage:
    """Prepare a single page as a TSPL2 BITMAP print command payload."""
    if target_w % 8 != 0:
        raise ValueError(f"target_w must be a multiple of 8, got {target_w}")
    if not (0 <= density <= 15):
        raise ValueError(f"density must be between 0 and 15, got {density}")
    if not (1 <= speed <= 6):
        raise ValueError(f"speed must be between 1 and 6, got {speed}")
    if copies < 1:
        raise ValueError(f"copies must be >= 1, got {copies}")

    fitted = fit_to_label(image, target_w=target_w, target_h=target_h, auto_rotate=auto_rotate)
    bw = binarize(fitted, threshold=threshold, dither=dither)

    # Pillow mode '1' tobytes() packs 8 pixels/byte MSB-first with 1=white, 0=black.
    # TSPL2 BITMAP uses the exact same polarity: 0=burn (black), 1=no-burn (white).
    raw = bw.tobytes()
    width_bytes = target_w // 8
    if len(raw) != width_bytes * target_h:
        raise RuntimeError(f"Unexpected bitmap byte length: {len(raw)}")

    ones = sum(bin(b).count("1") for b in raw)
    white_ratio = ones / (len(raw) * 8)
    if not allow_dark and white_ratio < 0.20:
        raise ValueError(
            f"Safety abort: rendered label is unusually dark ({white_ratio * 100:.1f}% white). "
            "Pass --allow-dark if this is intentional."
        )

    header = (
        f"SIZE 4,6\r\n"
        f"GAP 0.12,0\r\n"
        f"DIRECTION 1\r\n"
        f"REFERENCE 0,0\r\n"
        f"SPEED {speed}\r\n"
        f"DENSITY {density}\r\n"
        f"CLS\r\n"
        f"BITMAP {offset_x},{offset_y},{width_bytes},{target_h},0,"
    ).encode("ascii")
    footer = f"\r\nPRINT 1,{copies}\r\n".encode("ascii")

    return PreparedPage(image_bw=bw, tspl_payload=header + raw + footer, white_ratio=white_ratio)
