NAMA_OBJEK = {
    "pothole": "lubang jalan",
    "bad_road": "jalan rusak",
    "puddle": "genangan air",
    "obstacle": "penghalang",
    "roadblock": "penghalang jalan",
    "car": "mobil",
    "motorcycle": "sepeda motor",
    "pedestrian": "pejalan kaki",
    "chair": "kursi",
    "tree": "pohon",
    "plant_pot": "pot tanaman",
    "pole": "tiang",
    "drain": "saluran air terbuka",
    "stair": "tangga",
    "fence": "pagar",
    "gate_barrier": "palang jalan",
    "door": "pintu",
    "street_vendor": "gerobak pedagang",
    "garbage_bin": "tempat sampah",
    "left_turn": "belokan kiri",
    "right_turn": "belokan kanan",
    "zebra_cross": "zebra cross",
    "river": "sungai",
}

KELAS_PERMUKAAN_TANAH = {"pothole", "drain", "puddle", "bad_road", "zebra_cross"}
KELAS_LUBANG = {"pothole", "drain", "puddle", "bad_road"}
KELAS_KENDARAAN = {"car", "motorcycle"}
KELAS_BELOKAN = {"left_turn", "right_turn"}
KELAS_PENGHALANG = {
    "obstacle",
    "roadblock",
    "gate_barrier",
    "fence",
    "pole",
    "tree",
    "plant_pot",
    "chair",
    "garbage_bin",
    "pedestrian",
    "street_vendor",
}
KELAS_BUKAN_HALANGAN = {"zebra_cross", "left_turn", "right_turn", "door"}

# Bobot tingkat bahaya bagi keselamatan pengguna tunanetra
BOBOT_BAHAYA = {
    "car": 1.45,
    "motorcycle": 1.45,
    "river": 1.45,
    "drain": 1.35,
    "pothole": 1.35,
    "stair": 1.30,
    "roadblock": 1.15,
    "bad_road": 1.15,
    "pedestrian": 1.10,
    "puddle": 1.10,
    "pole": 1.05,
    "gate_barrier": 1.05,
    "door": 1.00,
    "zebra_cross": 0.90,
}

# Ambang adaptif: permukaan tanah kontrasnya rendah sehingga butuh sensitivitas lebih tinggi
MIN_CONFIDENCE = 0.35
MIN_CONFIDENCE_TANAH = 0.22

BATAS_OBJEK_JAUH = 0.50
BATAS_TUTUP_ZONA = 0.25


def _lolos_confidence(objek):
    kelas = str(objek.get("kelas", "")).lower()
    skor = float(objek.get("skor", 1.0))
    batas = MIN_CONFIDENCE_TANAH if kelas in KELAS_PERMUKAAN_TANAH else MIN_CONFIDENCE
    return skor >= batas


def nama_objek(kelas):
    """Nama Indonesia untuk kelas; kelas yang belum ada di NAMA_OBJEK tetap bisa dipakai."""
    kelas = str(kelas).lower()
    return NAMA_OBJEK.get(kelas, kelas.replace("_", " "))


def tentukan_posisi(box, lebar_gambar):
    x1, _, x2, _ = box
    titik_tengah = (x1 + x2) / 2.0
    if titik_tengah < lebar_gambar / 3.0:
        return "kiri"
    elif titik_tengah > 2.0 * lebar_gambar / 3.0:
        return "kanan"
    return "depan"


def tentukan_arah_rinci(box, lebar_gambar):
    """Arah lebih halus: kiri, kiri depan, depan, kanan depan, kanan."""
    x1, _, x2, _ = box
    t = ((x1 + x2) / 2.0) / lebar_gambar
    if t < 1.0 / 6.0:
        return "kiri"
    if t < 1.0 / 3.0:
        return "kiri depan"
    if t <= 2.0 / 3.0:
        return "depan"
    if t <= 5.0 / 6.0:
        return "kanan depan"
    return "kanan"


