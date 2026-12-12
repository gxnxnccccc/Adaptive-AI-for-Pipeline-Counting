"""Fetch the pipe model from Roboflow into ../models/ (git-ignored). Filled in by the ML team.

Setup, from api/:
  .venv/Scripts/pip install roboflow          # not in requirements: only this script needs it
  add  ROBOFLOW_API_KEY=...  to api/.env      # never in this file: it is committed
  .venv/Scripts/python -m scripts.roboflow_weights
"""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
API_KEY = os.environ["ROBOFLOW_API_KEY"]
OUT_DIR = Path(__file__).resolve().parents[2] / "models"  # the YOLO image mounts models/best.pt from here

# --- Paste the Roboflow snippet below. Replace  api_key="..."  with  api_key=API_KEY. ---
