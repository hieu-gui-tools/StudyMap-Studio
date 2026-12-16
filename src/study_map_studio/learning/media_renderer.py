"""Rich SVG, Base64, Local & Cached-Remote Image Renderer for QTextBrowser / QTextDocument."""

from __future__ import annotations

import base64
import hashlib
import os
import re
import urllib.parse
from pathlib import Path
from typing import Any

import httpx
from PySide6.QtCore import QByteArray, QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QImage, QPainter, QTextDocument
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QTextBrowser

from study_map_studio.learning.professor_explainer import render_professor_html_with_media

_STRAY_AMP_RE = re.compile(r"&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-fA-F]+;)")
_MAX_IMAGE_BYTES = 8 * 1024 * 1024


def _sanitize_svg_xml(svg_text: str) -> str:
    txt = svg_text.strip()
    start = txt.lower().find("<svg")
    if start > 0:
        txt = txt[start:]
    end = txt.lower().rfind("</svg>")
    if end >= 0:
        txt = txt[: end + 6]
    if "xmlns=" not in txt[:220].lower():
        txt = txt.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
    txt = _STRAY_AMP_RE.sub("&amp;", txt)
    return txt


def _scale_qimage_if_needed(img: QImage, max_width: int) -> QImage:
    if img.isNull() or max_width <= 0:
        return img
    logical_w = img.width() / max(1.0, img.devicePixelRatio())
    if logical_w <= max_width:
        return img
    ratio = img.devicePixelRatio()
    target_px_w = max(1, int(round(max_width * ratio)))
    scaled = img.scaledToWidth(target_px_w, Qt.TransformationMode.SmoothTransformation)
    scaled.setDevicePixelRatio(ratio)
    return scaled


def render_svg_to_qimage(
    svg_text: str,
    *,
    max_width: int = 660,
    dark: bool = False,
) -> QImage | None:
    """Render an inline SVG diagram via QSvgRenderer onto a sharp 2x HiDPI QImage card."""
    cleaned = _sanitize_svg_xml(svg_text)
    if "<svg" not in cleaned.lower():
        return None
    renderer = QSvgRenderer(QByteArray(cleaned.encode("utf-8")))
    if not renderer.isValid():
        return None

    vb = renderer.viewBoxF()
    default_sz = renderer.defaultSize()
    nat_w = float(vb.width()) if vb.width() > 1 else float(default_sz.width() or 720.0)
    nat_h = float(vb.height()) if vb.height() > 1 else float(default_sz.height() or 340.0)
    if nat_w <= 1:
        nat_w = 720.0
    if nat_h <= 1:
        nat_h = 340.0

    logical_w = float(min(max_width, max(280, int(round(nat_w)))))
    logical_h = max(120.0, logical_w * (nat_h / nat_w))

    scale = 2.0
    pad = 10.0
    out_w = int(round((logical_w + 2 * pad) * scale))
    out_h = int(round((logical_h + 2 * pad) * scale))
    img = QImage(out_w, out_h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)

    # Use crisp light card backing even in Dark Mode so dark-stroke diagrams always stay readable
    card_bg = QColor("#F1F5F9") if dark else QColor("#F8FAFC")
    card_border = QColor("#475569") if dark else QColor("#CBD5E1")

    painter = QPainter(img)
    try:
        painter.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.TextAntialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
        )
        painter.scale(scale, scale)
        painter.setBrush(card_bg)
        painter.setPen(card_border)
        painter.drawRoundedRect(QRectF(1.0, 1.0, logical_w + 2 * pad - 2.0, logical_h + 2 * pad - 2.0), 8.0, 8.0)
        renderer.render(painter, QRectF(pad, pad, logical_w, logical_h))
    finally:
        painter.end()

    img.setDevicePixelRatio(scale)
    return img


def bytes_to_qimage(
    raw: bytes,
    *,
    max_width: int = 660,
    dark: bool = False,
) -> QImage | None:
    """Decode raster PNG/JPEG/WEBP or SVG XML bytes into a bounded QImage."""
    if not raw or len(raw) > _MAX_IMAGE_BYTES:
        return None
    head = raw[:512].lstrip().lower()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in raw[:1500].lower()):
        return render_svg_to_qimage(raw.decode("utf-8", errors="ignore"), max_width=max_width, dark=dark)
    img = QImage.fromData(raw)
    if img.isNull():
        return None
    return _scale_qimage_if_needed(img, max_width)