def tingkat_kedekatan(box, tinggi_gambar, kelas=None):
    """Menentukan kedekatan berdasarkan geometri objek (vertikal vs permukaan tanah)."""
    _, y1, _, y2 = box
    posisi_bawah = max(0.0, min(1.0, y2 / tinggi_gambar))
    tinggi_objek = max(0.0, y2 - y1)
    rasio = tinggi_objek / tinggi_gambar

    # Objek datar di permukaan jalan diukur dari posisi tepi bawah terhadap kaki pengguna
    if kelas and str(kelas).lower() in KELAS_PERMUKAAN_TANAH:
        if posisi_bawah >= 0.85:
            return "sangat dekat"
        elif posisi_bawah >= 0.68:
            return "dekat"
        elif posisi_bawah >= 0.48:
            return "cukup dekat"
        return "belum dekat"

    indeks_dekat = 0.55 * posisi_bawah + 0.45 * rasio
    if indeks_dekat >= 0.72 or rasio >= 0.65:
        return "sangat dekat"
    elif indeks_dekat >= 0.55 or rasio >= 0.40:
        return "dekat"
    elif indeks_dekat >= 0.38 or rasio >= 0.20:
        return "cukup dekat"
    return "belum dekat"


def hitung_skor_kedekatan(box, ukuran_gambar, kelas=None):
    lebar, tinggi = ukuran_gambar
    x1, y1, x2, y2 = box
    posisi_bawah = max(0.0, min(1.0, y2 / tinggi))
    lebar_objek = max(0.0, x2 - x1)
    tinggi_objek = max(0.0, y2 - y1)
    luas_normal = (lebar_objek * tinggi_objek) / max(1.0, lebar * tinggi)

    cx = (x1 + x2) / 2.0
    faktor_jalur = 1.15 if (lebar / 3.0 <= cx <= 2.0 * lebar / 3.0) else 0.90
    bobot = BOBOT_BAHAYA.get(str(kelas).lower(), 1.0) if kelas else 1.0

    skor_dasar = 0.70 * posisi_bawah + 0.30 * luas_normal
    return skor_dasar * bobot * faktor_jalur


def pilih_objek_terdekat(hasil_deteksi, ukuran_gambar):
    kandidat = [o for o in hasil_deteksi if _lolos_confidence(o)]
    if not kandidat:
        return None
    return max(
        kandidat,
        key=lambda objek: hitung_skor_kedekatan(objek["box"], ukuran_gambar, objek.get("kelas"))
        * (0.5 + 0.5 * min(max(float(objek.get("skor", 1.0)), 0.0), 1.0)),
    )


STRATEGI_UTAMA = ("skor", "terdekat", "gabungan")


def pilih_objek_utama(hasil_deteksi, ukuran_gambar, strategi="terdekat"):
    """Pilih objek utama yang diumumkan kepada pengguna."""
    kandidat = [o for o in hasil_deteksi if _lolos_confidence(o)]
    if not kandidat:
        return None
    if strategi == "terdekat":
        return pilih_objek_terdekat(kandidat, ukuran_gambar)
    if strategi == "gabungan":
        return max(
            kandidat,
            key=lambda o: 0.4 * min(max(float(o["skor"]), 0.0), 1.0)
            + 0.6 * hitung_skor_kedekatan(o["box"], ukuran_gambar, o.get("kelas")),
        )
    return max(kandidat, key=lambda o: float(o["skor"]))


def _tumpang_tindih_horizontal(box, kiri, kanan):
    x1, _, x2, _ = box
    return max(0.0, min(x2, kanan) - max(x1, kiri))


def hitung_jalur_aman(hasil_deteksi, ukuran_gambar, objek_utama):
    """Mengecek apakah jalur kiri atau kanan bebas dari halangan yang sudah dekat."""
    lebar, tinggi = ukuran_gambar
    zona = lebar / 3.0
    ambang = BATAS_TUTUP_ZONA * zona
    kiri_aman, kanan_aman = True, True
    for objek in hasil_deteksi:
        if objek is objek_utama:
            continue
        if not _lolos_confidence(objek):
            continue
        if str(objek["kelas"]).lower() in KELAS_BUKAN_HALANGAN:
            continue
        if objek["box"][3] / tinggi < BATAS_OBJEK_JAUH:
            continue
        if _tumpang_tindih_horizontal(objek["box"], 0, zona) >= ambang:
            kiri_aman = False
        if _tumpang_tindih_horizontal(objek["box"], 2.0 * zona, lebar) >= ambang:
            kanan_aman = False
    return kiri_aman, kanan_aman


