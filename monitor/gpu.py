"""
GPU and Ollama state. nvtop is an interactive screen and cannot be embedded, so
this reads the same numbers from nvidia-smi and Ollama's /api/ps. Everything
degrades to {"available": False, ...}; nothing here may raise.
"""

from __future__ import annotations

import json
import subprocess
import urllib.request
from typing import Dict, Optional

QUERY = "memory.used,memory.total,utilization.gpu,temperature.gpu"


def parse_smi(text: str) -> Optional[Dict]:
    """Parse `--format=csv,noheader,nounits` output (first GPU)."""
    for line in text.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 4:
            try:
                used, total, util, temp = (float(p) for p in parts[:4])
            except ValueError:
                return None
            return {"mem_used_mb": used, "mem_total_mb": total,
                    "util_pct": util, "temp_c": temp}
    return None


def read_smi(runner=subprocess.run) -> Dict:
    try:
        out = runner(["nvidia-smi", f"--query-gpu={QUERY}", "--format=csv,noheader,nounits"],
                     capture_output=True, text=True, timeout=5)
        if out.returncode != 0:
            return {"available": False, "reason": (out.stderr or "nvidia-smi failed").strip()}
        parsed = parse_smi(out.stdout)
        return {"available": True, **parsed} if parsed else {"available": False, "reason": "unparseable"}
    except Exception as e:
        return {"available": False, "reason": str(e)}


def parse_ps(payload: Dict) -> Dict:
    """Ollama /api/ps -> per-model share of weights in VRAM, plus a CPU-fallback flag."""
    models = []
    for m in payload.get("models", []):
        size, vram = m.get("size") or 0, m.get("size_vram") or 0
        models.append({"model": m.get("model") or m.get("name"), "size": size,
                       "size_vram": vram, "gpu_fraction": (vram / size) if size else None})
    # Partial offload is expected on this 4 GB card; a fallback means NO vram at all.
    cpu_fallback = bool(models) and all(not m["size_vram"] for m in models)
    return {"reachable": True, "models": models, "cpu_fallback": cpu_fallback}


def read_ollama(url: str = "http://localhost:11434/api/ps", opener=urllib.request.urlopen) -> Dict:
    try:
        with opener(url, timeout=3) as r:
            return parse_ps(json.load(r))
    except Exception as e:
        return {"reachable": False, "models": [], "cpu_fallback": False, "reason": str(e)}


def sample(runner=subprocess.run, opener=urllib.request.urlopen) -> Dict:
    import time
    return {"ts": time.time(), "gpu": read_smi(runner), "ollama": read_ollama(opener=opener)}
