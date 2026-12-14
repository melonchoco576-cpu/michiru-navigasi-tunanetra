import shutil
from collections import Counter
from pathlib import Path
import cv2
from ultralytics import YOLO
from position_action import buat_semua_instruksi_rinci

# Sudah disesuaikan langsung dengan nama folder hasil ekstrakmu: hasil_training_uas
MODEL_PATH = Path("hasil_training_uas/weights/best.pt")
TEST_IMG_DIR = Path("dataset_yolo/images/test")
TEST_LBL_DIR = Path("dataset_yolo/labels/test")
OUT_DIR = Path("hasil_uji_uas")
CONF_THRES = 0.35
IOU_MATCH = 0.50


def hitung_iou(box_a, box_b):
    x1 = max(box_a[0], box_b[0])
    y1 = max(box_a[1], box_b[1])
    x2 = min(box_a[2], box_b[2])
    y2 = min(box_a[3], box_b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area_a = max(0.0, box_a[2] - box_a[0]) * max(0.0, box_a[3] - box_a[1])
    area_b = max(0.0, box_b[2] - box_b[0]) * max(0.0, box_b[3] - box_b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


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
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Model tidak ditemukan di {MODEL_PATH}. Pastikan folder hasil_training_uas berisi subfolder weights/best.pt"
        )
    if not TEST_IMG_DIR.exists():
        raise FileNotFoundError(
            f"Folder {TEST_IMG_DIR} tidak ditemukan. Jalankan 1_siapkan_dataset.py terlebih dahulu."
        )

    model = YOLO(str(MODEL_PATH))
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True)

    tp_cls, fp_cls, fn_cls = Counter(), Counter(), Counter()
    nav_sesuai, nav_total = 0, 0
    foto_test = sorted(TEST_IMG_DIR.glob("*.*"))

    for idx, img_path in enumerate(foto_test, 1):
        img = cv2.imread(str(img_path))
        h_img, w_img = img.shape[:2]
        gt_list = baca_gt_yolo(TEST_LBL_DIR / f"{img_path.stem}.txt", w_img, h_img, model.names)

        res = model.predict(img, conf=CONF_THRES, verbose=False)[0]
        pred_list = []
        for b in res.boxes:
            x1, y1, x2, y2 = b.xyxy[0].tolist()
            cls_name = model.names[int(b.cls[0])]
            conf = float(b.conf[0])
            pred_list.append({"kelas": cls_name, "skor": conf, "box": (x1, y1, x2, y2)})

        # Evaluasi Deteksi Objek per Kelas (IoU >= 0.50)
        gt_terpakai = set()
        for pred in sorted(pred_list, key=lambda x: -x["skor"]):
            best_iou, best_j = 0.0, -1
            for j, gt in enumerate(gt_list):
                if j in gt_terpakai or gt["kelas"] != pred["kelas"]:
                    continue
                iou = hitung_iou(pred["box"], gt["box"])
                if iou > best_iou:
                    best_iou, best_j = iou, j
            if best_iou >= IOU_MATCH:
                tp_cls[pred["kelas"]] += 1
                gt_terpakai.add(best_j)
            else:
                fp_cls[pred["kelas"]] += 1

        for j, gt in enumerate(gt_list):
            if j not in gt_terpakai:
                fn_cls[gt["kelas"]] += 1

        # Evaluasi Keputusan Logika Navigasi (Prediksi vs Ground Truth)
        ins_pred = buat_semua_instruksi_rinci(pred_list, (w_img, h_img))
        ins_gt = buat_semua_instruksi_rinci(gt_list, (w_img, h_img))
        if ins_gt:
            nav_total += 1
            if ins_pred and (
                ins_pred[0]["kelas"] == ins_gt[0]["kelas"]
                and ins_pred[0]["posisi"] == ins_gt[0]["posisi"]
            ):
                nav_sesuai += 1

        # Simpan 30 sampel visualisasi beserta instruksi navigasinya
        if idx <= 30:
            vis = img.copy()
            for p in pred_list:
                x1, y1, x2, y2 = map(int, p["box"])
                cv2.rectangle(vis, (x1, y1), (x2, y2), (0, 220, 0), 2)
                cv2.putText(
                    vis,
                    f"{p['kelas']} {p['skor']:.2f}",
                    (x1, max(18, y1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (0, 220, 0),
                    2,
                )
            cv2.imwrite(str(OUT_DIR / f"uas_{idx:03d}_{img_path.name}"), vis)

    print("\n" + "=" * 68)
    print(f"{'KELAS':<18} | {'TP':>4} | {'FP':>4} | {'FN':>4} | {'PREC':>6} | {'REC':>6} | {'F1':>6}")
    print("-" * 68)
    semua_kelas = [model.names[i] for i in sorted(model.names)]
    for k in semua_kelas:
        tp, fp, fn = tp_cls[k], fp_cls[k], fn_cls[k]
        p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        r = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * p * r / (p + r) if (p + r) > 0 else 0.0
        print(f"{k:<18} | {tp:>4} | {fp:>4} | {fn:>4} | {p:>6.3f} | {r:>6.3f} | {f1:>6.3f}")

    tot_tp, tot_fp, tot_fn = sum(tp_cls.values()), sum(fp_cls.values()), sum(fn_cls.values())
    micro_p = tot_tp / (tot_tp + tot_fp) if (tot_tp + tot_fp) > 0 else 0.0
    micro_r = tot_tp / (tot_tp + tot_fn) if (tot_tp + tot_fn) > 0 else 0.0
    micro_f1 = 2 * micro_p * micro_r / (micro_p + micro_r) if (micro_p + micro_r) > 0 else 0.0
    akurasi_nav = (nav_sesuai / nav_total * 100.0) if nav_total > 0 else 0.0

    print("=" * 68)
    print(f"TOTAL DETEKSI (IoU >= {IOU_MATCH}) -> Precision: {micro_p:.4f} | Recall: {micro_r:.4f} | F1: {micro_f1:.4f}")
    print(f"AKURASI KEPUTUSAN NAVIGASI (Kelas & Posisi Prioritas) : {nav_sesuai}/{nav_total} ({akurasi_nav:.2f}%)")
    print("=" * 68)


if __name__ == "__main__":
    main()