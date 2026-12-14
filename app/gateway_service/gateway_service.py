import base64
import os
import time

import requests
from fastapi import FastAPI, File, HTTPException, Response, UploadFile
from fastapi.responses import HTMLResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

app = FastAPI(title="Michiru - API Gateway & Web UI Navigasi Tunanetra", version="2.3.1")

YOLO_URL = os.getenv("YOLO_SERVICE_URL", "http://127.0.0.1:8002")
NAV_URL = os.getenv("NAVIGATION_SERVICE_URL", "http://127.0.0.1:8003")
TTS_URL = os.getenv("TTS_SERVICE_URL", "http://127.0.0.1:8004")

GW_REQUEST_COUNT = Counter("gateway_requests_total", "Total request end-to-end gateway", ["status"])
GW_E2E_LATENCY = Histogram(
    "gateway_e2e_latency_seconds",
    "Latensi total end-to-end dari gambar masuk sampai audio siap",
    buckets=(0.1, 0.25, 0.5, 1.0, 2.0, 5.0),
)


@app.get("/health/live")
def liveness_probe():
    return {"status": "alive"}


@app.get("/health/ready")
def readiness_probe():
    return {"status": "ready"}


@app.get("/metrics")
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/", response_class=HTMLResponse)
def web_ui():
    return """
    <!DOCTYPE html>
    <html lang="id">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
        <title>Michiru — Asisten Navigasi Tunanetra</title>
        <style>
            :root {
                --burgundy-dark: #591429;
                --burgundy: #881337;
                --burgundy-mid: #9f1239;
                --rose-accent: #be185d;
                --pink-soft: #fdf2f5;
                --pink-blush: #fce7ee;
                --pink-border: #f5c2d1;
                --hud-dark: rgba(34, 12, 20, 0.78);
            }
            * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
            body {
                margin: 0;
                padding: 0;
                font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
                background: #2a0a14;
                display: flex;
                justify-content: center;
                min-height: 100vh;
            }
            .app-shell {
                position: relative;
                width: 100%;
                max-width: 480px;
                background: var(--pink-soft);
                display: flex;
                flex-direction: column;
                height: 100vh;
                max-height: 100vh;
                overflow: hidden;
                box-shadow: 0 0 40px rgba(0, 0, 0, 0.45);
            }

            /* Welcome Voice Onboarding Screen */
            .welcome-screen {
                position: absolute;
                inset: 0;
                z-index: 50;
                background: linear-gradient(160deg, #fdf2f5 0%, #fce7ee 45%, #f8d0de 100%);
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: space-between;
                padding: 36px 24px;
                text-align: center;
                transition: opacity 0.35s ease, visibility 0.35s ease;
            }
            .welcome-screen.hidden {
                opacity: 0;
                visibility: hidden;
                pointer-events: none;
            }
            .welcome-badge {
                background: rgba(136, 19, 55, 0.1);
                color: var(--burgundy);
                font-size: 12px;
                font-weight: 800;
                letter-spacing: 1px;
                padding: 6px 16px;
                border-radius: 999px;
                text-transform: uppercase;
            }
            .welcome-title {
                margin: 14px 0 6px 0;
                font-size: 32px;
                font-weight: 800;
                color: var(--burgundy-dark);
                letter-spacing: 0.4px;
                line-height: 1.2;
            }
            .welcome-subtitle {
                margin: 0 0 10px 0;
                font-size: 13px;
                font-weight: 700;
                color: var(--rose-accent);
            }
            .welcome-desc {
                margin: 0 auto;
                font-size: 14px;
                color: #70243b;
                max-width: 310px;
                line-height: 1.5;
            }
            .btn-welcome-center {
                width: 220px;
                height: 220px;
                border-radius: 50%;
                border: 8px solid rgba(255, 255, 255, 0.88);
                background: linear-gradient(145deg, var(--burgundy), var(--rose-accent));
                color: white;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                gap: 8px;
                cursor: pointer;
                box-shadow: 0 18px 40px rgba(136, 19, 55, 0.35), 0 0 0 12px rgba(190, 24, 93, 0.12);
                transition: transform 0.15s ease;
            }
            .btn-welcome-center:active {
                transform: scale(0.95);
            }
            .btn-welcome-icon {
                font-size: 46px;
                line-height: 1;
            }
            .btn-welcome-label {
                font-size: 16px;
                font-weight: 800;
                letter-spacing: 0.5px;
            }
            .btn-welcome-sub {
                font-size: 11px;
                color: #fbcfe8;
                font-weight: 600;
            }
            .voice-status-pill {
                background: white;
                color: var(--burgundy);
                border: 1.5px solid var(--pink-border);
                padding: 10px 18px;
                border-radius: 999px;
                font-size: 13px;
                font-weight: 700;
                cursor: pointer;
                box-shadow: 0 4px 12px rgba(136, 19, 55, 0.08);
            }

            /* Camera Viewport Area */
            .viewport {
                position: relative;
                flex: 1;
                background: #1c0b11;
                overflow: hidden;
                display: flex;
                flex-direction: column;
                justify-content: space-between;
            }
            video, #previewImage {
                position: absolute;
                inset: 0;
                width: 100%;
                height: 100%;
                object-fit: cover;
                z-index: 1;
            }
            #previewImage { display: none; }

            .idle-overlay {
                position: absolute;
                inset: 0;
                z-index: 2;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                text-align: center;
                padding: 28px;
                background: radial-gradient(circle at center, #3b1220 0%, #1d0810 100%);
                color: var(--pink-blush);
            }
            .idle-overlay h2 {
                margin: 0 0 8px 0;
                font-size: 22px;
                color: #ffffff;
            }
            .idle-overlay p {
                margin: 0;
                font-size: 13px;
                color: #f9a8d4;
                max-width: 300px;
                line-height: 1.5;
            }

            /* HUD Top Overlay */
            .hud-top {
                position: relative;
                z-index: 10;
                padding: 14px 14px 0 14px;
                display: flex;
                flex-direction: column;
                gap: 8px;
            }
            .pill-row {
                display: flex;
                flex-wrap: wrap;
                gap: 8px;
                align-items: center;
            }
            .hud-pill {
                background: var(--hud-dark);
                backdrop-filter: blur(8px);
                color: #fff1f5;
                padding: 7px 14px;
                border-radius: 999px;
                font-size: 13px;
                font-weight: 600;
                display: inline-flex;
                align-items: center;
                gap: 8px;
                border: 1px solid rgba(244, 114, 182, 0.25);
            }
            .dot-live {
                width: 9px;
                height: 9px;
                border-radius: 50%;
                background: #34d399;
                box-shadow: 0 0 8px #34d399;
            }

            /* 3-Zone Direction Grid */
            .zone-grid {
                display: grid;
                grid-template-columns: repeat(3, 1fr);
                gap: 8px;
                margin-top: 4px;
            }
            .zone-card {
                background: rgba(255, 245, 247, 0.92);
                backdrop-filter: blur(6px);
                border-radius: 12px;
                padding: 8px 6px;
                text-align: center;
                border: 1.5px solid var(--pink-border);
                transition: all 0.2s ease;
            }
            .zone-label {
                font-size: 11px;
                font-weight: 700;
                color: var(--burgundy-dark);
                margin-bottom: 2px;
            }
            .zone-state {
                font-size: 12px;
                font-weight: 800;
                letter-spacing: 0.4px;
                color: var(--burgundy);
            }
            .zone-warn {
                background: rgba(120, 53, 15, 0.92);
                border-color: #fbbf24;
            }
            .zone-warn .zone-label { color: #fde68a; }
            .zone-warn .zone-state { color: #ffffff; }
            .zone-danger {
                background: rgba(136, 19, 55, 0.95);
                border-color: #fda4af;
            }
            .zone-danger .zone-label { color: #fecdd3; }
            .zone-danger .zone-state { color: #ffffff; }

            /* HUD Bottom Overlay */
            .hud-bottom {
                position: relative;
                z-index: 10;
                padding: 0 14px 14px 14px;
                display: flex;
                flex-direction: column;
                gap: 8px;
            }
            .legend-bar {
                align-self: flex-end;
                background: var(--hud-dark);
                color: #ffe4e6;
                padding: 5px 12px;
                border-radius: 999px;
                font-size: 11px;
                font-weight: 600;
                display: inline-flex;
                align-items: center;
                gap: 10px;
            }
            .legend-dot {
                width: 8px;
                height: 8px;
                border-radius: 50%;
                display: inline-block;
                margin-right: 4px;
            }
            .detect-list {
                display: flex;
                flex-direction: column;
                gap: 8px;
                max-height: 165px;
                overflow-y: auto;
            }
            .detect-card {
                background: rgba(255, 255, 255, 0.96);
                border-radius: 16px;
                padding: 12px 14px;
                display: flex;
                align-items: center;
                justify-content: space-between;
                box-shadow: 0 6px 18px rgba(42, 10, 20, 0.25);
                border: 1px solid var(--pink-border);
            }
            .detect-left {
                display: flex;
                align-items: center;
                gap: 12px;
            }
            .octagon-alert {
                width: 34px;
                height: 34px;
                border-radius: 10px;
                background: var(--burgundy);
                color: white;
                display: flex;
                align-items: center;
                justify-content: center;
                font-weight: 900;
                font-size: 18px;
                flex-shrink: 0;
            }
            .detect-tag {
                font-size: 10px;
                font-weight: 800;
                letter-spacing: 0.6px;
                color: var(--rose-accent);
                text-transform: uppercase;
            }
            .detect-title {
                font-size: 15px;
                font-weight: 700;
                color: #1f0910;
            }
            .dist-badge {
                background: var(--burgundy);
                color: white;
                font-size: 13px;
                font-weight: 800;
                padding: 6px 12px;
                border-radius: 999px;
                white-space: nowrap;
            }

            /* Main Instruction Banner */
            .main-banner {
                background: rgba(28, 8, 15, 0.92);
                backdrop-filter: blur(10px);
                border: 2px solid var(--rose-accent);
                border-radius: 16px;
                padding: 14px 16px;
                color: white;
                display: flex;
                align-items: flex-start;
                gap: 12px;
                box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
            }
            .main-banner.danger {
                border-color: #fb7185;
                background: rgba(76, 5, 25, 0.95);
            }
            .main-banner.safe {
                border-color: #34d399;
                background: rgba(17, 24, 39, 0.9);
            }
            .banner-icon {
                font-size: 20px;
                line-height: 1.2;
            }
            .banner-text {
                font-size: 15px;
                font-weight: 700;
                line-height: 1.4;
                margin: 0;
            }
            .banner-sub {
                font-size: 11px;
                color: #fbcfe8;
                margin-top: 4px;
            }

            /* Bottom Navigation Bar */
            .bottom-bar {
                background: var(--pink-soft);
                border-top: 1.5px solid var(--pink-border);
                padding: 14px 28px;
                display: flex;
                align-items: center;
                justify-content: space-between;
                z-index: 20;
            }
            .btn-side {
                width: 50px;
                height: 50px;
                border-radius: 14px;
                border: 1.5px solid var(--pink-border);
                background: white;
                color: var(--burgundy);
                display: flex;
                align-items: center;
                justify-content: center;
                cursor: pointer;
                font-size: 20px;
                box-shadow: 0 2px 8px rgba(136, 19, 55, 0.08);
            }
            .btn-side.muted {
                background: var(--burgundy);
                color: white;
                border-color: var(--burgundy);
            }
            .btn-center-cam {
                width: 66px;
                height: 66px;
                border-radius: 50%;
                border: 4px solid var(--pink-blush);
                background: linear-gradient(135deg, var(--burgundy), var(--rose-accent));
                color: white;
                display: flex;
                align-items: center;
                justify-content: center;
                cursor: pointer;
                font-size: 24px;
                box-shadow: 0 6px 18px rgba(136, 19, 55, 0.35);
                transition: transform 0.12s ease;
            }
            .btn-center-cam:active { transform: scale(0.94); }
            .btn-center-cam.active {
                background: linear-gradient(135deg, #be123c, #e11d48);
                box-shadow: 0 0 0 5px rgba(225, 29, 72, 0.25);
            }
        </style>
    </head>
    <body>
        <div class="app-shell">
            <!-- Layar Sambutan Suara Michiru -->
            <div id="welcomeScreen" class="welcome-screen">
                <div>
                    <span class="welcome-badge">Michiru &bull; 道る</span>
                    <h1 class="welcome-title">Selamat Datang di Michiru</h1>
                    <p class="welcome-subtitle">Asisten Navigasi Suara Tunanetra</p>
                    <p class="welcome-desc">Tekan tombol besar di bagian tengah layar untuk masuk dan mengaktifkan kamera pemandu suara secara otomatis.</p>
                </div>

                <button id="btnMulaiMichiru" class="btn-welcome-center" onclick="event.stopPropagation(); masukSistemNavigasi();" aria-label="Mulai Michiru">
                    <span class="btn-welcome-icon">&#128247;</span>
                    <span class="btn-welcome-label">MULAI MICHIRU</span>
                    <span class="btn-welcome-sub">Ketuk Bagian Tengah</span>
                </button>

                <button id="voiceStatusPill" class="voice-status-pill" onclick="event.stopPropagation(); putarSalamPembuka(true);">
                    &#128266; Panduan Suara Bahasa Indonesia
                </button>
            </div>

            <!-- Main Camera & HUD Viewport -->
            <div class="viewport">
                <video id="videoPreview" autoplay playsinline muted></video>
                <img id="previewImage" alt="Preview Gambar">
                <canvas id="canvasCapture" style="display:none;"></canvas>

                <div id="idleOverlay" class="idle-overlay">
                    <h2>Michiru AI</h2>
                    <p>Tekan tombol kamera burgundy di bawah untuk mulai memindai rintangan secara real-time, atau ikon galeri di kanan untuk menguji foto.</p>
                </div>

                <!-- HUD Top -->
                <div class="hud-top">
                    <div class="pill-row">
                        <div class="hud-pill">
                            <span>&#129517;</span>
                            <span id="modeLabel">Michiru: Navigasi</span>
                        </div>
                        <div class="hud-pill">
                            <span class="dot-live"></span>
                            <span id="watchTimer">Menunggu kamera</span>
                        </div>
                    </div>

                    <div class="zone-grid">
                        <div id="zoneLeft" class="zone-card">
                            <div class="zone-label">Kiri</div>
                            <div class="zone-state">AMAN</div>
                        </div>
                        <div id="zoneCenter" class="zone-card">
                            <div class="zone-label">&rarr; Tengah</div>
                            <div class="zone-state">AMAN</div>
                        </div>
                        <div id="zoneRight" class="zone-card">
                            <div class="zone-label">Kanan</div>
                            <div class="zone-state">AMAN</div>
                        </div>
                    </div>
                </div>

                <!-- HUD Bottom -->
                <div class="hud-bottom">
                    <div class="legend-bar">
                        <span><i class="legend-dot" style="background:#34d399;"></i>Jalur</span>
                        <span><i class="legend-dot" style="background:#fb7185;"></i>Bahaya</span>
                    </div>

                    <div id="detectList" class="detect-list"></div>

                    <div id="mainBanner" class="main-banner safe">
                        <div id="bannerIcon" class="banner-icon">&#9888;</div>
                        <div>
                            <p id="instruksiId" class="banner-text">Michiru siap. Tekan tombol kamera di bawah untuk memulai panduan suara.</p>
                            <div id="metaSub" class="banner-sub">Michiru AI &bull; YOLO11s &bull; Navigation &bull; Piper TTS</div>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Bottom Control Bar -->
            <div class="bottom-bar">
                <button id="btnMute" class="btn-side" onclick="toggleMute()" title="Bisukan / Nyalakan Suara">&#128266;</button>
                <button id="btnCamToggle" class="btn-center-cam" onclick="toggleKamera()" title="Mulai / Hentikan Kamera">&#128247;</button>
                <button class="btn-side" onclick="document.getElementById('fileInput').click()" title="Unggah Foto">&#128444;</button>
                <input type="file" id="fileInput" accept="image/*" style="display:none;" onchange="kirimGambar()">
            </div>
        </div>

        <script>
            let streamKamera = null;
            let timerKamera = null;
            let timerDetik = null;
            let detikTerakhir = 0;
            let sedangMemproses = false;
            let sedangBicara = false;
            let suaraDibisukan = false;
            let salamSudahBerbunyi = false;
            let sudahMasukNavigasi = false;
            let teksTerakhir = "";
            let waktuBicaraTerakhir = 0;
            let voiceIdCache = null;

            const TEKS_SAMBUTAN = "Selamat datang di Michiru, asisten navigasi tunanetra. Tekan tombol besar di bagian tengah layar untuk masuk dan mengaktifkan kamera navigasi.";

            function cariSuaraIndonesia() {
                if (!('speechSynthesis' in window)) return null;
                const voices = window.speechSynthesis.getVoices() || [];
                const cocok = voices.find(v => {
                    const lang = (v.lang || "").toLowerCase();
                    const nama = (v.name || "").toLowerCase();
                    return lang.startsWith("id") || nama.includes("indonesia") || nama.includes("bahasa");
                });
                voiceIdCache = cocok || null;
                return voiceIdCache;
            }

            function ucapkanBahasaIndonesia(teks, rate = 1.0, paksa = false) {
                if (!teks || suaraDibisukan) return false;
                if (!('speechSynthesis' in window)) return false;

                const suaraIndo = cariSuaraIndonesia();
                if (!suaraIndo) {
                    const pill = document.getElementById('voiceStatusPill');
                    if (pill) pill.innerHTML = "&#128263; Suara Bahasa Indonesia tidak tersedia di perangkat";
                    return false;
                }

                const sekarang = Date.now();
                if (!paksa && (sedangBicara || window.speechSynthesis.speaking || sekarang - waktuBicaraTerakhir < 1500)) {
                    return false;
                }

                window.speechSynthesis.cancel();
                const ucapan = new SpeechSynthesisUtterance(teks);
                ucapan.voice = suaraIndo;
                ucapan.lang = suaraIndo.lang || 'id-ID';
                ucapan.rate = rate;
                ucapan.volume = 1.0;

                sedangBicara = true;
                waktuBicaraTerakhir = sekarang;

                const resetStatus = () => { sedangBicara = false; };
                ucapan.onend = resetStatus;
                ucapan.onerror = resetStatus;

                window.speechSynthesis.speak(ucapan);
                setTimeout(resetStatus, 5500);
                return true;
            }

            function putarSalamPembuka(paksaUlang = false) {
                if (sudahMasukNavigasi) return;
                if (salamSudahBerbunyi && !paksaUlang) return;

                const pill = document.getElementById('voiceStatusPill');
                const berhasil = ucapkanBahasaIndonesia(TEKS_SAMBUTAN, 0.98, paksaUlang);
                if (berhasil) {
                    salamSudahBerbunyi = true;
                    if (pill) pill.innerHTML = "&#128266; Panduan Suara Aktif (Ketuk untuk Ulangi)";
                }
            }

            document.addEventListener('DOMContentLoaded', () => cariSuaraIndonesia());
            window.addEventListener('load', () => {
                cariSuaraIndonesia();
                setTimeout(() => putarSalamPembuka(false), 350);
            });
            if ('speechSynthesis' in window) {
                window.speechSynthesis.onvoiceschanged = () => {
                    cariSuaraIndonesia();
                    if (!salamSudahBerbunyi && !sudahMasukNavigasi) {
                        putarSalamPembuka(false);
                    }
                };
            }

            ['pointerdown', 'touchstart'].forEach(evtName => {
                document.addEventListener(evtName, () => {
                    if (!sudahMasukNavigasi && !salamSudahBerbunyi) {
                        putarSalamPembuka(false);
                    }
                }, { passive: true });
            });

            document.addEventListener('keydown', (e) => {
                if (!sudahMasukNavigasi && (e.key === 'Enter' || e.key === ' ')) {
                    masukSistemNavigasi();
                }
            });

            async function masukSistemNavigasi() {
                sudahMasukNavigasi = true;
                const welcomeEl = document.getElementById('welcomeScreen');
                welcomeEl.classList.add('hidden');
                if ('speechSynthesis' in window) {
                    window.speechSynthesis.cancel();
                }
                sedangBicara = false;
                await mulaiKamera();
            }

            function toggleMute() {
                suaraDibisukan = !suaraDibisukan;
                const btn = document.getElementById('btnMute');
                if (suaraDibisukan) {
                    btn.classList.add('muted');
                    btn.innerHTML = "&#128263;";
                    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
                    sedangBicara = false;
                } else {
                    btn.classList.remove('muted');
                    btn.innerHTML = "&#128266;";
                }
            }

            function apakahSedangAudioAktif() {
                const browserBicara = ('speechSynthesis' in window) && window.speechSynthesis.speaking;
                return sedangBicara || browserBicara;
            }

            function bunyikanPeringatan(teksId, darurat) {
                if (suaraDibisukan || !teksId) return;
                ucapkanBahasaIndonesia(teksId, darurat ? 1.12 : 1.0, false);
            }

            function perbaruiZona(deteksiList) {
                const zLeft = document.getElementById('zoneLeft');
                const zCenter = document.getElementById('zoneCenter');
                const zRight = document.getElementById('zoneRight');

                const statusZona = { left: 0, center: 0, right: 0 };

                (deteksiList || []).forEach(obj => {
                    const box = obj.box || [0, 0, 100, 100];
                    const xCenter = (box[0] + box[2]) / 2;
                    const tinggiBox = box[3] - box[1];
                    const level = tinggiBox > 260 ? 2 : 1;

                    if (xCenter < 220) statusZona.left = Math.max(statusZona.left, level);
                    else if (xCenter > 420) statusZona.right = Math.max(statusZona.right, level);
                    else statusZona.center = Math.max(statusZona.center, level);
                });

                const applyZone = (el, lvl) => {
                    el.className = 'zone-card' + (lvl === 2 ? ' zone-danger' : lvl === 1 ? ' zone-warn' : '');
                    el.querySelector('.zone-state').innerText = lvl === 2 ? 'BAHAYA' : lvl === 1 ? 'HATI-HATI' : 'AMAN';
                };

                applyZone(zLeft, statusZona.left);
                applyZone(zCenter, statusZona.center);
                applyZone(zRight, statusZona.right);
            }

            function estimasiJarakCm(box) {
                if (!box || box.length < 4) return 120;
                const tinggi = Math.max(20, box[3] - box[1]);
                const cm = Math.round(18000 / tinggi);
                return Math.min(350, Math.max(15, cm));
            }

            function tampilkanHasil(data, dariKamera = false) {
                detikTerakhir = 0;
                perbaruiZona(data.deteksi_mentah);

                const listEl = document.getElementById('detectList');
                listEl.innerHTML = "";
                if (data.deteksi_mentah && data.deteksi_mentah.length > 0) {
                    data.deteksi_mentah.slice(0, 2).forEach(item => {
                        const jarakCm = estimasiJarakCm(item.box);
                        const persen = Math.round(item.skor * 100);
                        const card = document.createElement('div');
                        card.className = 'detect-card';
                        card.innerHTML = `
                            <div class="detect-left">
                                <div class="octagon-alert">!</div>
                                <div>
                                    <div class="detect-tag">TERDETEKSI (${persen}%)</div>
                                    <div class="detect-title">Ada ${item.kelas} di depan</div>
                                </div>
                            </div>
                            <div class="dist-badge">${jarakCm} cm</div>
                        `;
                        listEl.appendChild(card);
                    });
                }

                const banner = document.getElementById('mainBanner');
                banner.className = data.darurat ? 'main-banner danger' : (data.ada_rintangan ? 'main-banner' : 'main-banner safe');
                document.getElementById('instruksiId').innerText = data.teks_id;
                document.getElementById('metaSub').innerText =
                    `Total: ${data.total_latensi_ms} ms | YOLO: ${data.rincian_latensi.yolo_ms} ms | Nav: ${data.rincian_latensi.nav_ms} ms | TTS: ${data.rincian_latensi.tts_ms} ms`;

                if (!dariKamera || data.ada_rintangan || data.teks_id !== teksTerakhir) {
                    teksTerakhir = data.teks_id;
                    bunyikanPeringatan(data.teks_id, data.darurat);
                }
            }

            async function toggleKamera() {
                if (streamKamera) {
                    hentikanKamera();
                } else {
                    await mulaiKamera();
                }
            }

            async function mulaiKamera() {
                try {
                    streamKamera = await navigator.mediaDevices.getUserMedia({
                        video: { facingMode: "environment" },
                        audio: false
                    });

                    const video = document.getElementById('videoPreview');
                    const imgPrev = document.getElementById('previewImage');
                    imgPrev.style.display = 'none';
                    video.srcObject = streamKamera;
                    await video.play();

                    document.getElementById('idleOverlay').style.display = 'none';
                    const btnCam = document.getElementById('btnCamToggle');
                    btnCam.classList.add('active');
                    btnCam.innerHTML = "&#9208;";
                    document.getElementById('modeLabel').innerText = "Michiru: Navigasi";

                    detikTerakhir = 0;
                    if (timerDetik) clearInterval(timerDetik);
                    timerDetik = setInterval(() => {
                        detikTerakhir += 1;
                        document.getElementById('watchTimer').innerText = `Mengawasi ${detikTerakhir} dtk lalu`;
                    }, 1000);

                    if (timerKamera) clearInterval(timerKamera);
                    timerKamera = setInterval(kirimFrameKamera, 2500);
                    setTimeout(kirimFrameKamera, 1200);
                } catch (err) {
                    alert("Gagal mengakses kamera: " + err.message);
                }
            }

            function hentikanKamera() {
                if (timerKamera) { clearInterval(timerKamera); timerKamera = null; }
                if (timerDetik) { clearInterval(timerDetik); timerDetik = null; }
                if ('speechSynthesis' in window) window.speechSynthesis.cancel();
                sedangBicara = false;

                if (streamKamera) {
                    streamKamera.getTracks().forEach(t => t.stop());
                    streamKamera = null;
                }

                const btnCam = document.getElementById('btnCamToggle');
                btnCam.classList.remove('active');
                btnCam.innerHTML = "&#128247;";
                document.getElementById('watchTimer').innerText = "Kamera dijeda";
            }

            function kirimFrameKamera() {
                const video = document.getElementById('videoPreview');
                const canvas = document.getElementById('canvasCapture');

                if (!streamKamera || sedangMemproses || apakahSedangAudioAktif()) return;
                if (video.videoWidth === 0 || video.videoHeight === 0) return;

                sedangMemproses = true;
                canvas.width = video.videoWidth;
                canvas.height = video.videoHeight;
                canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);

                canvas.toBlob(async (blob) => {
                    try {
                        if (!blob) return;
                        const formData = new FormData();
                        formData.append("file", blob, "frame.jpg");
                        const res = await fetch("/navigate", { method: "POST", body: formData });
                        const data = await res.json();
                        if (res.ok) {
                            tampilkanHasil(data, true);
                        }
                    } catch (e) {
                        console.error(e);
                    } finally {
                        sedangMemproses = false;
                    }
                }, "image/jpeg", 0.8);
            }

            async function kirimGambar() {
                const input = document.getElementById('fileInput');
                const file = input.files[0];
                if (!file) return;

                if (streamKamera) hentikanKamera();

                const imgPrev = document.getElementById('previewImage');
                imgPrev.src = URL.createObjectURL(file);
                imgPrev.style.display = 'block';
                document.getElementById('idleOverlay').style.display = 'none';
                document.getElementById('modeLabel').innerText = "Michiru: Deteksi Foto";
                document.getElementById('watchTimer').innerText = "Menganalisis foto...";

                const formData = new FormData();
                formData.append("file", file);

                const res = await fetch("/navigate", { method: "POST", body: formData });
                const data = await res.json();
                if (!res.ok) {
                    alert("Error: " + (data.detail || res.status));
                    return;
                }
                document.getElementById('watchTimer').innerText = "Foto selesai dianalisis";
                tampilkanHasil(data, false);
                input.value = "";
            }
        </script>
    </body>
    </html>
    """


