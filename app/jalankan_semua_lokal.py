import subprocess
import sys
import time

services = [
    ("YOLO Service (8002)", [sys.executable, "-m", "uvicorn", "yolo_service:app", "--host", "127.0.0.1", "--port", "8002"], "app/yolo_service"),
    ("Navigation Service (8003)", [sys.executable, "-m", "uvicorn", "navigation_service:app", "--host", "127.0.0.1", "--port", "8003"], "app/navigation_service"),
    ("TTS Service (8004)", [sys.executable, "-m", "uvicorn", "tts_service:app", "--host", "127.0.0.1", "--port", "8004"], "app/tts_service"),
    ("Gateway + Web UI (8001)", [sys.executable, "-m", "uvicorn", "gateway_service:app", "--host", "127.0.0.1", "--port", "8001"], "app/gateway_service"),
]

procs = []
try:
    for nama, cmd, folder in services:
        print(f"Menyalakan {nama}...")
        p = subprocess.Popen(cmd, cwd=folder)
        procs.append((nama, p))
        time.sleep(1.5)

    print("\n" + "=" * 60)
    print("SEMUA 4 MICROSERVICE AKTIF!")
    print("Buka browser dan kunjungi: http://127.0.0.1:8001")
    print("Tekan Ctrl + C di terminal ini untuk menghentikan semua service.")
    print("=" * 60 + "\n")

    while True:
        time.sleep(1)
except KeyboardInterrupt:
    print("\nMenghentikan semua microservice...")
finally:
    for nama, p in procs:
        p.terminate()