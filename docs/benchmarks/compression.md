# Compression benchmark

Note: 5 phone photos of real pipe loads (3 at 3060x4080, 2 at 1108x1477). Re-saved copies, NOT camera originals (camera Exif empty). Tang 2026-12-11: close C6 with these; limitation stated in the report.

Note 2027-01-02: the web upload is now 3072 px. The results below are for the old setting (2048 px).

Date: 2026-12-11, OpenCV 5.0.0, numpy 2.5.4

Photos: 5, skipped files: 0

Photos with long side > 2048 px: 3 of 5

Counts come from the mock detector: count_changed is not evidence about the real model.

Encode loss: the encoded photo against the resized photo. It shows what the JPEG/WebP setting costs.

Total loss: the encoded photo scaled back up against the original. It shows what resize and encode cost together: the resize drops detail above 2048 px, which the encode loss does not show.

Thresholds (project assumption, no source): encode loss SSIM >= 0.95 and PSNR >= 35 dB on every photo. WebP only if it also averages at least 20% fewer bytes than jpeg-80. Total loss is reported, not gated. They were proposed after seeing the numbers on the synthetic drawings; the real run must not move them.

Recommendation: plan a switch to webp-80

| Setting | Encode SSIM mean | Encode SSIM worst | Encode PSNR mean | Encode PSNR worst | Total SSIM mean | Total SSIM worst | Total PSNR mean | Total PSNR worst | Mean bytes | vs source | vs jpeg-80 | Count changed | Quality |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| resize-only | 1.0000 | 1.0000 | inf | inf | 0.9758 | 0.9517 | inf | 35.10 | - | - | - | 0/5 | - |
| jpeg-80 | 0.9782 | 0.9612 | 40.87 | 38.17 | 0.9481 | 0.9021 | 38.06 | 33.24 | 349423 | 0.163 | 1.000 | 5/5 | PASS |
| jpeg-90 | 0.9870 | 0.9742 | 45.36 | 40.65 | 0.9592 | 0.9195 | 41.57 | 33.99 | 509081 | 0.238 | 1.457 | 4/5 | PASS |
| webp-80 | 0.9675 | 0.9534 | 39.19 | 38.36 | 0.9384 | 0.8957 | 36.35 | 33.24 | 213109 | 0.100 | 0.610 | 2/5 | PASS |
| webp-90 | 0.9826 | 0.9735 | 42.46 | 41.38 | 0.9556 | 0.9201 | 38.43 | 34.06 | 370022 | 0.173 | 1.059 | 2/5 | PASS |
| jpeg-80>webp-80 | 0.9617 | 0.9455 | 37.66 | 36.41 | 0.9315 | 0.8863 | 35.44 | 32.52 | 214944 | 0.101 | 0.615 | 3/5 | FAIL |
| jpeg-80>jpeg-80 | 0.9781 | 0.9611 | 40.77 | 38.10 | 0.9480 | 0.9021 | 37.97 | 33.21 | 349456 | 0.163 | 1.000 | 1/5 | PASS |

## Limits

- JPEG: cv2 matched Chrome pixel for pixel on one small generated image. Not checked: photos, other
  Chrome versions, Safari, Firefox, Android. File sizes differ by a few percent.
- Resize is not matched: the browser uses canvas drawImage, the benchmark uses INTER_AREA. Not measured.
- WebP: cv2 is close to Chrome, not identical. Some browsers may not encode WebP from canvas at all
  (not checked).
- SSIM/PSNR are numbers, not a human test. cv2 ignores colour profiles (assumed).
