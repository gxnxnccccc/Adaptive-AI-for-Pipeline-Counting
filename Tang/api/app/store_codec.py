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

    - fmt "original": `data` unchanged with its magic-byte ext (today's behaviour).
    - fmt "jpeg" | "webp": decode like the detector (IMREAD_COLOR, no resize) and
      re-encode at `quality`. Metadata (EXIF) is not carried over.
    - Keep rule: if the re-encode is not smaller than `data`, store `data` with its own ext.
    - Not jpg/png/webp, or not decodable -> (data, None).
    Raises ValueError for an unknown fmt.
    """
    if fmt not in FORMATS:
        raise ValueError(f"store format must be one of {FORMATS}, got {fmt!r}")
    ext = sniff_ext(data)
    if fmt == "original" or ext is None:
        return data, ext
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return data, None
    suffix, flag, out_ext = _ENCODERS[fmt]
    ok, buf = cv2.imencode(suffix, img, [flag, int(quality)])
    if not ok or buf.nbytes >= len(data):
        return data, ext
    return buf.tobytes(), out_ext
