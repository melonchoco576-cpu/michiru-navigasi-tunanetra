import subprocess
import sys
import time
import requests

server = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "tts_service:app", "--host", "127.0.0.1", "--port", "8004"],
    cwd="app/tts_service",
)

try:
    print("Menunggu tts_service siap (mengunduh model suara Piper jika pertama kali)...")
    siap = False
    for _ in range(45):
        try:
            r = requests.get("http://127.0.0.1:8004/health/ready", timeout=2)
            if r.status_code == 200:
                print("Status Ready:", r.json())
                siap = True
                break
        except Exception:
            pass
        time.sleep(2)

    if not siap:
        raise RuntimeError("Server tts_service gagal siap dalam batas waktu.")

    # Uji 1: Peringatan Darurat Kendaraan
    res1 = requests.post(
        "http://127.0.0.1:8004/synthesize",
        json={"teks": "Danger, car very close in front of you. Stop now!", "darurat": True},
        timeout=15,
    )
    print("Uji 1 Status:", res1.status_code, "| Latensi:", res1.headers.get("X-TTS-Latency-Ms"), "ms")
    with open("uji_suara_darurat.wav", "wb") as f:
        f.write(res1.content)

    # Uji 2: Peringatan Pintu
    res2 = requests.post(
        "http://127.0.0.1:8004/synthesize",
        json={"teks": "Door in front of you. Slow down to open, or step right to pass.", "darurat": False},
        timeout=15,
    )
    print("Uji 2 Status:", res2.status_code, "| Latensi:", res2.headers.get("X-TTS-Latency-Ms"), "ms")
    with open("uji_suara_pintu.wav", "wb") as f:
        f.write(res2.content)

    print("BERHASIL! Silakan putar file uji_suara_darurat.wav dan uji_suara_pintu.wav.")
finally:
    server.terminate()