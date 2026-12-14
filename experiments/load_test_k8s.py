import time
import json
import zlib
import struct
import urllib.request
import subprocess
import statistics
from concurrent.futures import ThreadPoolExecutor, as_completed

GATEWAY_URL = "http://127.0.0.1:18001"

def buat_dummy_png(width=640, height=480):
    raw_rows = []
    for y in range(height):
        row = bytearray([0])
        if 140 <= y <= 400:
            row.extend(b"\x50\x50\x50" * 220 + b"\xc8\xc8\xc8" * 200 + b"\x50\x50\x50" * 220)
        else:
            row.extend(b"\x30\x30\x30" * width)
        raw_rows.append(bytes(row))
    raw_data = b"".join(raw_rows)

    def chunk(tag, data):
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw_data, 1)) + chunk(b"IEND", b"")

def kirim_satu_frame(frame_bytes, idx):
    boundary = "----MichiruLoadTestBoundary"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="frame_{idx}.png"\r\n'
        f"Content-Type: image/png\r\n\r\n"
    ).encode("utf-8") + frame_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    req = urllib.request.Request(
        f"{GATEWAY_URL}/navigate",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            resp.read()
            ms = (time.perf_counter() - t0) * 1000
            return True, ms, resp.status
    except Exception as e:
        ms = (time.perf_counter() - t0) * 1000
        return False, ms, str(e)

def ambil_kubectl_top():
    try:
        out = subprocess.check_output(["kubectl", "top", "pods"], stderr=subprocess.STDOUT, text=True)
        return out.strip()
    except Exception as e:
        return f"info: {e}"

def jalankan_skenario(nama, total_req, concurrency, frame_bytes):
    print(f"\n=== SKENARIO: {nama} (Total={total_req} req, Concurrency={concurrency}) ===")
    latencies = []
    sukses = 0
    gagal = 0
    t_mulai = time.perf_counter()

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(kirim_satu_frame, frame_bytes, i) for i in range(total_req)]
        for f in as_completed(futures):
            ok, ms, _ = f.result()
            latencies.append(ms)
            if ok:
                sukses += 1
            else:
                gagal += 1

    durasi_total = time.perf_counter() - t_mulai
    lat_sorted = sorted(latencies)
    p50 = statistics.median(lat_sorted)
    p95 = lat_sorted[min(int(len(lat_sorted) * 0.95), len(lat_sorted) - 1)]
    p99 = lat_sorted[min(int(len(lat_sorted) * 0.99), len(lat_sorted) - 1)]
    throughput = total_req / durasi_total
    top_pods = ambil_kubectl_top()

    hasil = {
        "skenario": nama,
        "total_request": total_req,
        "concurrency": concurrency,
        "sukses": sukses,
        "gagal": gagal,
        "success_rate_persen": round((sukses / total_req) * 100, 2),
        "throughput_rps": round(throughput, 2),
        "latency_p50_ms": round(p50, 2),
        "latency_p95_ms": round(p95, 2),
        "latency_p99_ms": round(p99, 2),
        "kubectl_top_pods": top_pods,
    }
    print(f"Sukses: {sukses}/{total_req} ({hasil['success_rate_persen']}%) | Throughput: {hasil['throughput_rps']} req/s")
    print(f"Latency -> p50: {hasil['latency_p50_ms']} ms | p95: {hasil['latency_p95_ms']} ms | p99: {hasil['latency_p99_ms']} ms")
    print("Resource Pod (kubectl top pods):\n" + top_pods)
    return hasil

if __name__ == "__main__":
    frame = buat_dummy_png()
    kirim_satu_frame(frame, 0)
    semua_hasil = [
        jalankan_skenario("1. Beban Rendah (1 User)", total_req=10, concurrency=1, frame_bytes=frame),
        jalankan_skenario("2. Beban Sedang (3 User Simultan)", total_req=24, concurrency=3, frame_bytes=frame),
        jalankan_skenario("3. Beban Tinggi (6 User Simultan)", total_req=36, concurrency=6, frame_bytes=frame),
    ]
    with open("experiments/hasil_load_test_k8s.json", "w", encoding="utf-8") as f:
        json.dump(semua_hasil, f, indent=2)
    print("\n[SELESAI] Hasil lengkap tersimpan di experiments/hasil_load_test_k8s.json")
