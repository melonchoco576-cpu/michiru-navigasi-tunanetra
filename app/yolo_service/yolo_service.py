import io
import os
import time
from pathlib import Path

import numpy as np
from fastapi import FastAPI, File, HTTPException, Response, UploadFile
from PIL import Image
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from ultralytics import YOLO

app = FastAPI(title="YOLO11s Inference Service - Navigasi Tunanetra", version="1.0.0")

MODEL_PATH = Path(os.getenv("YOLO_MODEL_PATH", "../../model/best.pt"))
CONF_THRES = float(os.getenv("YOLO_CONF_THRES", "0.22"))

YOLO_REQUEST_COUNT = Counter("yolo_requests_total", "Total permintaan inferensi YOLO", ["status"])
YOLO_LATENCY = Histogram(
    "yolo_inference_seconds",
    "Latensi inferensi model YOLO11s (detik)",
    buckets=(0.02, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)

model_yolo: YOLO | None = None


@app.on_event("startup")
def startup_event():
    global model_yolo
    if not MODEL_PATH.exists():
        raise FileNotFoundError(f"Model YOLO tidak ditemukan di {MODEL_PATH.resolve()}")
    model_yolo = YOLO(str(MODEL_PATH))


@app.get("/health/live")
def liveness_probe():
    return {"status": "alive"}


@app.get("/health/ready")
def readiness_probe():
    if model_yolo is None:
        raise HTTPException(status_code=503, detail="Model YOLO11s belum siap")
    return {"status": "ready", "model": MODEL_PATH.name, "num_classes": len(model_yolo.names)}


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/predict")
async def predict(file: UploadFile = File(...)):
    if model_yolo is None:
        YOLO_REQUEST_COUNT.labels(status="error_model").inc()
        raise HTTPException(status_code=503, detail="Model belum dimuat")

    mulai = time.perf_counter()
    try:
        isi_bytes = await file.read()
        img = Image.open(io.BytesIO(isi_bytes)).convert("RGB")
        lebar, tinggi = img.size
        img_np = np.array(img)

        hasil = model_yolo.predict(img_np, conf=CONF_THRES, verbose=False)[0]
        deteksi = []
        for box in hasil.boxes:
            cls_id = int(box.cls[0])
            deteksi.append(
                {
                    "kelas": model_yolo.names[cls_id],
                    "skor": round(float(box.conf[0]), 4),
                    "box": [round(float(v), 2) for v in box.xyxy[0].tolist()],
                }
            )

        durasi = time.perf_counter() - mulai
        YOLO_LATENCY.observe(durasi)
        YOLO_REQUEST_COUNT.labels(status="success").inc()

        return {
            "ukuran_gambar": [lebar, tinggi],
            "jumlah_objek": len(deteksi),
            "deteksi": deteksi,
            "latensi_ms": round(durasi * 1000, 2),
        }
    except Exception as e:
        YOLO_REQUEST_COUNT.labels(status="error_infer").inc()
        raise HTTPException(status_code=400, detail=f"Gagal memproses gambar: {str(e)}")