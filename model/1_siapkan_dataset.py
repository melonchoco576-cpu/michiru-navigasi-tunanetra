import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path
import cv2
import yaml

RAW_DIR = Path("dataset_raw")
OUT_DIR = Path("dataset_yolo")
SEED = 42


def baca_dan_bersihkan_anotasi(raw_dir: Path):
    classes_file = raw_dir / "_classes.txt"
    ann_file = raw_dir / "_annotations.txt"

    kelas = [c.strip().replace(" ", "_") for c in classes_file.read_text(encoding="utf-8").splitlines() if c.strip()]
    dataset = []
    jumlah_box_rusak = 0
    jumlah_gambar_hilang = 0

    for line in ann_file.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split()
        if not parts:
            continue

        img_name = parts[0]
        img_path = raw_dir / img_name
        if not img_path.exists():
            jumlah_gambar_hilang += 1
            continue

        img = cv2.imread(str(img_path))
        if img is None:
            jumlah_gambar_hilang += 1
            continue

        h_img, w_img = img.shape[:2]
        boxes_valid = []

        for item in parts[1:]:
            vals = item.split(",")
            if len(vals) < 5:
                jumlah_box_rusak += 1
                continue
            try:
                x1, y1, x2, y2, cls_id = map(int, vals[:5])
            except ValueError:
                jumlah_box_rusak += 1
                continue

            # Validasi indeks kelas dan batas koordinat gambar
            if not (0 <= cls_id < len(kelas)):
                jumlah_box_rusak += 1
                continue

            x1 = max(0, min(x1, w_img - 1))
            y1 = max(0, min(y1, h_img - 1))
            x2 = max(0, min(x2, w_img))
            y2 = max(0, min(y2, h_img))

            bw = x2 - x1
            bh = y2 - y1
            # Buang box yang terbalik (x1 >= x2) atau terlalu kecil (< 4 piksel)
            if bw < 4 or bh < 4:
                jumlah_box_rusak += 1
                continue

            xc = (x1 + x2) / 2.0 / w_img
            yc = (y1 + y2) / 2.0 / h_img
            wn = bw / float(w_img)
            hn = bh / float(h_img)
            boxes_valid.append((cls_id, xc, yc, wn, hn))

        if boxes_valid:
            dataset.append((img_path, boxes_valid))

    print(f"Total kelas       : {len(kelas)}")
    print(f"Gambar valid      : {len(dataset)}")
    print(f"Gambar hilang     : {jumlah_gambar_hilang}")
    print(f"Anotasi dibuang   : {jumlah_box_rusak}")
    return kelas, dataset


def stratified_split(dataset, train_ratio=0.75, val_ratio=0.15):
    """Membagi dataset berdasarkan kelas terlangka di setiap gambar agar distribusi seimbang."""
    rng = random.Random(SEED)
    freq_kelas = Counter()
    for _, boxes in dataset:
        for cls_id, *_ in boxes:
            freq_kelas[cls_id] += 1

    # Kelompokkan setiap gambar ke kelas paling langka yang dimilikinya
    kelompok = defaultdict(list)
    for item in dataset:
        _, boxes = item
        kelas_terlangka = min((b[0] for b in boxes), key=lambda c: freq_kelas[c])
        kelompok[kelas_terlangka].append(item)

    splits = {"train": [], "val": [], "test": []}
    for cls_id, items in kelompok.items():
        rng.shuffle(items)
        n = len(items)
        n_train = max(1, int(round(n * train_ratio)))
        n_val = max(1, int(round(n * val_ratio))) if n >= 3 else 0

        splits["train"].extend(items[:n_train])
        splits["val"].extend(items[n_train:n_train + n_val])
        splits["test"].extend(items[n_train + n_val:])

    return splits


def simpan_format_yolo(kelas, splits, out_dir: Path):
    if out_dir.exists():
        shutil.rmtree(out_dir)

    for split_name, items in splits.items():
        img_dir = out_dir / "images" / split_name
        lbl_dir = out_dir / "labels" / split_name
        img_dir.mkdir(parents=True, exist_ok=True)
        lbl_dir.mkdir(parents=True, exist_ok=True)

        distribusi = Counter()
        for img_path, boxes in items:
            shutil.copy2(img_path, img_dir / img_path.name)
            label_lines = []
            for cls_id, xc, yc, wn, hn in boxes:
                label_lines.append(f"{cls_id} {xc:.6f} {yc:.6f} {wn:.6f} {hn:.6f}")
                distribusi[kelas[cls_id]] += 1
            (lbl_dir / f"{img_path.stem}.txt").write_text("\n".join(label_lines), encoding="utf-8")

        print(f"\nSplit [{split_name.upper()}]: {len(items)} gambar, {sum(distribusi.values())} box")

    data_yaml = {
        "path": str(out_dir.resolve()),
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "nc": len(kelas),
        "names": {i: nama for i, nama in enumerate(kelas)},
    }
    with open(out_dir / "data.yaml", "w", encoding="utf-8") as f:
        yaml.safe_dump(data_yaml, f, sort_keys=False)

    print(f"\nKonfigurasi disimpan di: {out_dir / 'data.yaml'}")


if __name__ == "__main__":
    kelas, dataset = baca_dan_bersihkan_anotasi(RAW_DIR)
    splits = stratified_split(dataset)
    simpan_format_yolo(kelas, splits, OUT_DIR)