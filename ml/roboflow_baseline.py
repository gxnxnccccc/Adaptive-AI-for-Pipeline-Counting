"""Baseline: counting error of the hosted Roboflow workflow on the same split count_eval.py uses.

Sends every photo of the split to Roboflow's servers (counts against the plan's quota).
Setup, from the repo root:
  ml/.venv/Scripts/pip install inference-sdk     # only this script needs it
  add  ROBOFLOW_API_KEY=...  to api/.env         # never in this file: it is committed
  ml/.venv/Scripts/python ml/roboflow_baseline.py datasets/v9-prep test
"""

import os
import statistics
import sys
from pathlib import Path

from dotenv import load_dotenv
from inference_sdk import InferenceConfiguration, InferenceHTTPClient

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / "api" / ".env")

client = InferenceHTTPClient(api_url="https://serverless.roboflow.com", api_key=os.environ["ROBOFLOW_API_KEY"]).configure(
    InferenceConfiguration(api_key_transport="header")
)


def count(result) -> int | None:
    """Number of detections in a workflow result: the first 'predictions' list found, however deep."""
    if isinstance(result, dict):
        if isinstance(result.get("predictions"), list):
            return len(result["predictions"])
        values = result.values()
    elif isinstance(result, list):
        values = result
    else:
        return None
    return next((n for n in map(count, values) if n is not None), None)


assert count([{"out": {"image": {}, "predictions": [1, 2, 3]}}]) == 3
assert count({"predictions": {"predictions": [1]}}) == 1
assert count({"count": 5}) is None

data, split = Path(sys.argv[1]), sys.argv[2]
err, truth = [], []
for img in sorted((data / split / "images").iterdir()):
    label = data / split / "labels" / (img.stem + ".txt")
    n = sum(1 for r in label.read_text().splitlines() if r.strip()) if label.exists() else 0
    result = client.run_workflow(
        workspace_name="test-evhfg", workflow_id="final-project-8-v8-logic", images={"image": str(img)}, use_cache=True
    )
    got = count(result)
    if got is None:
        sys.exit(f"no 'predictions' list in the workflow output; first result:\n{result}")
    err.append(got - n)
    truth.append(n)

mae = statistics.mean(abs(e) for e in err)
pct = statistics.mean(abs(e) / n for e, n in zip(err, truth) if n) * 100
within5 = sum(abs(e) <= max(1, 0.05 * n) for e, n in zip(err, truth)) / len(err) * 100
print(f"Roboflow workflow, {split}: {len(err)} photos  MAE {mae:.2f}  mean |err| {pct:.1f}%  within 5%: {within5:.1f}%  bias {statistics.mean(err):+.2f}")