def decode_data_uri_to_qimage(
    data_uri: str,
    *,
    max_width: int = 660,
    dark: bool = False,
) -> QImage | None:
    """Decode a `data:image/...` URI (SVG or raster base64/URL-encoded) into a QImage."""
    if not data_uri.lower().startswith("data:image/"):
        return None
    comma_idx = data_uri.find(",")
    if comma_idx < 0:
        return None
    header = data_uri[5:comma_idx].lower()
    payload = data_uri[comma_idx + 1 :].strip()
    try:
        if ";base64" in header:
            raw = base64.b64decode(payload, validate=False)
        else:
            raw = urllib.parse.unquote_to_bytes(payload)
    except Exception:
        return None
    if "svg" in header:
        return render_svg_to_qimage(raw.decode("utf-8", errors="ignore"), max_width=max_width, dark=dark)
    return bytes_to_qimage(raw, max_width=max_width, dark=dark)


def load_local_image_to_qimage(
    src: str,
    *,
    max_width: int = 660,
    dark: bool = False,
) -> QImage | None:
    """Load an image from a local file path or `file://` URI into a QImage."""
    if src.lower().startswith("file://"):
        local = QUrl(src).toLocalFile()
    else:
        local = src
    path = Path(local)
    if not path.is_file():
        return None
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if path.suffix.lower() == ".svg":
        return render_svg_to_qimage(raw.decode("utf-8", errors="ignore"), max_width=max_width, dark=dark)
    return bytes_to_qimage(raw, max_width=max_width, dark=dark)


def cache_path_for_url(cache_dir: Path, url: str) -> Path:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:32]
    return Path(cache_dir) / f"img_{digest}.bin"


def fetch_remote_image_bytes(
    url: str,
    *,
    cache_dir: Path | None = None,
    timeout: float = 10.0,
) -> bytes | None:
    """Download an http(s) image (with on-disk cache) safely outside UI thread."""
    if not url.lower().startswith(("http://", "https://")):
        return None
    if cache_dir is not None:
        cpath = cache_path_for_url(cache_dir, url)
        if cpath.is_file():
            try:
                return cpath.read_bytes()
            except OSError:
                pass
    try:
        with httpx.Client(follow_redirects=True, timeout=timeout) as client:
            resp = client.get(url)
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "").lower()
            raw = resp.content
    except Exception:
        return None

    if not raw or len(raw) > _MAX_IMAGE_BYTES:
        return None
    is_svg = b"<svg" in raw[:1024].lower()
    if ctype and "image" not in ctype and not is_svg and "octet-stream" not in ctype:
        return None

    if cache_dir is not None:
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            cpath = cache_path_for_url(cache_dir, url)
            tmp = cpath.with_name(f"{cpath.stem}.{os.getpid()}.tmp")
            tmp.write_bytes(raw)
            os.replace(tmp, cpath)
        except OSError:
            pass
    return raw


def register_media_on_document(
    doc: QTextDocument,
    media: dict[str, Any],
    *,
    max_width: int = 660,
    dark: bool = False,
    cache_dir: Path | None = None,
) -> list[str]:
    """Register all inline SVGs, data URIs, local files, and cached remote images on `doc`."""
    pending_urls: list[str] = []

    for uri, svg_text in (media.get("svgs") or {}).items():
        img = render_svg_to_qimage(svg_text, max_width=max_width, dark=dark)
        if img is not None and not img.isNull():
            doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(uri), img)

    for src in media.get("images") or []:
        img: QImage | None = None
        low = src.lower()
        if low.startswith("data:image/"):
            img = decode_data_uri_to_qimage(src, max_width=max_width, dark=dark)
        elif low.startswith(("http://", "https://")):
            if cache_dir is not None:
                cpath = cache_path_for_url(cache_dir, src)
                if cpath.is_file():
                    try:
                        img = bytes_to_qimage(cpath.read_bytes(), max_width=max_width, dark=dark)
                    except OSError:
                        img = None
            if img is None:
                if src not in pending_urls:
                    pending_urls.append(src)
                continue
        else:
            img = load_local_image_to_qimage(src, max_width=max_width, dark=dark)

        if img is not None and not img.isNull():
            doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(src), img)

    return pending_urls


def render_markdown_into_browser(
    browser: QTextBrowser,
    markdown_text: str,
    *,
    dark: bool,
    cache_dir: Path | None = None,
    max_width: int = 640,
) -> tuple[dict[str, Any], list[str]]:
    """Render Markdown + KaTeX + SVG/Images cleanly into a QTextBrowser."""
    html_str, media = render_professor_html_with_media(markdown_text, dark=dark)
    doc = browser.document()
    pending = register_media_on_document(
        doc,
        media,
        max_width=max_width,
        dark=dark,
        cache_dir=cache_dir,
    )
    browser.setHtml(html_str)
    # Re-register resources in case setHtml reset document image cache
    register_media_on_document(
        browser.document(),
        media,
        max_width=max_width,
        dark=dark,
        cache_dir=cache_dir,
    )
    return media, pending