def _opsi_arah_aman(posisi, box, lebar, kiri_aman, kanan_aman):
    """Mengembalikan arah menghindar yang aman ('kanan', 'kiri', atau None jika keduanya terhalang)."""
    if posisi == "kiri":
        return "kanan" if kanan_aman else None
    if posisi == "kanan":
        return "kiri" if kiri_aman else None

    # Objek tepat di depan
    if kiri_aman and kanan_aman:
        titik_tengah = (box[0] + box[2]) / 2.0
        return "kanan" if titik_tengah < lebar / 2.0 else "kiri"
    if kanan_aman:
        return "kanan"
    if kiri_aman:
        return "kiri"
    return None


def _saran_menghindar(nama, posisi, box, lebar, kiri_aman, kanan_aman):
    """Tindakan menghindar yang aman berdasarkan ketersediaan ruang kiri/kanan."""
    arah_aman = _opsi_arah_aman(posisi, box, lebar, kiri_aman, kanan_aman)
    if posisi in ("kiri", "kanan"):
        if arah_aman:
            return f"Geser sedikit ke {arah_aman}."
        sisi_lain = "kanan" if posisi == "kiri" else "kiri"
        return f"Sisi {sisi_lain} juga ada rintangan. Jalan sangat pelan sambil meraba jalur dengan tongkat."

    if arah_aman:
        return f"Geser ke {arah_aman} untuk menghindari {nama}."
    return "Kedua sisi terhalang. Tetap berhenti dan raba jalur atau minta bantuan."


def _gabung(*kalimat):
    return " ".join(k for k in kalimat if k)


