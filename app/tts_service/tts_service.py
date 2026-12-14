import os
import subprocess
import tempfile
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from huggingface_hub import hf_hub_download
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

app = FastAPI(title="Piper TTS Service - Navigasi Tunanetra", version="1.0.0")

PIPER_MODEL_DIR = Path(os.getenv("PIPER_MODEL_DIR", "./piper_models"))
DEFAULT_HF_REPO = "rhasspy/piper-voices"
DEFAULT_ONNX_FILE = "en/en_US/lessac/medium/en_US-lessac-medium.onnx"
DEFAULT_JSON_FILE = "en/en_US/lessac/medium/en_US-lessac-medium.onnx.json"

# Metrik Monitoring Produksi (Wajib MLOps & Resource Management)
TTS_REQUEST_COUNT = Counter("tts_requests_total", "Total permintaan sintesis suara", ["status"])
TTS_LATENCY = Histogram(
    "tts_latency_seconds",
    "Latensi sintesis audio Piper TTS (detik)",
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)


class TTSRequest(BaseModel):
    teks: str = Field(..., min_length=1, max_length=300, description="Kalimat instruksi navigasi")
    darurat: bool = Field(default=False, description="True jika jarak objek sangat dekat")


def dapatkan_model_piper() -> Path:
    """Mengambil model .onnx lokal; jika belum tersedia, mengunduh model terverifikasi."""
    PIPER_MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for file_onnx in sorted(PIPER_MODEL_DIR.rglob("*.onnx")):
        if Path(f"{file_onnx}.json").exists():
            return file_onnx

    onnx_path = hf_hub_download(
        repo_id=DEFAULT_HF_REPO,
        filename=DEFAULT_ONNX_FILE,
        local_dir=str(PIPER_MODEL_DIR),
    )
    hf_hub_download(
        repo_id=DEFAULT_HF_REPO,
        filename=DEFAULT_JSON_FILE,
        local_dir=str(PIPER_MODEL_DIR),
    )
    return Path(onnx_path)


MODEL_PIPER_PATH: Path | None = None


@app.on_event("startup")
def startup_event():
    global MODEL_PIPER_PATH
    MODEL_PIPER_PATH = dapatkan_model_piper()


@app.get("/health/live")
def liveness_probe():
    """Probe Kubernetes untuk memastikan proses container hidup."""
    return {"status": "alive"}


@app.get("/health/ready")
def readiness_probe():
    """Probe Kubernetes untuk memastikan model Piper .onnx siap melayani request."""
    if MODEL_PIPER_PATH is None or not MODEL_PIPER_PATH.exists():
        raise HTTPException(status_code=503, detail="Model Piper belum siap")
    return {"status": "ready", "model": MODEL_PIPER_PATH.name}


@app.get("/metrics")
def metrics():
    """Endpoint metrik untuk Prometheus."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/synthesize")
def synthesize_speech(req: TTSRequest):
    """Mengubah teks instruksi navigasi menjadi file audio WAV menggunakan Piper TTS."""
    if MODEL_PIPER_PATH is None or not MODEL_PIPER_PATH.exists():
        TTS_REQUEST_COUNT.labels(status="error_model").inc()
        raise HTTPException(status_code=503, detail="Model Piper tidak ditemukan")

    teks_bersih = " ".join(req.teks.strip().split())
    if not teks_bersih:
        TTS_REQUEST_COUNT.labels(status="error_input").inc()
        raise HTTPException(status_code=400, detail="Teks instruksi kosong")

    length_scale = "0.90" if req.darurat else "1.00"
    mulai = time.perf_counter()

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        wav_path = tmp.name

    try:
        cmd = [
            "piper",
            "--model",
            str(MODEL_PIPER_PATH),
            "--length_scale",
            length_scale,
            "--output_file",
            wav_path,
        ]
        hasil = subprocess.run(
            cmd,
            input=teks_bersih.encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=10,
            check=False,
        )

        if hasil.returncode != 0 or not os.path.exists(wav_path) or os.path.getsize(wav_path) <= 44:
            TTS_REQUEST_COUNT.labels(status="error_piper").inc()
            detail_err = hasil.stderr.decode("utf-8", errors="ignore")[:200]
            raise HTTPException(status_code=500, detail=f"Piper gagal memproses audio: {detail_err}")

        audio_bytes = Path(wav_path).read_bytes()
        durasi = time.perf_counter() - mulai
        TTS_LATENCY.observe(durasi)
        TTS_REQUEST_COUNT.labels(status="success").inc()

        return Response(
            content=audio_bytes,
            media_type="audio/wav",
            headers={
                "X-TTS-Latency-Ms": f"{durasi * 1000:.2f}",
                "X-Emergency-Mode": str(req.darurat).lower(),
            },
        )
    except subprocess.TimeoutExpired:
        TTS_REQUEST_COUNT.labels(status="error_timeout").inc()
        raise HTTPException(status_code=504, detail="Timeout saat sintesis audio Piper")
    finally:
        if os.path.exists(wav_path):
            os.remove(wav_path)