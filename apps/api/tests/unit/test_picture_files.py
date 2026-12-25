"""Checking and cleaning an uploaded picture -- spec 015 T108, FR-070.

The input is a stranger's file, so every case here is about what comes OUT:
the bytes that are stored, or a refusal.
"""

from __future__ import annotations

import io

import pytest
from PIL import Image, PngImagePlugin

from api import picture_files
from api.picture_files import PictureRefused, clean_picture

SECRET = b"24.7136N 46.6753E"


def _image(size=(40, 20), mode="RGB", color=(200, 30, 30)) -> Image.Image:
    return Image.new(mode, size, color)


def _bytes(img: Image.Image, fmt: str, **save) -> bytes:
    buf = io.BytesIO()
    img.save(buf, fmt, **save)
    return buf.getvalue()


def gps_exif(orientation: int = 1) -> Image.Exif:
    exif = Image.Exif()
    exif[0x0112] = orientation
    exif[0x010F] = "SecretPhone"
    exif.get_ifd(0x8825).update(
        {1: "N", 2: (24.0, 42.0, 49.0), 3: "E", 4: (46.0, 40.0, 31.0)}
    )
    return exif


@pytest.mark.parametrize(
    ("fmt", "extension", "mime"),
    [
        ("JPEG", "jpg", "image/jpeg"),
        ("PNG", "png", "image/png"),
        ("WEBP", "webp", "image/webp"),
    ],
)
def test_metadata_is_gone_and_the_picture_stays(fmt, extension, mime) -> None:
    raw = _bytes(_image(), fmt, exif=gps_exif())
    assert Image.open(io.BytesIO(raw)).getexif().get_ifd(0x8825), "the fixture has GPS"

    clean = clean_picture(raw)

    assert (clean.extension, clean.mime) == (extension, mime)
    after = Image.open(io.BytesIO(clean.data))
    assert after.format == fmt and after.size == (40, 20)
    assert not after.getexif() and not after.getexif().get_ifd(0x8825)
    assert b"SecretPhone" not in clean.data


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_xmp_comments_and_trailing_bytes_are_gone(fmt) -> None:
    save: dict = {}
    if fmt == "PNG":
        info = PngImagePlugin.PngInfo()
        info.add_text("Comment", SECRET.decode())
        info.add_itxt("XML:com.adobe.xmp", f"<x>{SECRET.decode()}</x>")
        save["pnginfo"] = info
    else:
        save["xmp"] = b"<x:xmpmeta>" + SECRET + b"</x:xmpmeta>"
    if fmt == "JPEG":
        save["comment"] = SECRET
    raw = _bytes(_image(), fmt, **save) + b"<script>" + SECRET
    assert raw.count(SECRET) >= 2, "the fixture hides the text twice"

    assert SECRET not in clean_picture(raw).data


def test_a_rotated_photo_is_stored_upright() -> None:
    raw = _bytes(_image((40, 20)), "JPEG", exif=gps_exif(orientation=6))
    after = Image.open(io.BytesIO(clean_picture(raw).data))
    assert after.size == (20, 40), "the rotation went with the EXIF data"


def test_a_transparent_png_stays_transparent() -> None:
    raw = _bytes(_image(mode="RGBA", color=(1, 2, 3, 0)), "PNG")
    after = Image.open(io.BytesIO(clean_picture(raw).data))
    assert after.mode == "RGBA" and after.getpixel((0, 0))[3] == 0


def test_a_palette_png_with_a_transparent_colour_stays_transparent() -> None:
    img = _image(mode="P", color=0)
    raw = _bytes(img, "PNG", transparency=0)
    after = Image.open(io.BytesIO(clean_picture(raw).data)).convert("RGBA")
    assert after.getpixel((0, 0))[3] == 0


def test_a_print_jpeg_becomes_a_screen_one() -> None:
    raw = _bytes(_image(mode="CMYK", color=(0, 0, 0, 0)), "JPEG")
    assert Image.open(io.BytesIO(clean_picture(raw).data)).mode == "RGB"


def test_a_phone_jpeg_with_a_second_image_inside_is_accepted() -> None:
    """Many phones write MPO: a JPEG with a depth map or thumbnail after it."""
    raw = _bytes(_image(), "MPO", save_all=True, append_images=[_image()])
    clean = clean_picture(raw)
    assert clean.extension == "jpg"
    assert Image.open(io.BytesIO(clean.data)).format == "JPEG"


def test_a_very_large_photo_is_reduced(monkeypatch) -> None:
    monkeypatch.setattr(picture_files, "MAX_EDGE", 100)
    clean = clean_picture(_bytes(_image((400, 200)), "JPEG"))
    assert Image.open(io.BytesIO(clean.data)).size == (100, 50)


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"just text, renamed to .jpg",
        b"<svg xmlns='http://www.w3.org/2000/svg'/>",
        b"%PDF-1.7\n",
        b"\xff\xd8\xff\xe0 starts like a JPEG and is not one",
        _bytes(_image(), "GIF"),
        _bytes(_image(), "BMP"),
        _bytes(_image(), "TIFF"),
        _bytes(_image((400, 400)), "PNG")[:200],
        _bytes(Image.effect_noise((200, 200), 90), "JPEG")[:3000],
    ],
    ids="empty text svg pdf fake-jpeg gif bmp tiff cut-png cut-jpeg".split(),
)
def test_what_is_not_a_whole_supported_picture_is_refused(raw) -> None:
    with pytest.raises(PictureRefused) as refused:
        clean_picture(raw)
    assert refused.value.slug == "picture_type_unsupported"


def test_a_small_file_that_unpacks_to_a_huge_picture_is_refused(monkeypatch) -> None:
    """Refused from its header, before a pixel is unpacked."""
    monkeypatch.setattr(picture_files, "MAX_PIXELS", 100)
    with pytest.raises(PictureRefused) as refused:
        clean_picture(_bytes(_image((11, 10)), "PNG"))
    assert refused.value.slug == "picture_too_large"
