# YOLO confidence sweep

Note: 5 phone photos of real pipe loads (re-saved, not camera originals). Hand counts by Tang 2026-12-11 for photo_02 and photo_05 only (the others are too large to count by hand), counted on the numbered-box images, so they may lean towards the model's boxes.

Date: 2026-12-11, model sha256 6cca917f693ff9e9..., ultralytics 8.4.232, imgsz 1280, max_det 1000, CPU

Photos: 5 (5 measured), hand counts: 2. Model load 2.23 s, first detect 2.25 s (includes predictor setup), then warm s per photo in the table.

| Photo | Size | @0.25 | @0.50 | @0.75 | @0.95 | Agn. off @0.25 | Agn. off @0.95 | Max conf | Classes @0.25 | Warm s | Hand | Err % @0.25 | Err % @0.50 | Err % @0.75 | Err % @0.95 | Flag |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| photo_01 | 1108x1477 | 481 | 481 | 481 | 0 | 481 | 0 | 0.84 | circular pipe 481 | 0.31 | - | - | - | - | - |  |
| photo_02 | 1108x1477 | 36 | 35 | 35 | 0 | 36 | 0 | 0.94 | circular pipe 36 | 0.31 | 36 | +0.0 | -2.8 | -2.8 | -100.0 |  |
| photo_03 | 3060x4080 | 419 | 419 | 415 | 0 | 419 | 0 | 0.86 | circular pipe 419 | 0.38 | - | - | - | - | - |  |
| photo_04 | 3060x4080 | 746 | 744 | 734 | 0 | 746 | 0 | 0.88 | no hole pipe 746 | 0.37 | - | - | - | - | - |  |
| photo_05 | 3060x4080 | 58 | 57 | 56 | 0 | 58 | 0 | 0.91 | no hole pipe 57; rectagular pipe 1 | 0.37 | 58 | +0.0 | -1.7 | -3.4 | -100.0 |  |
| Total (2 photos with hand count) | - | 94 | 92 | 91 | 0 | - | - | - | - | - | 94 | +0.0 | -2.1 | -3.2 | -100.0 |  |
| Mean abs error % (2 photos with hand count) | - | - | - | - | - | - | - | - | - | - | - | 0.0 | 2.3 | 3.1 | 100.0 |  |

Possible cap undercount (count at 0.25 >= 90% of max_det 1000): none

## How to read

- Counts = pipes the API adapter returns at that confidence cut-off, agnostic NMS on (the API setting).
  Close numbers at 0.25 and 0.50 mean the cut-off barely matters for that photo.
- Agn. off = NMS per class. More boxes than at the same conf with it on = some pipes got two classes
  and would be counted twice without agnostic NMS.
- Max conf = most confident box at 0.25. Below 0.95 means a 0.95 cut-off counts 0 on that photo.
- Hand = Tang's count. The % columns = (model - hand) / hand: + = extra boxes (false positives, doubles),
  - = missed pipes. The annotated images (boxes at 0.25, numbered in the adapter's order) show which.
  Without hand counts nothing here is validated.
- A matching count (Err +0.0) does not prove every box is right: extra boxes and missed pipes can cancel out.
  Only the annotated images show that.
- Training overlap not checked: these photos may or may not be in the model's training data.
- CAP? = count at 0.25 is >= 90% of max_det: boxes past the cap are dropped silently (undercount risk).
- Warm s = median of 3 full adapter calls (decode + predict + boxes) on this PC's CPU, not the API round trip.
