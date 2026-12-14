"""store_codec.encode_for_storage: server-side re-encode of stored photos (plan m5-close, Task 3).
All images are generated here; no sample photos are read."""

import cv2
import numpy as np
import pytest

from app.store_codec import encode_for_storage

# Minimal Exif APP1 segment: "Exif\0\0" + little-endian TIFF header + empty IFD0 (no orientation tag).
_EXIF_PAYLOAD = b"Exif\x00\x00" + b"II*\x00\x08\x00\x00\x00" + b"\x00\x00" + b"\x00\x00\x00\x00"
_APP1 = b"\xff\xe1" + (len(_EXIF_PAYLOAD) + 2).to_bytes(2, "big") + _EXIF_PAYLOAD

EXPECTED_EXT = {"jpeg": "jpg", "webp": "webp"}


def _noisy(w: int, h: int, seed: int = 0) -> np.ndarray:
    """Gradient + noise: compresses like a photo, deterministic."""
    rng = np.random.default_rng(seed)
    x = np.linspace(0, 255, w, dtype=np.float32)
    base = np.repeat(np.tile(x, (h, 1))[:, :, None], 3, axis=2)
    return np.clip(base + rng.normal(0, 25, (h, w, 3)), 0, 255).astype(np.uint8)


def _encode(img: np.ndarray, suffix: str, params: list[int] | None = None) -> bytes:
    ok, buf = cv2.imencode(suffix, img, params or [])
    assert ok
    return buf.tobytes()


def _size(data: bytes) -> tuple[int, int]:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    assert img is not None
    return img.shape[1], img.shape[0]


def _has_exif(data: bytes) -> bool:
    return b"Exif\x00\x00" in data or b"EXIF" in data  # JPEG APP1 payload / WebP EXIF chunk


@pytest.fixture(scope="module")
def big_jpeg() -> bytes:
    return _encode(_noisy(3000, 2000), ".jpg", [cv2.IMWRITE_JPEG_QUALITY, 95])


@pytest.mark.parametrize("fmt", ["jpeg", "webp"])
def test_big_jpeg_gets_smaller_same_size(big_jpeg, fmt):
    out, ext = encode_for_storage(big_jpeg, fmt, 80)
    assert ext == EXPECTED_EXT[fmt]
    assert len(out) < len(big_jpeg)
    assert _size(out) == (3000, 2000)  # no resize


@pytest.mark.parametrize("fmt", ["jpeg", "webp"])
def test_keep_rule_when_reencode_is_not_smaller(fmt):
    small = _encode(_noisy(200, 200, seed=1), ".jpg", [cv2.IMWRITE_JPEG_QUALITY, 10])
    reencoded = _encode(
        cv2.imdecode(np.frombuffer(small, np.uint8), cv2.IMREAD_COLOR),
        ".jpg" if fmt == "jpeg" else ".webp",
        [cv2.IMWRITE_JPEG_QUALITY if fmt == "jpeg" else cv2.IMWRITE_WEBP_QUALITY, 80],
    )
    assert len(reencoded) >= len(small)  # precondition: the test image really hits the keep rule
    out, ext = encode_for_storage(small, fmt, 80)
    assert out == small
    assert ext == "jpg"


@pytest.mark.parametrize(
    ("suffix", "ext"), [(".jpg", "jpg"), (".png", "png"), (".webp", "webp")]
)
def test_original_returns_input_unchanged(suffix, ext):
    data = _encode(_noisy(120, 80), suffix)
    out, out_ext = encode_for_storage(data, "original", 80)
    assert out == data
    assert out_ext == ext


@pytest.mark.parametrize("fmt", ["jpeg", "webp"])
def test_png_input_becomes_configured_format(fmt):
    png = _encode(_noisy(600, 400), ".png")
    out, ext = encode_for_storage(png, fmt, 80)
    assert ext == EXPECTED_EXT[fmt]
    assert len(out) < len(png)
    assert _size(out) == (600, 400)


@pytest.mark.parametrize("fmt", ["jpeg", "webp"])
def test_exif_is_dropped(fmt):
    plain = _encode(_noisy(1200, 800), ".jpg", [cv2.IMWRITE_JPEG_QUALITY, 95])
    with_exif = plain[:2] + _APP1 + plain[2:]  # APP1 right after SOI
    assert _has_exif(with_exif)
    assert _size(with_exif) == (1200, 800)  # still decodable

    out, ext = encode_for_storage(with_exif, fmt, 80)
    assert ext == EXPECTED_EXT[fmt]
    assert not _has_exif(out)


@pytest.mark.parametrize("fmt", ["jpeg", "webp"])
@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\xff\xd8\xff" + b"not really a jpeg" * 10,  # jpg magic, undecodable
        b"\x89PNG\r\n\x1a\n" + b"\x00" * 50,  # png magic, undecodable
        b"GIF89a" + b"\x00" * 50,  # not jpg/png/webp
        b"%PDF-1.4 hello",
    ],
    ids=["empty", "bad-jpg", "bad-png", "gif", "pdf"],
)
def test_unstorable_input_returns_none_ext(fmt, data):
    out, ext = encode_for_storage(data, fmt, 80)
    assert ext is None
    assert out == data


@pytest.mark.parametrize("data", [b"", b"GIF89a" + b"\x00" * 50])
def test_original_unknown_type_returns_none_ext(data):
    assert encode_for_storage(data, "original", 80) == (data, None)


@pytest.mark.parametrize("fmt", ["png", "JPEG", "jpg", "", "avif"])
def test_invalid_format_raises(fmt):
    with pytest.raises(ValueError):
        encode_for_storage(b"\xff\xd8\xff", fmt, 80)


# ---- location data never reaches the bucket (D2) ----

_XMP_PAYLOAD = b"http://ns.adobe.com/xap/1.0/\x00<x:xmpmeta exif:GPSLatitude='13,45N'/>"
_XMP = b"\xff\xe1" + (len(_XMP_PAYLOAD) + 2).to_bytes(2, "big") + _XMP_PAYLOAD


def _tagged(segment: bytes) -> bytes:
    """A small JPEG a re-encode cannot shrink (keep rule), carrying `segment`."""
    small = _encode(_noisy(200, 120, seed=1), ".jpg", [cv2.IMWRITE_JPEG_QUALITY, 10])
    return small[:2] + segment + small[2:]


@pytest.mark.parametrize("fmt", ["jpeg", "webp", "original"])
@pytest.mark.parametrize("segment", [_APP1, _XMP], ids=["exif", "xmp"])
def test_metadata_is_removed_even_when_the_copy_is_bigger(fmt, segment):
    data = _tagged(segment)
    out, ext = encode_for_storage(data, fmt, 80)
    assert ext == {"jpeg": "jpg", "webp": "webp", "original": "jpg"}[fmt]
    assert not _has_exif(out) and b"GPSLatitude" not in out
    assert _size(out) == (200, 120)


def test_removing_exif_keeps_the_photo_upright():
    """Orientation 6 (phone held upright): the stored pixels are turned, so the boxes still match."""
    ifd = b"\x01\x00" + b"\x12\x01\x03\x00\x01\x00\x00\x00\x06\x00\x00\x00" + b"\x00" * 4
    payload = b"Exif\x00\x00II*\x00\x08\x00\x00\x00" + ifd
    data = _tagged(b"\xff\xe1" + (len(payload) + 2).to_bytes(2, "big") + payload)
    out, _ = encode_for_storage(data, "jpeg", 80)
    assert not _has_exif(out)
    assert _size(out) == (120, 200)
