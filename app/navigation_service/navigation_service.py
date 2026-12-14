import time
from typing import List

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel

from position_action import (
    buat_instruksi_inggris,
    buat_semua_instruksi_rinci,
)

app = FastAPI(title="Navigation Logic Service - Navigasi Tunanetra", version="1.0.0")

NAV_REQUEST_COUNT = Counter("navigation_requests_total", "Total permintaan keputusan navigasi", ["status"])
NAV_LATENCY = Histogram("navigation_latency_seconds", "Latensi komputasi logika navigasi (detik)")


class ObjekDeteksi(BaseModel):
    kelas: str
    skor: float
    box: List[float]


class NavigationRequest(BaseModel):
    ukuran_gambar: List[int]
    deteksi: List[ObjekDeteksi]


@app.get("/health/live")
def liveness_probe():
    return {"status": "alive"}


@app.get("/health/ready")
def readiness_probe():
    return {"status": "ready"}


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/decide")
def decide_navigation(req: NavigationRequest):
    mulai = time.perf_counter()
    lebar, tinggi = req.ukuran_gambar[0], req.ukuran_gambar[1]
    data_deteksi = [d.model_dump() for d in req.deteksi]

    hasil_rinci = buat_semua_instruksi_rinci(data_deteksi, (lebar, tinggi))

    if not hasil_rinci:
        durasi = time.perf_counter() - mulai
        NAV_LATENCY.observe(durasi)
        NAV_REQUEST_COUNT.labels(status="clear").inc()
        return {
            "ada_rintangan": False,
            "darurat": False,
            "teks_id": "Tidak ada rintangan terdeteksi. Tetap gunakan tongkat Anda.",
            "teks_tts": "Path looks clear ahead. Continue carefully with your cane.",
            "detail": None,
            "latensi_ms": round(durasi * 1000, 2),
        }

    utama = hasil_rinci[0]
    teks_id = f"{utama['peringatan']} {utama['saran']}"
    teks_tts = buat_instruksi_inggris(utama)
    darurat = utama["jarak"] == "sangat dekat"

    durasi = time.perf_counter() - mulai
    NAV_LATENCY.observe(durasi)
    NAV_REQUEST_COUNT.labels(status="obstacle").inc()

    return {
        "ada_rintangan": True,
        "darurat": darurat,
        "teks_id": teks_id,
        "teks_tts": teks_tts,
        "detail": utama,
        "latensi_ms": round(durasi * 1000, 2),
    }