def buat_instruksi_rinci(kelas, box, ukuran_gambar, jalur_kiri_aman=False, jalur_kanan_aman=False):
    """Menghasilkan instruksi navigasi yang aman, manusiawi, dan tidak menyesatkan."""
    lebar, tinggi = ukuran_gambar
    kelas = str(kelas).lower()
    nama = nama_objek(kelas)
    posisi = tentukan_posisi(box, lebar)
    jarak = tingkat_kedekatan(box, tinggi, kelas=kelas)
    dekat = jarak in ("dekat", "sangat dekat")
    sangat_dekat = jarak == "sangat dekat"
    arah_detail = tentukan_arah_rinci(box, lebar)
    arah_aman = _opsi_arah_aman(posisi, box, lebar, jalur_kiri_aman, jalur_kanan_aman)

    if posisi == "depan":
        letak = "di depan Anda"
    elif arah_detail.endswith("depan"):
        letak = f"di depan sebelah {posisi} Anda"
    else:
        letak = f"di sebelah {posisi} Anda"

    menghindar = _saran_menghindar(nama, posisi, box, lebar, jalur_kiri_aman, jalur_kanan_aman)

    # 1. BELOKAN (orientasi jalur tanpa memaksa berbelok jika bukan tujuan)
    if kelas in KELAS_BELOKAN:
        arah = "kiri" if kelas == "left_turn" else "kanan"
        if posisi == "depan":
            if sangat_dekat:
                peringatan = f"Ada belokan {arah} tepat di depan Anda."
                saran = f"Pelankan langkah, hadap {arah} jika ingin berbelok."
            else:
                peringatan = f"Ada belokan {arah} di depan Anda."
                saran = f"Bersiap hadap {arah} jika ingin berbelok."
        else:
            peringatan = f"Ada jalur belokan {arah} {letak}."
            saran = f"Hadap {arah} jika ingin masuk, atau tetap jalan lurus."

    # 2. ZEBRA CROSS (tidak menyuruh langsung menyeberang tanpa memastikan keamanan)
    elif kelas == "zebra_cross":
        if sangat_dekat:
            peringatan = "Anda tepat di tepi zebra cross."
            saran = "Berhenti, dengarkan suara kendaraan dari kedua arah sampai benar-benar aman sebelum menyeberang."
        else:
            peringatan = f"Ada zebra cross {letak}."
            saran = "Pelankan langkah menuju tepi penyeberangan dan dengarkan lalu lintas."

    # 3. TANGGA (risiko jatuh tinggi)
    elif kelas == "stair":
        if sangat_dekat:
            peringatan = f"Awas, ada tangga sangat dekat {letak}."
            saran = "Berhenti sekarang! Raba anak tangga dengan tongkat atau kaki sebelum melangkah."
        else:
            peringatan = f"Awas, ada tangga {letak}."
            saran = "Pelankan jalan dan siapkan tongkat untuk meraba batas tangga."

    # 4. PINTU (dua pilihan jelas: buka untuk masuk ATAU geser untuk melewati)
    elif kelas == "door":
        if sangat_dekat and posisi == "depan":
            peringatan = "Ada pintu tepat di depan Anda."
            if arah_aman:
                saran = f"Berhenti. Ulurkan tangan meraba gagang jika ingin membuka, atau geser ke {arah_aman} untuk melewati."
            else:
                saran = "Berhenti. Ulurkan tangan untuk meraba gagang atau daun pintu."
        elif posisi == "depan":
            peringatan = "Ada pintu di depan Anda."
            if arah_aman:
                saran = f"Pelankan jalan dan ulurkan tangan jika ingin membuka, atau geser ke {arah_aman} untuk melewati."
            else:
                saran = "Pelankan jalan dan ulurkan tangan untuk memeriksa pintu."
        else:
            peringatan = f"Ada pintu {letak}."
            saran = f"Ulurkan tangan ke {posisi} jika ingin membuka, atau tetap jalan lurus."

    # 5. SUNGAI / TEPIAN BERBAHAYA
    elif kelas == "river":
        peringatan = f"Bahaya, ada sungai {letak}."
        saran = _gabung("Berhenti dan menjauh dari tepi.", menghindar)

    # 6. LUBANG, JALAN RUSAK, SALURAN AIR, GENANGAN
    elif kelas in KELAS_LUBANG:
        if sangat_dekat and posisi == "depan":
            peringatan = f"Awas, ada {nama} tepat di depan kaki Anda."
            saran = _gabung("Berhenti dan raba dengan tongkat.", menghindar)
        elif posisi == "depan":
            peringatan = f"Awas, ada {nama} {letak}."
            saran = _gabung("Pelankan jalan.", menghindar)
        else:
            peringatan = f"Hati-hati, ada {nama} {letak}."
            saran = "Tetap jaga posisi langkah agar tidak menginjak ke samping."

    # 7. KENDARAAN BERMOTOR (FAIL-SAFE: selalu berhenti lebih dulu, baik melaju maupun parkir)
    elif kelas in KELAS_KENDARAAN:
        if sangat_dekat:
            peringatan = f"Bahaya, ada {nama} sangat dekat {letak}."
            saran = "Berhenti sekarang! Jangan melangkah sampai aman."
        elif dekat:
            peringatan = f"Awas, ada {nama} {letak}."
            saran = _gabung("Berhenti, pastikan kendaraan tidak melaju.", menghindar)
        else:
            peringatan = f"Awas, ada {nama} {letak}."
            saran = "Berhenti sejenak dan dengarkan arah suara kendaraan sebelum melangkah."

    # 8. PENGHALANG UMUM (tiang, kursi, pot, gerobak, orang, pagar, palang)
    elif kelas in KELAS_PENGHALANG:
        if sangat_dekat:
            peringatan = f"Awas, ada {nama} sangat dekat {letak}."
            saran = _gabung("Berhenti.", menghindar)
        else:
            peringatan = f"Hati-hati, ada {nama} {letak}."
            saran = menghindar

    # 9. OBJEK LAINNYA
    else:
        if sangat_dekat:
            peringatan = f"Awas, ada {nama} sangat dekat {letak}."
            saran = _gabung("Berhenti.", menghindar)
        else:
            peringatan = f"Hati-hati, ada {nama} {letak}."
            saran = menghindar

    return {
        "kelas": kelas,
        "nama": nama,
        "posisi": posisi,
        "jarak": jarak,
        "peringatan": peringatan,
        "saran": saran,
        "arah_detail": arah_detail,
    }


def buat_instruksi(kelas, box, ukuran_gambar, jalur_kiri_aman=False, jalur_kanan_aman=False):
    """Versi satu kalimat (peringatan + saran)."""
    r = buat_instruksi_rinci(kelas, box, ukuran_gambar, jalur_kiri_aman, jalur_kanan_aman)
    return _gabung(r["peringatan"], r["saran"])


