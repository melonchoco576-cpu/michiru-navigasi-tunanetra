import random
import shutil
from pathlib import Path
import cv2
from ultralytics import YOLO
from position_action import NAMA_OBJEK, buat_semua_instruksi_rinci

MODEL_PATH = Path("hasil_training_uas/weights/best.pt")
TEST_IMG_DIR = Path("dataset_yolo/images/test")
TEST_LBL_DIR = Path("dataset_yolo/labels/test")
OUT_DIR = Path("hasil_uji")
JUMLAH_FOTO_UJI = 20   # Ubah ke 334 jika ingin menguji semua foto test set
CONF_THRES = 0.22
SEED_DEMO = 42


def baca_gt_yolo(lbl_path: Path, w_img: int, h_img: int, names: dict):
    gt = []
    if not lbl_path.exists():
        return gt
    for line in lbl_path.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split()
        if len(parts) < 5:
            continue
        cls_id = int(parts[0])
        xc, yc, wn, hn = map(float, parts[1:5])
        x1 = (xc - wn / 2.0) * w_img
        y1 = (yc - hn / 2.0) * h_img
        x2 = (xc + wn / 2.0) * w_img
        y2 = (yc + hn / 2.0) * h_img
        gt.append({"kelas": names[cls_id], "skor": 1.0, "box": (x1, y1, x2, y2)})
    return gt


def main():
    model = YOLO(str(MODEL_PATH))
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True)

    semua_foto = sorted(TEST_IMG_DIR.glob("*.*"))
    rng = random.Random(SEED_DEMO)
    sampel_foto = rng.sample(semua_foto, min(JUMLAH_FOTO_UJI, len(semua_foto)))

    jml_benar, jml_salah, jml_diam = 0, 0, 0

    for idx, img_path in enumerate(sampel_foto, 1):
        img = cv2.imread(str(img_path))
        h_img, w_img = img.shape[:2]

        # 1. Baca daftar label asli (Ground Truth)
        gt_list = baca_gt_yolo(TEST_LBL_DIR / f"{img_path.stem}.txt", w_img, h_img, model.names)
        kelas_asli_en = {g["kelas"] for g in gt_list}
        daftar_nama_asli = sorted({NAMA_OBJEK.get(k, k) for k in kelas_asli_en})
        teks_label_asli = ", ".join(daftar_nama_asli) if daftar_nama_asli else "tidak ada objek"

        # 2. Prediksi model YOLO11s + Logika Instruksi Navigasi
        res = model.predict(img, conf=CONF_THRES, verbose=False)[0]
        pred_list = []
        for b in res.boxes:
            x1, y1, x2, y2 = b.xyxy[0].tolist()
            cls_name = model.names[int(b.cls[0])]
            conf = float(b.conf[0])
            pred_list.append({"kelas": cls_name, "skor": conf, "box": (x1, y1, x2, y2)})

        instruksi = buat_semua_instruksi_rinci(pred_list, (w_img, h_img))

        # 3. Tentukan Status: BENAR / SALAH / DIAM
        if not instruksi:
            status = "DIAM"
            teks_tebakan = "Tidak ada rintangan."
            jml_diam += 1
        else:
            ins = instruksi[0]
            teks_tebakan = f"{ins['peringatan']} {ins['saran']}"
            if ins["kelas"] in kelas_asli_en:
                status = "BENAR"
                jml_benar += 1
            else:
                status = "SALAH"
                jml_salah += 1

        print(f"Foto {idx:>2} | label asli: {teks_label_asli:<30} | tebakan: {teks_tebakan} -> {status}")

        # 4. Gambar bounding box & simpan dengan format nama foto_01_BENAR.jpg
        vis = img.copy()
        warna_box = (0, 210, 0) if status == "BENAR" else ((0, 0, 230) if status == "SALAH" else (0, 200, 255))
        for p in pred_list:
            x1, y1, x2, y2 = map(int, p["box"])
            nama_id = NAMA_OBJEK.get(p["kelas"], p["kelas"])
            cv2.rectangle(vis, (x1, y1), (x2, y2), warna_box, 2)
            cv2.putText(
                vis,
                f"{nama_id} ({p['skor']:.2f})",
                (x1, max(20, y1 - 6)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                warna_box,
                2,
            )

        nama_file_out = f"foto_{idx:02d}_{status}.jpg"
        cv2.imwrite(str(OUT_DIR / nama_file_out), vis)

    print(f"\nBENAR {jml_benar} | SALAH {jml_salah} | DIAM {jml_diam} dari {len(sampel_foto)} foto uji")
    print(f"Gambar hasil ada di folder {OUT_DIR}")


if __name__ == "__main__":
    main()