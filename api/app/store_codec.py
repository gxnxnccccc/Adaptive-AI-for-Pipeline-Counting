"""Server-side re-encode of photos before they are stored (plan m5-close, C5).

Pure: bytes in, bytes out. No config, no storage; `repo._files_to_store()` calls it.
"""

import cv2
import numpy as np

FORMATS = ("original", "jpeg", "webp")
_ENCODERS = {  # fmt -> (imencode suffix, quality flag, stored ext)
    "jpeg": (".jpg", cv2.IMWRITE_JPEG_QUALITY, "jpg"),
    "webp": (".webp", cv2.IMWRITE_WEBP_QUALITY, "webp"),
}
# EXIF and XMP markers of JPEG, PNG and WebP: where a phone writes the GPS position.
_METADATA = (b"Exif\x00\x00", b"http://ns.adobe.com/", b"eXIf", b"XML:com.adobe.xmp", b"EXIF", b"XMP ")
_SAME_TYPE = {  # STORE_FORMAT=original, photo with metadata: rewritten in its own type
    "jpg": (".jpg", [cv2.IMWRITE_JPEG_QUALITY, 95]),
    "png": (".png", []),
    "webp": (".webp", [cv2.IMWRITE_WEBP_QUALITY, 95]),
}


def sniff_ext(data: bytes) -> str | None:
    """File type from magic bytes: "jpg" | "png" | "webp", None = do not store."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def encode_for_storage(data: bytes, fmt: str, quality: int) -> tuple[bytes, str | None]:
    """-> (bytes to store, ext). ext None = do not store.

    - fmt "original": `data` unchanged with its magic-byte ext.
    - fmt "jpeg" | "webp": decode like the detector (IMREAD_COLOR, no resize) and
      re-encode at `quality`. Metadata (EXIF) is not carried over.
    - Keep rule: if the re-encode is not smaller than `data`, store `data` with its own ext.
    - A photo with EXIF or XMP data (GPS) is never stored as received: it is always re-encoded, also with
      "original" and when the copy is bigger. Decoding applies the EXIF rotation, so the photo stays upright.
    - Not jpg/png/webp, or not decodable -> (data, None).
    Raises ValueError for an unknown fmt.
    """
    if fmt not in FORMATS:
        raise ValueError(f"store format must be one of {FORMATS}, got {fmt!r}")
    ext = sniff_ext(data)
    tagged = any(marker in data for marker in _METADATA)
    if ext is None or (fmt == "original" and not tagged):
        return data, ext
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return data, None
    if fmt == "original":
        (suffix, params), out_ext = _SAME_TYPE[ext], ext
    else:
        suffix, flag, out_ext = _ENCODERS[fmt]
        params = [flag, int(quality)]
    ok, buf = cv2.imencode(suffix, img, params)
    if not ok:
        return data, None if tagged else ext
    if buf.nbytes >= len(data) and not tagged:
        return data, ext
    return buf.tobytes(), out_ext