def buat_semua_instruksi_rinci(hasil_deteksi, ukuran_gambar, jalur_kiri_aman=None, jalur_kanan_aman=None):
    objek_terdekat = pilih_objek_terdekat(hasil_deteksi, ukuran_gambar)
    if objek_terdekat is None:
        return []

    if jalur_kiri_aman is None or jalur_kanan_aman is None:
        kiri, kanan = hitung_jalur_aman(hasil_deteksi, ukuran_gambar, objek_terdekat)
        jalur_kiri_aman = kiri if jalur_kiri_aman is None else jalur_kiri_aman
        jalur_kanan_aman = kanan if jalur_kanan_aman is None else jalur_kanan_aman

    return [
        buat_instruksi_rinci(
            kelas=objek_terdekat["kelas"],
            box=objek_terdekat["box"],
            ukuran_gambar=ukuran_gambar,
            jalur_kiri_aman=jalur_kiri_aman,
            jalur_kanan_aman=jalur_kanan_aman,
        )
    ]


def buat_semua_instruksi(hasil_deteksi, ukuran_gambar, jalur_kiri_aman=None, jalur_kanan_aman=None):
    rinci = buat_semua_instruksi_rinci(hasil_deteksi, ukuran_gambar, jalur_kiri_aman, jalur_kanan_aman)
    return [_gabung(r["peringatan"], r["saran"]) for r in rinci]


def tampilkan_instruksi(instruksi):
    print("\n" + "=" * 45)
    print("OUTPUT INSTRUKSI NAVIGASI")
    print("=" * 45)
    if not instruksi:
        print("Tidak ada rintangan yang terdeteksi.")
    else:
        print(instruksi[0])
    print("=" * 45)
    
NAMA_OBJEK_EN = {
    "pothole": "pothole",
    "bad_road": "damaged road",
    "puddle": "water puddle",
    "obstacle": "obstacle",
    "roadblock": "roadblock",
    "car": "car",
    "motorcycle": "motorcycle",
    "pedestrian": "pedestrian",
    "chair": "chair",
    "tree": "tree",
    "plant_pot": "plant pot",
    "pole": "pole",
    "drain": "open drain",
    "stair": "stairs",
    "fence": "fence",
    "gate_barrier": "gate barrier",
    "door": "door",
    "street_vendor": "street vendor",
    "garbage_bin": "garbage bin",
    "left_turn": "left turn",
    "right_turn": "right turn",
    "zebra_cross": "zebra crossing",
    "river": "river",
}


def buat_instruksi_inggris(rinci: dict) -> str:
    """Mengonversi hasil keputusan navigasi terstruktur menjadi kalimat Inggris ringkas untuk suara Piper en_US."""
    kelas = rinci["kelas"]
    nama = NAMA_OBJEK_EN.get(kelas, kelas.replace("_", " "))
    posisi = {"kiri": "on your left", "kanan": "on your right", "depan": "in front of you"}.get(
        rinci["posisi"], "ahead"
    )
    dekat = rinci["jarak"] in ("dekat", "sangat dekat")
    sangat_dekat = rinci["jarak"] == "sangat dekat"

    if kelas in KELAS_KENDARAAN:
        if sangat_dekat:
            return f"Danger, {nama} very close {posisi}. Stop now!"
        return f"Warning, {nama} {posisi}. Stop and listen before moving."

    if kelas == "door":
        if sangat_dekat:
            return f"Door right {posisi}. Stop, reach out to open, or step aside to pass."
        return f"Door {posisi}. Slow down to open, or walk past."

    if kelas == "stair":
        return f"Warning, stairs {posisi}. Stop and check with your cane."

    if kelas == "zebra_cross":
        return "Zebra crossing ahead. Stop and listen to traffic before crossing."

    if kelas in KELAS_LUBANG:
        if sangat_dekat:
            return f"Danger, {nama} right {posisi}. Stop and step carefully."
        return f"Caution, {nama} {posisi}. Slow down."

    if sangat_dekat:
        return f"Warning, {nama} very close {posisi}. Stop now."
    return f"Caution, {nama} {posisi}. Slow down and avoid."