@app.post("/navigate")
async def navigate_pipeline(file: UploadFile = File(...)):
    mulai_e2e = time.perf_counter()
    try:
        image_bytes = await file.read()
        files = {"file": (file.filename or "frame.jpg", image_bytes, file.content_type or "image/jpeg")}

        # 1. Kirim ke YOLO11s Service
        r_yolo = requests.post(f"{YOLO_URL}/predict", files=files, timeout=15)
        r_yolo.raise_for_status()
        data_yolo = r_yolo.json()

        # 2. Kirim hasil deteksi ke Navigation Logic Service
        payload_nav = {
            "deteksi": data_yolo["deteksi"],
            "ukuran_gambar": data_yolo["ukuran_gambar"],
        }
        r_nav = requests.post(f"{NAV_URL}/decide", json=payload_nav, timeout=10)
        r_nav.raise_for_status()
        data_nav = r_nav.json()

        # 3. Kirim instruksi teks ke Piper TTS Service
        mulai_tts = time.perf_counter()
        payload_tts = {
            "teks": data_nav["teks_tts"],
            "darurat": data_nav["darurat"],
        }
        r_tts = requests.post(f"{TTS_URL}/synthesize", json=payload_tts, timeout=15)
        r_tts.raise_for_status()
        tts_ms = round((time.perf_counter() - mulai_tts) * 1000, 2)

        audio_b64 = base64.b64encode(r_tts.content).decode("utf-8")

        total_durasi = time.perf_counter() - mulai_e2e
        GW_E2E_LATENCY.observe(total_durasi)
        GW_REQUEST_COUNT.labels(status="success").inc()

        return {
            "ada_rintangan": data_nav["ada_rintangan"],
            "darurat": data_nav["darurat"],
            "teks_id": data_nav["teks_id"],
            "teks_tts": data_nav["teks_tts"],
            "detail": data_nav["detail"],
            "deteksi_mentah": data_yolo["deteksi"],
            "audio_wav_base64": audio_b64,
            "total_latensi_ms": round(total_durasi * 1000, 2),
            "rincian_latensi": {
                "yolo_ms": data_yolo["latensi_ms"],
                "nav_ms": data_nav["latensi_ms"],
                "tts_ms": tts_ms,
            },
        }
    except Exception as e:
        GW_REQUEST_COUNT.labels(status="error").inc()
        raise HTTPException(status_code=502, detail=f"Kegagalan orkestrasi microservice: {str(e)}")
