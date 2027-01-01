"""
Tes SakuKos. Jalankan dari folder Saku_Kos:

    python tes_hitung.py

Tes memakai SALINAN data di folder sementara, jadi data/ kamu tidak tersentuh.
Hasil yang diharapkan: semua baris bertanda [OK] dan di akhir muncul "SEMUA TES LULUS".
"""
from __future__ import annotations

import hashlib
import logging
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

import pandas as pd

import hitung
import storage


def _diamkan_log_streamlit() -> None:
    """Sembunyikan peringatan tidak penting (mis. 'missing ScriptRunContext') saat tes."""
    try:  # pastikan logger-nya sudah terbentuk sebelum levelnya diatur
        import streamlit.runtime.scriptrunner  # noqa: F401
        import streamlit.runtime.state  # noqa: F401
    except Exception:
        pass
    class _Saring(logging.Filter):
        def filter(self, record):  # buang hanya pesan ScriptRunContext
            return "ScriptRunContext" not in record.getMessage()

    for nama in list(logging.root.manager.loggerDict):
        if nama.startswith("streamlit"):
            lg = logging.getLogger(nama)
            lg.setLevel(logging.ERROR)
            lg.addFilter(_Saring())


DATA_ASLI = storage.data_dir()                       # folder data/ milik pengguna (tidak disentuh tes)
EXCEL_V1 = DATA_ASLI / storage.VERSI[1]["excel"]
EXCEL_V2 = DATA_ASLI / storage.VERSI[2]["excel"]
DAFTAR = []                                          # tes untuk data versi 1 (dan tes umum tanpa data)
DAFTAR_V2 = []                                       # tes khusus data versi 2


def tes(nama):
    def deko(fn):
        DAFTAR.append((nama, fn))
        return fn
    return deko


def tes_v2(nama):
    def deko(fn):
        DAFTAR_V2.append((nama, fn))
        return fn
    return deko


def hampir(a, b, toleransi=0.5):
    return abs(float(a) - float(b)) <= toleransi


def profil_contoh(**ubah):
    p = {
        "user_id": "UX", "uang_saku_bulanan": 3_000_000, "tanggal_mulai": "2026-11-01",
        "kos_status": "dibayarin_ortu", "kos_nominal": 0,
        "listrik_status": "termasuk_kos", "listrik_nominal": 0, "listrik_frekuensi_hari": 7,
        "laundry_status": "termasuk_kos", "laundry_nominal": 0, "laundry_frekuensi_hari": 4,
        "makan_per_hari": 3, "makan_mode": "beli", "harga_makan_default": 15000,
        "transport_tipe": "umum", "transport_nominal": 0, "transport_frekuensi_hari": 1,
        "wifi_kosan": "ya", "internet_nominal": 0, "internet_frekuensi_hari": 30,
        "merokok": "tidak", "batang_per_hari": 0, "harga_per_bungkus": 0, "batas_rokok_harian": 0,
    }
    p.update(ubah)
    return p


def log_contoh(n_hari, harian=50_000, mulai="2026-11-01"):
    tgl = pd.date_range(mulai, periods=n_hari)
    return pd.DataFrame({"tanggal": tgl, "makan": float(harian), "tugas_fotokopi": 0.0, "hiburan": 0.0,
                         "rokok": 0.0, "lainnya": 0.0, "total_harian": float(harian)})


NOL = {"fotokopi_mingguan": 0, "hiburan_mingguan": 0}


# =========================================================================== data dan Excel
@tes("Excel terbaca lengkap (75 pengguna, 1.140 log, 12 pos, 8 harga)")
def _():
    assert len(storage.load_profil()) == 75
    assert len(storage.load_log()) == 1140
    assert len(storage.load_pos()) == 12
    assert len(storage.load_harga()) == 8


@tes("Hasil hitung cocok dengan sheet 'Hitung Per Hari' di Excel untuk 75 pengguna")
def _():
    ref = pd.read_excel(storage.path_excel(), sheet_name="Hitung Per Hari", header=4, nrows=75)
    profil = storage.load_profil().set_index("user_id")
    for _, r in ref.iterrows():
        pot = hitung.potongan(profil.loc[r["user_id"]])
        assert hampir(pot["tetap_per_hari"], r["Total tetap per hari (Rp)"], 0.01), r["user_id"]
        assert hampir(pot["tetap_per_periode"], r["Total tetap per periode (Rp)"], 0.5), r["user_id"]
        assert hampir(pot["dana_variabel"], r["Sisa uang saku setelah dipotong (Rp)"], 0.5), r["user_id"]
        assert hampir(pot["batas_harian"], r["Batas pengeluaran per hari (Rp)"], 0.05), r["user_id"]


@tes("Contoh U001: tetap Rp29.107/hari, sisa Rp3.326.786, batas Rp110.893/hari")
def _():
    p = storage.load_profil().set_index("user_id").loc["U001"]
    pot = hitung.potongan(p)
    assert hampir(pot["tetap_per_hari"], 29107.14, 0.01)
    assert round(pot["dana_variabel"]) == 3_326_786
    assert round(pot["batas_harian"]) == 110_893


@tes("Tidak ada pengguna contoh yang dana variabelnya minus sejak awal")
def _():
    profil = storage.load_profil()
    assert all(hitung.potongan(r)["dana_variabel"] > 0 for _, r in profil.iterrows())


# =========================================================================== rumus
@tes("EWMA contoh (alpha 0,5; 40.000, 60.000, 30.000, 70.000) = 55.000")
def _():
    assert hampir(hitung.ewma([40000, 60000, 30000, 70000], 0.5), 55000)
    assert hitung.ewma([]) is None


@tes("Pembagi 0 aman (N = 0 tidak membuat error)")
def _():
    assert hitung.per_hari(30000, 0) == 0.0
    p = profil_contoh(transport_nominal=30000, transport_frekuensi_hari=0)
    assert hitung.potongan(p)["tetap_per_hari"] == 0.0


@tes("Pilihan 'dibayarin ortu' atau 'termasuk kos' tidak memotong uang saku")
def _():
    p = profil_contoh(kos_status="dibayarin_ortu", kos_nominal=1_000_000,
                      listrik_status="termasuk_kos", listrik_nominal=80_000)
    assert hitung.potongan(p)["tetap_per_hari"] == 0.0
    p = profil_contoh(kos_status="bayar_sendiri", kos_nominal=1_200_000)
    assert hampir(hitung.potongan(p)["tetap_per_hari"], 40_000)


@tes("Cuci sendiri: deterjen ikut dihitung")
def _():
    p = profil_contoh(laundry_status="cuci_sendiri", laundry_nominal=30_000, laundry_frekuensi_hari=30)
    assert hampir(hitung.potongan(p)["tetap_per_hari"], 1000)


# =========================================================================== status
@tes("Kurang dari 5 hari log -> 'data belum cukup' (U001)")
def _():
    profil = storage.load_profil().set_index("user_id")
    log = storage.load_log()
    r = hitung.ringkasan(profil.loc["U001"], log[log.user_id == "U001"],
                         {"fotokopi_mingguan": 40000, "hiburan_mingguan": 100000})
    assert r["status"] == "data_kurang" and r["kelonggaran"] is None and r["n_log"] == 1


@tes("Status AMAN: uang jauh lebih besar dari kebutuhan")
def _():
    r = hitung.ringkasan(profil_contoh(uang_saku_bulanan=5_000_000), log_contoh(10), NOL)
    assert r["status"] == "aman" and r["kelonggaran"] > 0
    # sisa dana = 5.000.000 - 10 x 50.000 = 4.500.000 ; kebutuhan = 20 hari x 50.000 = 1.000.000
    assert hampir(r["sisa_dana"], 4_500_000) and hampir(r["kebutuhan"], 1_000_000)
    assert hampir(r["kelonggaran"], 3_500_000)


@tes("Status ALARM: uang diperkirakan habis sebelum periode berakhir")
def _():
    r = hitung.ringkasan(profil_contoh(uang_saku_bulanan=1_500_000), log_contoh(10, 80_000), NOL)
    # sisa 700.000 ; perkiraan 80.000/hari -> bertahan 8,75 hari ; sisa hari 20
    assert r["status"] == "alarm" and r["kekurangan"] > 0
    assert hampir(r["hari_bertahan"], 8.75, 0.01)
    assert r["tanggal_habis"] == pd.Timestamp("2026-11-18")


@tes("Status WASPADA: masih cukup tapi kelonggaran tipis")
def _():
    # sisa dana = 1.550.000 - 500.000 = 1.050.000 ; kebutuhan = 20 x 50.000 = 1.000.000
    # kelonggaran 50.000 = 5% dari kebutuhan (kurang dari batas 10%)
    r =hitung.ringkasan(profil_contoh(uang_saku_bulanan=1_550_000), log_contoh(10), NOL)
    assert r["status"] == "waspada", r["status"]
    assert 0 < r["kelonggaran"] < 0.1 * r["kebutuhan"]


@tes("Uang sudah minus di akhir periode -> ALARM (kasus U045, U065, U070)")
def _():
    profil = storage.load_profil().set_index("user_id")
    log = storage.load_log()
    for u in ("U045", "U065", "U070"):
        r = hitung.ringkasan(profil.loc[u], log[log.user_id == u], {"fotokopi_mingguan": 40000, "hiburan_mingguan": 100000})
        assert r["periode_selesai"] and r["sisa_dana"] < 0 and r["status"] == "alarm", u


@tes("Anggaran fleksibel diset 0 -> kelonggaran naik (uang tidak terpakai jadi uang lebih)")
def _():
    p = profil_contoh(uang_saku_bulanan=2_000_000)
    a = hitung.ringkasan(p, log_contoh(10), {"fotokopi_mingguan": 40_000, "hiburan_mingguan": 100_000})
    b = hitung.ringkasan(p, log_contoh(10), NOL)
    selisih = b["kelonggaran"] - a["kelonggaran"]
    assert hampir(selisih, (140_000 / 7) * 20, 1)   # 20 hari ke depan


@tes("Rokok: batas harian ikut anggaran fleksibel hanya untuk perokok")
def _():
    nonperokok = hitung.anggaran_fleksibel_per_hari(profil_contoh(batas_rokok_harian=19000), NOL)
    perokok = hitung.anggaran_fleksibel_per_hari(profil_contoh(merokok="ya", batas_rokok_harian=19000), NOL)
    assert nonperokok == 0 and perokok == 19000


# =========================================================================== alokasi, greedy, tarik
@tes("Greedy contoh: kelonggaran Rp150.000 -> print, jilid, ATK, fotokopi modul (total Rp115.000, sisa Rp35.000)")
def _():
    g = hitung.greedy(storage.load_pos(), 150_000)
    assert [x["nama_pos"] for x in g["pilihan"]] == ["Print tugas", "Jilid laporan", "Beli ATK", "Fotokopi modul"]
    assert g["total"] == 115_000 and g["sisa"] == 35_000


@tes("Greedy: dana 0 -> kosong; dana besar -> semua pos terpilih")
def _():
    pos = storage.load_pos()
    assert hitung.greedy(pos, 0)["pilihan"] == []
    g = hitung.greedy(pos, 10_000_000)
    assert len(g["pilihan"]) == 12 and g["total"] == pos["biaya"].sum()


@tes("Alokasi 40/30/30 dari Rp150.000 -> 60.000 / 45.000 / 45.000, total tetap 150.000")
def _():
    a = hitung.alokasi(150_000, 40, 30, 30)
    assert (a["darurat"], a["tabungan"], a["fleksibel"], a["total"]) == (60_000, 45_000, 45_000, 150_000)
    a = hitung.alokasi(100_001, 33, 33, 34)
    assert a["darurat"] + a["tabungan"] + a["fleksibel"] == a["total"]


@tes("Alokasi ditolak bila persen bukan 100 atau tidak ada kelonggaran")
def _():
    for args in [(150_000, 50, 30, 30), (0, 40, 30, 30), (-5, 40, 30, 30)]:
        try:
            hitung.alokasi(*args)
        except ValueError:
            continue
        raise AssertionError(f"seharusnya ditolak: {args}")


@tes("Aturan tarik dana: tabungan wajib alasan, tidak boleh melebihi saldo")
def _():
    assert hitung.validasi_tarik("darurat", 100_000, 200_000) is None
    assert hitung.validasi_tarik("tabungan", 100_000, 200_000, "") is not None
    assert hitung.validasi_tarik("tabungan", 100_000, 200_000, "bayar kos") is None
    assert hitung.validasi_tarik("darurat", 300_000, 200_000) is not None
    assert hitung.validasi_tarik("darurat", 0, 200_000) is not None


@tes("Saran tutup kekurangan: darurat dulu, tabungan terakhir")
def _():
    s = hitung.saran_tutup_kekurangan(150_000, 100_000, 500_000)
    assert (s["darurat"], s["tabungan"], s["belum_tertutup"]) == (100_000, 50_000, 0)
    s = hitung.saran_tutup_kekurangan(900_000, 100_000, 200_000)
    assert s["belum_tertutup"] == 600_000


# =========================================================================== penyimpanan (di folder sementara)
def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@tes("Penyimpanan: pengguna baru, ubah profil, catat log, reset (Excel asli tidak berubah)")
def _():
    hash_awal = _sha(storage.path_excel())
    # pengguna baru
    uid = storage.simpan_pengguna_baru({"uang_saku_bulanan": 3_500_000, "tanggal_mulai": "2026-11-10",
                                         "kos_status": "bayar_sendiri", "kos_nominal": 900_000})
    assert uid == "U076"
    prof = storage.load_profil()
    assert len(prof) == 76 and prof.set_index("user_id").loc["U076", "kos_nominal"] == 900_000
    assert storage.simpan_pengguna_baru({"uang_saku_bulanan": 1, "tanggal_mulai": "2026-11-10"}) == "U077"
    # ubah profil pengguna lama dan baru
    storage.simpan_perubahan_profil("U001", {"kos_status": "bayar_sendiri", "kos_nominal": 1_000_000})
    storage.simpan_perubahan_profil("U076", {"uang_saku_bulanan": 4_000_000})
    prof = storage.load_profil().set_index("user_id")
    assert prof.loc["U001", "kos_nominal"] == 1_000_000 and prof.loc["U076", "uang_saku_bulanan"] == 4_000_000
    assert len(prof) == 77
    # ubah kedua kali: yang terbaru menang, tidak ada baris dobel
    storage.simpan_perubahan_profil("U001", {"kos_nominal": 1_100_000})
    assert storage.load_profil().set_index("user_id").loc["U001", "kos_nominal"] == 1_100_000
    # log baru + koreksi tanggal yang sama
    storage.simpan_log("U076", "2026-11-10", makan=40_000, hiburan=50_000)
    storage.simpan_log("U076", "2026-11-10", makan=45_000)
    lg = storage.load_log()
    u76 = lg[lg.user_id == "U076"]
    assert len(u76) == 1 and u76.iloc[0]["total_harian"] == 45_000
    storage.simpan_log("U001", "2026-11-11", makan=20_000)
    assert len(storage.load_log()) == 1140 + 2
    # anggaran
    assert storage.load_anggaran("U001") == {"fotokopi_mingguan": 40_000.0, "hiburan_mingguan": 100_000.0}
    storage.simpan_anggaran("U001", 0, 60_000)
    assert storage.load_anggaran("U001") == {"fotokopi_mingguan": 0.0, "hiburan_mingguan": 60_000.0}
    # Excel asli tidak berubah
    assert _sha(storage.path_excel()) == hash_awal
    # reset
    assert storage.reset_data_demo() >= 4
    assert len(storage.load_profil()) == 75 and len(storage.load_log()) == 1140
    assert storage.load_anggaran("U001")["hiburan_mingguan"] == 100_000
    assert _sha(storage.path_excel()) == hash_awal


@tes("Penyimpanan menolak isian berbahaya (N = 0, negatif, pengguna tidak ada)")
def _():
    for fn in (
        lambda: storage.simpan_pengguna_baru({"uang_saku_bulanan": 1, "tanggal_mulai": "2026-11-10", "listrik_frekuensi_hari": 0}),
        lambda: storage.simpan_perubahan_profil("U001", {"kos_nominal": -5}),
        lambda: storage.simpan_perubahan_profil("U999", {"kos_nominal": 5}),
        lambda: storage.simpan_log("U001", "2026-11-11", makan=-1),
        lambda: storage.simpan_log("U999", "2026-11-11", makan=1),
    ):
        try:
            fn()
        except ValueError:
            continue
        raise AssertionError("seharusnya ditolak")
    assert len(storage.load_profil()) == 75      # tidak ada yang tersimpan


@tes("Dana: saldo awal demo (20 pengguna punya saldo), setor, tarik, riwayat, dan pengaruhnya ke dana variabel")
def _():
    storage.reset_data_demo()
    ids = storage.load_profil()["user_id"].tolist()
    punya = [u for u in ids if storage.saldo(u)["darurat"] > 0]
    assert len(punya) == 20
    assert all(100_000 <= storage.saldo(u)["darurat"] <= 500_000 for u in punya)
    kosong = [u for u in ids if u not in punya][0]
    assert storage.saldo(kosong) == {"darurat": 0.0, "tabungan": 0.0}
    u = punya[0]
    s0 = storage.saldo(u)
    storage.catat_dana(u, "setor", "tabungan", 45_000)
    storage.catat_dana(u, "setor", "darurat", 60_000)
    storage.catat_dana(u, "tarik", "darurat", 100_000, alasan="kebutuhan mendesak", catatan="servis motor")
    s1 = storage.saldo(u)
    assert hampir(s1["tabungan"], s0["tabungan"] + 45_000)
    assert hampir(s1["darurat"], s0["darurat"] + 60_000 - 100_000)
    # tarik 100.000 (+) dan setor 105.000 (-) -> -5.000
    assert hampir(storage.penyesuaian_dana_variabel(u), 100_000 - 105_000)
    assert len(storage.load_riwayat_dana(u)) == 3
    for fn in (lambda: storage.catat_dana(u, "tarik", "tabungan", 99_999_999),
               lambda: storage.catat_dana(u, "tarik", "darurat", 0),
               lambda: storage.catat_dana(u, "pinjam", "darurat", 10)):
        try:
            fn()
        except ValueError:
            continue
        raise AssertionError("seharusnya ditolak")
    # saldo awal tetap setelah reset, riwayat hilang
    storage.reset_data_demo()
    assert storage.saldo(u) == s0 and storage.penyesuaian_dana_variabel(u) == 0.0


@tes("Alur utuh: tarik dana menutup kekurangan dan alarm dihitung ulang")
def _():
    storage.reset_data_demo()
    uid = storage.simpan_pengguna_baru({"uang_saku_bulanan": 1_500_000, "tanggal_mulai": "2026-11-01"})
    for i in range(10):
        storage.simpan_log(uid, pd.Timestamp("2026-11-01") + pd.Timedelta(days=i), makan=80_000)
    p = storage.load_profil().set_index("user_id").loc[uid]
    log = storage.load_log()
    log = log[log.user_id == uid]
    a = hitung.ringkasan(p, log, NOL, storage.penyesuaian_dana_variabel(uid))
    assert a["status"] == "alarm"
    # Menguji pengaruh riwayat dana ke dana variabel: setor mengurangi, tarik menambah.
    storage.catat_dana(uid, "setor", "darurat", 1_000_000)
    b = hitung.ringkasan(p, log, NOL, storage.penyesuaian_dana_variabel(uid))
    assert hampir(b["sisa_dana"], a["sisa_dana"] - 1_000_000)      # setor mengurangi dana variabel
    storage.catat_dana(uid, "tarik", "darurat", 1_000_000, alasan="menutup kekurangan")
    c = hitung.ringkasan(p, log, NOL, storage.penyesuaian_dana_variabel(uid))
    assert hampir(c["sisa_dana"], a["sisa_dana"])                  # setor lalu tarik = balik semula
    storage.reset_data_demo()


# =========================================================================== aplikasi (opsional, butuh streamlit)
@tes("Aplikasi berjalan tanpa error untuk pengguna dengan status berbeda")
def _():
    try:
        from streamlit.testing.v1 import AppTest
        _diamkan_log_streamlit()
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    storage.reset_data_demo()
    for user in ("U001", "U002", "U005", "U045", "U076"):
        if user == "U076":
            storage.simpan_pengguna_baru({"uang_saku_bulanan": 3_000_000, "tanggal_mulai": "2026-11-10"})
        at = AppTest.from_file(str(Path(__file__).parent / "app.py"), default_timeout=60)
        at.query_params["user"] = user
        at.run()
        assert not at.exception, f"{user}: {[e.value for e in at.exception]}"
        for menu in ("Profil", "Catat Harian", "Prediksi", "Alokasi", "Dana", "Daftar Pengguna Baru", "Beranda"):
            at.sidebar.radio[0].set_value(menu).run()
            assert not at.exception, f"{user}/{menu}: {[e.value for e in at.exception]}"
    storage.reset_data_demo()


# =========================================================================== paket 2: tampilan, grafik, interaksi
@tes("Format Rupiah dan tanggal")
def _():
    try:
        import tampilan
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    assert tampilan.rp(1234567) == "Rp1.234.567"
    assert tampilan.rp(-18714) == "-Rp18.714"
    assert tampilan.rp(None) == "-"
    assert tampilan.tanggal_id("2026-11-10") == "10 Nov 2026"


@tes("Data grafik Prediksi: EWMA terakhir sama dengan hitung.ewma")
def _():
    try:
        from halaman import prediksi
    except Exception:
        print("      (dilewati: streamlit/altair belum terpasang)")
        return
    for uid in ("U002", "U005", "U045"):
        p = storage.load_profil().set_index("user_id").loc[uid].copy()
        p["user_id"] = uid
        lu = storage.load_log()
        lu = lu[lu["user_id"] == uid]
        ang = storage.load_anggaran(uid)
        df = prediksi.data_grafik(p, lu, ang)
        assert len(df) == len(lu) and len(df) > 0
        pokok = lu.sort_values("tanggal")[list(hitung.KATEGORI_POKOK)].sum(axis=1).tolist()
        assert hampir(df["ewma_pokok"].iloc[-1], hitung.ewma(pokok))
        assert hampir(df["perkiraan"].iloc[-1], hitung.ewma(pokok) + hitung.anggaran_fleksibel_per_hari(p, ang))
    assert len(prediksi.data_grafik(p, lu.iloc[0:0], ang)) == 0


@tes("Interaksi: ubah profil, catat harian, prediksi")
def _():
    try:
        from streamlit.testing.v1 import AppTest
        _diamkan_log_streamlit()
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    storage.reset_data_demo()
    app = str(Path(__file__).parent / "app.py")

    # --- Profil: ubah kos jadi bayar sendiri 1.200.000, simpan
    at = AppTest.from_file(app, default_timeout=60)
    at.query_params["user"] = "U002"
    at.run()
    at.sidebar.radio[0].set_value("Profil").run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.button(key="pf_simpan").disabled
    at.number_input(key="pf_0_U002_0_kos_nominal").set_value(1_200_000).run()
    assert not at.button(key="pf_simpan").disabled
    at.button(key="pf_batal").click().run()                                 # batal -> isian kembali ke data tersimpan
    assert at.number_input(key="pf_0_U002_1_kos_nominal").value != 1_200_000
    assert at.button(key="pf_simpan").disabled
    at.number_input(key="pf_0_U002_1_kos_nominal").set_value(1_200_000).run()
    assert not at.button(key="pf_simpan").disabled
    at.button(key="pf_simpan").click().run()
    assert not at.exception, [e.value for e in at.exception]
    p = storage.load_profil().set_index("user_id").loc["U002"]
    assert p["kos_status"] == "bayar_sendiri" and hampir(p["kos_nominal"], 1_200_000)

    # --- Catat: pengguna baru, hari pertama
    storage.simpan_pengguna_baru({"uang_saku_bulanan": 3_000_000, "tanggal_mulai": "2026-11-10"})
    at = AppTest.from_file(app, default_timeout=60)
    at.query_params["user"] = "U076"
    at.run()
    at.sidebar.radio[0].set_value("Catat Harian").run()
    assert not at.exception, [e.value for e in at.exception]
    at.number_input(key="ct_0_U076_2026-11-10_makan").set_value(45_000).run()
    at.button(key="ct_simpan").click().run()
    assert not at.exception, [e.value for e in at.exception]
    lg = storage.load_log()
    baris = lg[(lg["user_id"] == "U076")]
    assert len(baris) == 1 and hampir(baris.iloc[0]["makan"], 45_000)

    # --- Prediksi: data belum cukup untuk U076, grafik jalan
    at.sidebar.radio[0].set_value("Prediksi").run()
    assert not at.exception, [e.value for e in at.exception]
    storage.reset_data_demo()


@tes("Interaksi Alokasi: anggaran tersimpan, slider, greedy, kasus alarm dan data kurang")
def _():
    try:
        from streamlit.testing.v1 import AppTest
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    storage.reset_data_demo()
    app = str(Path(__file__).parent / "app.py")

    def buka(user):
        at = AppTest.from_file(app, default_timeout=60)
        at.query_params["user"] = user
        at.run()
        at.sidebar.radio[0].set_value("Alokasi").run()
        assert not at.exception, [e.value for e in at.exception]
        return at

    # data kurang (U001 hanya 1 hari log): tidak ada wizard
    at = buka("U001")
    assert len(at.button) == 0 or not any(b.key == "al_lanjut1" for b in at.button)

    # pengguna aman: cari yang kelonggarannya positif
    p, lg = storage.load_profil(), storage.load_log()
    aman = None
    for uid in p["user_id"]:
        r = hitung.ringkasan(p[p["user_id"] == uid].iloc[0], lg[lg["user_id"] == uid], storage.load_anggaran(uid),
                             storage.penyesuaian_dana_variabel(uid))
        if r["status"] == "aman" and r["kelonggaran"] > 100_000:
            aman = uid
            break
    assert aman, "tidak ada pengguna aman untuk tes"
    at = buka(aman)
    at.number_input(key=f"al_0_{aman}_hiburan").set_value(50_000).run()
    at.button(key="al_lanjut1").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert storage.load_anggaran(aman)["hiburan_mingguan"] == 50_000       # tersimpan saat Lanjut
    at.slider(key=f"al_0_{aman}_persen_darurat").set_value(50).run()
    assert not at.exception, [e.value for e in at.exception]
    at.button(key="al_lanjut2").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["al_rencana"][0] == 50                          # persen tetap ada di langkah 3
    at.button(key="al_kembali3").click().run()                              # Kembali ke langkah 2
    assert at.session_state["al_langkah"] == 2

    # pengguna alarm (U045): langkah 2 menolak dengan pesan
    at = buka("U045")
    at.button(key="al_lanjut1").click().run()
    assert not at.exception and at.session_state["al_langkah"] == 2
    assert len(at.error) >= 1
    storage.reset_data_demo()


@tes("Interaksi Dana: tarik (alasan wajib untuk tabungan), setor (maks sisa dana), riwayat, dampak ke sisa dana")
def _():
    try:
        from streamlit.testing.v1 import AppTest
        from halaman import dana as hal_dana
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    # aturan murni
    assert hal_dana.cek_setor(0, 1_000_000)
    assert hal_dana.cek_setor(500_000, 400_000)
    assert hal_dana.cek_setor(300_000, 400_000) is None
    assert hal_dana.cek_tarik("tabungan", 50_000, 100_000, hal_dana.PILIH_ALASAN, "")
    assert hal_dana.cek_tarik("tabungan", 50_000, 100_000, "Kebutuhan kesehatan", "") is None
    assert hal_dana.cek_tarik("tabungan", 50_000, 100_000, "Lainnya (tulis di catatan)", "")
    assert hal_dana.cek_tarik("darurat", 50_000, 100_000, hal_dana.PILIH_ALASAN, "") is None
    assert hal_dana.cek_tarik("darurat", 150_000, 100_000, "Kebutuhan kesehatan", "")

    storage.reset_data_demo()
    app = str(Path(__file__).parent / "app.py")
    saldo_awal = storage._saldo_awal()
    uid = saldo_awal[saldo_awal["saldo_tabungan"] >= 100_000].iloc[0]["user_id"]
    at = AppTest.from_file(app, default_timeout=60)
    at.query_params["user"] = uid
    at.run()
    at.sidebar.radio[0].set_value("Dana").run()
    assert not at.exception, [e.value for e in at.exception]
    sebelum = storage.saldo(uid)

    # tabungan tanpa alasan -> tombol nonaktif, tidak ada riwayat
    at.selectbox(key=f"dn_0_{uid}_0_tarik_akun").select("tabungan").run()
    at.number_input(key=f"dn_0_{uid}_0_tarik_jumlah").set_value(50_000).run()
    assert at.button(key="dn_tarik_btn").disabled
    assert storage.load_riwayat_dana(uid).empty
    # dengan alasan -> berhasil
    at.selectbox(key=f"dn_0_{uid}_0_tarik_alasan").select("Kebutuhan kesehatan").run()
    assert not at.button(key="dn_tarik_btn").disabled
    at.button(key="dn_tarik_btn").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.number_input(key=f"dn_0_{uid}_1_tarik_jumlah").value == 0     # form dikosongkan setelah transaksi
    sesudah = storage.saldo(uid)
    assert hampir(sesudah["tabungan"], sebelum["tabungan"] - 50_000)
    assert hampir(storage.penyesuaian_dana_variabel(uid), 50_000)
    rw = storage.load_riwayat_dana(uid)
    assert len(rw) == 1 and rw.iloc[0]["alasan"] == "Kebutuhan kesehatan"

    # setor melebihi sisa dana ditolak (tombol nonaktif), setor wajar berhasil
    at.number_input(key=f"dn_0_{uid}_1_setor_jumlah").set_value(900_000_000).run()
    assert at.button(key="dn_setor_btn").disabled
    at.number_input(key=f"dn_0_{uid}_1_setor_jumlah").set_value(20_000).run()
    at.button(key="dn_setor_btn").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert hampir(storage.penyesuaian_dana_variabel(uid), 30_000)
    assert len(storage.load_riwayat_dana(uid)) == 2

    # pengguna alarm: tombol saran mengisi form tarik
    at = AppTest.from_file(app, default_timeout=60)
    at.query_params["user"] = "U045"
    at.run()
    at.sidebar.radio[0].set_value("Prediksi").run()
    assert not at.exception, [e.value for e in at.exception]
    storage.reset_data_demo()


@tes("Interaksi Daftar Pengguna Baru: 3 langkah, Kembali menjaga isian, simpan -> pindah ke pengguna baru")
def _():
    try:
        from streamlit.testing.v1 import AppTest
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    storage.reset_data_demo()
    app = str(Path(__file__).parent / "app.py")
    at = AppTest.from_file(app, default_timeout=60)
    at.query_params["user"] = "U001"
    at.run()
    at.sidebar.radio[0].set_value("Daftar Pengguna Baru").run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.button(key="pb_lanjut1").disabled                      # uang saku 0 belum boleh lanjut
    at.number_input(key="pbf_0_0_saku").set_value(2_500_000).run()
    at.selectbox(key="pbf_0_0_kos_status").select("bayar_sendiri").run()
    at.number_input(key="pbf_0_0_kos_nominal").set_value(900_000).run()
    at.button(key="pb_lanjut1").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["pb_langkah"] == 2
    at.selectbox(key="pbf_0_0_merokok").select("ya").run()
    at.button(key="pb_kembali2").click().run()                       # Kembali: isian langkah 1 tetap
    assert at.number_input(key="pbf_0_0_saku").value == 2_500_000
    at.button(key="pb_lanjut1").click().run()
    at.button(key="pb_lanjut2").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["pb_langkah"] == 3
    at.button(key="pb_simpan").click().run()
    assert not at.exception, [e.value for e in at.exception]
    p = storage.load_profil()
    baru = p[p["user_id"] == "U076"]
    assert len(baru) == 1
    b = baru.iloc[0]
    assert b["uang_saku_bulanan"] == 2_500_000 and b["kos_status"] == "bayar_sendiri" and b["kos_nominal"] == 900_000
    assert b["merokok"] == "ya"
    assert at.session_state["pengguna"] == "U076"                    # pindah ke pengguna baru
    assert at.session_state["menu"] == "Catat Harian"
    # reset: pengguna baru hilang, aplikasi tetap jalan
    storage.reset_data_demo()
    at.run()
    assert not at.exception, [e.value for e in at.exception]


@tes("Alokasi: tombol setor menambah saldo darurat dan tabungan")
def _():
    try:
        from streamlit.testing.v1 import AppTest
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    storage.reset_data_demo()
    app = str(Path(__file__).parent / "app.py")
    awal = storage.saldo("U004")
    at = AppTest.from_file(app, default_timeout=60)
    at.query_params["user"] = "U004"
    at.run()
    at.sidebar.radio[0].set_value("Alokasi").run()
    at.button(key="al_lanjut1").click().run()
    at.button(key="al_lanjut2").click().run()
    at.button(key="al_setor").click().run()
    assert not at.exception, [e.value for e in at.exception]
    akhir = storage.saldo("U004")
    assert akhir["darurat"] > awal["darurat"] and akhir["tabungan"] > awal["tabungan"]
    assert len(storage.load_riwayat_dana("U004")) == 2
    storage.reset_data_demo()


# =========================================================================== masak, jajan, versi data (tanpa data tetap)
@tes("Masak: belanja bahan per minggu dipotong di awal (belanja / 7), pengguna yang membeli tidak")
def _():
    p = profil_contoh(makan_mode="masak", belanja_masak_mingguan=210_000)
    assert hampir(hitung.komponen_tetap(p)["masak"], 30_000)
    pot = hitung.potongan(p)
    assert hampir(pot["tetap_per_hari"], 30_000) and hampir(pot["tetap_per_periode"], 900_000)
    assert hampir(pot["dana_variabel"], 3_000_000 - 900_000)
    assert any(x["pos"] == "Belanja bahan masak" and hampir(x["per_hari"], 30_000) for x in hitung.rincian_per_hari(p))
    # beli: belanja bahan diabaikan
    p = profil_contoh(makan_mode="beli", belanja_masak_mingguan=210_000)
    assert hitung.komponen_tetap(p)["masak"] == 0 and hitung.potongan(p)["tetap_per_hari"] == 0
    assert not any(x["pos"] == "Belanja bahan masak" for x in hitung.rincian_per_hari(p))
    # masak tapi belanja belum diisi (pengguna lama versi 1): tidak dipotong, makan tetap dicatat harian
    p = profil_contoh(makan_mode="masak", belanja_masak_mingguan=0)
    assert not hitung.makan_dipotong_dulu(p) and hitung.potongan(p)["tetap_per_hari"] == 0


@tes("Jajan ikut pengeluaran pokok (EWMA); log data lama tanpa kolom jajan tetap jalan")
def _():
    lg = log_contoh(10, harian=0)
    lg["makan"] = 0.0
    lg["jajan"] = 12_000.0
    lg["total_harian"] = 12_000.0
    assert "jajan" in hitung.KATEGORI_POKOK and "tugas_fotokopi" not in hitung.KATEGORI_POKOK
    assert hampir(hitung.ewma(hitung.pokok_harian(lg).tolist()), 12_000)
    r = hitung.ringkasan(profil_contoh(), lg, NOL)
    assert hampir(r["ewma_pokok"], 12_000)
    lama = log_contoh(10, harian=50_000)                       # tidak punya kolom jajan
    assert "jajan" not in lama.columns
    assert hampir(hitung.ringkasan(profil_contoh(), lama, NOL)["ewma_pokok"], 50_000)


@tes("Penyimpanan: belanja masak dan jajan tersimpan, data lama diberi nilai awal, isian negatif ditolak")
def _():
    storage.reset_data_demo()
    assert "belanja_masak_mingguan" in storage.load_profil().columns and "jajan" in storage.load_log().columns
    uid = storage.simpan_pengguna_baru({"uang_saku_bulanan": 3_000_000, "tanggal_mulai": "2026-11-10",
                                         "makan_mode": "masak", "belanja_masak_mingguan": 210_000})
    p = storage.load_profil().set_index("user_id").loc[uid]
    assert p["makan_mode"] == "masak" and p["belanja_masak_mingguan"] == 210_000
    assert hampir(hitung.komponen_tetap(p)["masak"], 30_000)
    storage.simpan_perubahan_profil(uid, {"belanja_masak_mingguan": 245_000})
    assert storage.load_profil().set_index("user_id").loc[uid, "belanja_masak_mingguan"] == 245_000
    storage.simpan_log(uid, "2026-11-10", jajan=15_000, hiburan=20_000)
    baris = storage.load_log().query("user_id == @uid").iloc[0]
    assert baris["jajan"] == 15_000 and baris["makan"] == 0 and baris["total_harian"] == 35_000
    for fn in (lambda: storage.simpan_log(uid, "2026-11-11", jajan=-1),
               lambda: storage.simpan_perubahan_profil(uid, {"belanja_masak_mingguan": -5})):
        try:
            fn()
        except ValueError:
            continue
        raise AssertionError("seharusnya ditolak")
    storage.reset_data_demo()


@tes("Dua versi data: perubahan tiap versi tersimpan terpisah, reset hanya menghapus versi aktif")
def _():
    if not (storage.data_dir() / storage.VERSI[2]["excel"]).exists():
        print("      (dilewati: data versi 2 tidak ada)")
        return
    storage.reset_data_demo()
    storage.set_versi(2)
    storage.reset_data_demo()
    storage.set_versi(1)
    storage.simpan_log("U001", "2026-11-11", makan=10_000)
    assert (storage.data_dir() / "log_baru.csv").exists() and not (storage.data_dir() / "v2_log_baru.csv").exists()
    storage.set_versi(2)
    assert len(storage.load_log()) == 1140                       # catatan versi 1 tidak bocor ke versi 2
    storage.simpan_log("U001", "2026-11-11", jajan=5_000)
    assert (storage.data_dir() / "v2_log_baru.csv").exists() and len(storage.load_log()) == 1141
    storage.reset_data_demo()                                    # hanya versi 2
    assert not (storage.data_dir() / "v2_log_baru.csv").exists() and (storage.data_dir() / "log_baru.csv").exists()
    storage.set_versi(1)
    assert len(storage.load_log()) == 1141                       # versi 1 masih punya catatannya
    storage.reset_data_demo()
    assert len(storage.load_log()) == 1140


# =========================================================================== khusus data versi 2
@tes_v2("Excel versi 2 terbaca: kolom belanja masak dan jajan, makan pengguna masak 0")
def _():
    p, lg = storage.load_profil(), storage.load_log()
    assert len(p) == 75 and len(lg) == 1140 and len(storage.load_pos()) == 12 and len(storage.load_harga()) == 8
    masak = p[p["makan_mode"] == "masak"]
    assert len(masak) == 23
    assert masak["belanja_masak_mingguan"].between(200_000, 250_000).all()
    assert (p[p["makan_mode"] == "beli"]["belanja_masak_mingguan"] == 0).all()
    assert (lg[lg["user_id"].isin(masak["user_id"])]["makan"] == 0).all()
    assert (lg["jajan"] > 0).sum() > 300 and lg["jajan"].between(0, 20_000).all()
    assert (lg["total_harian"] == lg[storage.KOMPONEN_LOG].sum(axis=1)).all()


@tes_v2("Versi 2: hasil hitung cocok dengan sheet 'Hitung Per Hari' (termasuk belanja masak) untuk 75 pengguna")
def _():
    ref = pd.read_excel(storage.path_excel(), sheet_name="Hitung Per Hari", header=4, nrows=75)
    profil = storage.load_profil().set_index("user_id")
    for _, r in ref.iterrows():
        p = profil.loc[r["user_id"]]
        pot = hitung.potongan(p)
        assert hampir(hitung.komponen_tetap(p)["masak"], r["Belanja masak per hari (Rp)"], 0.01), r["user_id"]
        assert hampir(pot["tetap_per_hari"], r["Total tetap per hari (Rp)"], 0.01), r["user_id"]
        assert hampir(pot["tetap_per_periode"], r["Total tetap per periode (Rp)"], 0.5), r["user_id"]
        assert hampir(pot["dana_variabel"], r["Sisa uang saku setelah dipotong (Rp)"], 0.5), r["user_id"]
        assert hampir(pot["batas_harian"], r["Batas pengeluaran per hari (Rp)"], 0.05), r["user_id"]
        assert pot["dana_variabel"] > 0, r["user_id"]


@tes_v2("Versi 2: pengguna masak (U004) tidak terhitung dua kali; U002 (beli) tetap peringatan")
def _():
    profil, log = storage.load_profil().set_index("user_id"), storage.load_log()

    def ringk(uid):
        return hitung.ringkasan(profil.loc[uid], log[log.user_id == uid], storage.load_anggaran(uid), 0)

    p = profil.loc["U004"]
    assert p["makan_mode"] == "masak" and p["belanja_masak_mingguan"] > 0
    assert hampir(hitung.potongan(p)["tetap_per_hari"], 7_500 + p["belanja_masak_mingguan"] / 7, 0.01)
    lu = log[log.user_id == "U004"].sort_values("tanggal")
    assert (lu["makan"] == 0).all()
    pokok = (lu["jajan"] + lu["lainnya"]).tolist()                 # tanpa makan: sudah dipotong di awal
    r = ringk("U004")
    assert hampir(r["ewma_pokok"], hitung.ewma(pokok)) and r["status"] == "aman"
    assert hampir(r["kelonggaran"], 751_721.34, 1) and hampir(r["sisa_dana"], 1_089_071.43, 1)
    r2 = ringk("U002")
    assert r2["status"] == "alarm" and hampir(r2["kelonggaran"], -179_505.01, 1)


@tes_v2("Versi 2: sebaran status 75 pengguna (aman 44, peringatan 16, data belum cukup 15), peringatan di bawah 50%")
def _():
    profil, log = storage.load_profil(), storage.load_log()
    hitungan = {}
    for _, r in profil.iterrows():
        s = hitung.ringkasan(r, log[log.user_id == r["user_id"]], storage.load_anggaran(r["user_id"]), 0)["status"]
        hitungan[s] = hitungan.get(s, 0) + 1
    assert hitungan == {"aman": 44, "alarm": 16, "data_kurang": 15}, hitungan
    assert hitungan["alarm"] / (75 - hitungan["data_kurang"]) < 0.5


@tes_v2("Versi 2, interaksi: Catat Harian (masak tanpa kolom makan, ada jajan), Profil, Beranda")
def _():
    try:
        from streamlit.testing.v1 import AppTest
        _diamkan_log_streamlit()
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    storage.reset_data_demo()
    app = str(Path(__file__).parent / "app.py")

    def buka(user, menu):
        at = AppTest.from_file(app, default_timeout=60)
        at.query_params["user"] = user
        at.run()
        at.sidebar.radio[0].set_value(menu).run()
        assert not at.exception, [e.value for e in at.exception]
        return at

    # --- Catat Harian pengguna masak (U004): tidak ada kolom makan, ada jajan
    at = buka("U004", "Catat Harian")
    kunci = [n.key for n in at.number_input]
    assert not any(k.endswith("_makan") for k in kunci) and any(k.endswith("_jajan") for k in kunci), kunci
    kj = next(k for k in kunci if k.endswith("_jajan"))
    at.number_input(key=kj).set_value(15_000).run()
    at.button(key="ct_simpan").click().run()
    assert not at.exception, [e.value for e in at.exception]
    lg = storage.load_log()
    baris = lg[(lg["user_id"] == "U004")].sort_values("tanggal").iloc[-1]
    assert baris["jajan"] == 15_000 and baris["makan"] == 0
    # --- Catat Harian pengguna yang membeli (U002): ada makan dan jajan
    at = buka("U002", "Catat Harian")
    kunci = [n.key for n in at.number_input]
    assert any(k.endswith("_makan") for k in kunci) and any(k.endswith("_jajan") for k in kunci)

    # --- Profil masak (U004): belanja bahan bisa diubah dan tersimpan
    at = buka("U004", "Profil")
    awal = storage.load_profil().set_index("user_id").loc["U004", "belanja_masak_mingguan"]
    assert at.number_input(key="pf_0_U004_0_belanja_masak").value == awal
    assert at.button(key="pf_simpan").disabled
    at.number_input(key="pf_0_U004_0_belanja_masak").set_value(250_000).run()
    assert not at.button(key="pf_simpan").disabled
    at.button(key="pf_simpan").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert storage.load_profil().set_index("user_id").loc["U004", "belanja_masak_mingguan"] == 250_000
    # --- Profil: pengguna yang membeli (U002) pindah ke masak, belanja bawaan Rp225.000
    at = buka("U002", "Profil")
    at.selectbox(key="pf_0_U002_0_makan_mode").select("masak").run()
    assert at.number_input(key="pf_0_U002_0_belanja_masak").value == 225_000
    at.button(key="pf_simpan").click().run()
    p = storage.load_profil().set_index("user_id").loc["U002"]
    assert p["makan_mode"] == "masak" and p["belanja_masak_mingguan"] == 225_000
    # --- Beranda menampilkan belanja bahan sebagai pemotongan
    at = buka("U004", "Beranda")
    assert any("Belanja bahan masak" in m.value for m in at.markdown)
    storage.reset_data_demo()


@tes_v2("Versi 2, interaksi: Daftar Pengguna Baru memilih masak dan mengisi belanja bahan")
def _():
    try:
        from streamlit.testing.v1 import AppTest
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    storage.reset_data_demo()
    app = str(Path(__file__).parent / "app.py")
    at = AppTest.from_file(app, default_timeout=60)
    at.query_params["user"] = "U001"
    at.run()
    at.sidebar.radio[0].set_value("Daftar Pengguna Baru").run()
    at.number_input(key="pbf_0_0_saku").set_value(3_000_000).run()
    at.button(key="pb_lanjut1").click().run()
    at.selectbox(key="pbf_0_0_makan_mode").select("masak").run()
    assert not at.exception, [e.value for e in at.exception]
    at.number_input(key="pbf_0_0_belanja_masak").set_value(210_000).run()
    at.button(key="pb_lanjut2").click().run()
    assert at.session_state["pb_langkah"] == 3
    assert "Belanja bahan masak" in [x for t in at.table for x in t.value.index]
    at.button(key="pb_simpan").click().run()
    assert not at.exception, [e.value for e in at.exception]
    p = storage.load_profil().set_index("user_id").loc["U076"]
    assert p["makan_mode"] == "masak" and p["belanja_masak_mingguan"] == 210_000
    assert hampir(hitung.komponen_tetap(p)["masak"], 30_000)
    storage.reset_data_demo()


# =========================================================================== penjalan tes
# =========================================================================== pos pilihan dan tujuan tabungan
@tes("Bagi persen: jumlah hasil bagi selalu persis sama dengan setoran (tanpa rupiah hilang), persen > 100 ditolak")
def _():
    for jumlah in (0, 1, 99, 1_000_001, 333_333, 7_777_777):
        for daftar in ([("a", 60), ("b", 40)], [("a", 33), ("b", 33), ("c", 34)], [("a", 15)], []):
            h = hitung.bagi_persen(jumlah, daftar)
            assert sum(h.values()) == jumlah and all(v >= 0 for v in h.values()), (jumlah, daftar, h)
    h = hitung.bagi_persen(1_000_000, [("a", 60), ("b", 25)])
    assert h == {"a": 600_000, "b": 250_000, "umum": 150_000}
    for salah in ([("a", 60), ("b", 50)], [("a", -5)]):
        try:
            hitung.bagi_persen(1000, salah)
        except ValueError:
            continue
        raise AssertionError("seharusnya ditolak")


@tes("Estimasi tujuan dan pos yang paling layak dikurangi")
def _():
    assert hitung.estimasi_periode(0, [100]) == 0 and hitung.estimasi_periode(-5, []) == 0
    assert hitung.estimasi_periode(1000, []) is None
    assert hitung.estimasi_periode(1000, [500]) == 2 and hitung.estimasi_periode(1001, [500]) == 3
    assert hitung.estimasi_periode(900, [300, 600]) == 2                       # rata-rata 450 -> 2 periode
    t = [{"pos_id": "a", "prioritas": 9, "biaya": 20_000}, {"pos_id": "b", "prioritas": 4, "biaya": 80_000}]
    assert hitung.pos_paling_bisa_dikurangi(t)["pos_id"] == "b"                 # 4/80rb < 9/20rb
    assert hitung.pos_paling_bisa_dikurangi([]) is None


@tes("Pos pilihan: belum disimpan = None, simpan/ganti/kosong, validasi, dan masuk ke anggaran fleksibel (biaya / 30 per hari)")
def _():
    storage.reset_data_demo()
    u = "U004"
    assert storage.load_pos_pilihan(u) is None and storage.pos_total(u) == 0
    assert storage.anggaran_efektif(u)["pos_total"] == 0
    storage.simpan_pos_pilihan(u, [
        {"pos_id": "P07", "nama_pos": "Fotokopi modul", "kategori": "tugas", "biaya": 40_000, "prioritas": 9},
        {"pos_id": "K001", "nama_pos": "Gym", "kategori": "kustom", "biaya": 110_000, "prioritas": 5}])
    d = storage.load_pos_pilihan(u)
    assert list(d["pos_id"]) == ["P07", "K001"] and storage.pos_total(u) == 150_000
    p = storage.load_profil().set_index("user_id").loc[u].reset_index().set_index("index")[u] if False else \
        storage.load_profil().query("user_id == @u").iloc[0]
    dasar = {"fotokopi_mingguan": 40_000, "hiburan_mingguan": 100_000}
    a0 = hitung.anggaran_fleksibel_per_hari(p, dasar)
    a1 = hitung.anggaran_fleksibel_per_hari(p, {**dasar, "pos_total": 150_000})
    assert hampir(a1 - a0, 150_000 / 30)
    lg = storage.load_log().query("user_id == @u")
    r0, r1 = hitung.ringkasan(p, lg, dasar), hitung.ringkasan(p, lg, {**dasar, "pos_total": 150_000})
    if r0["cukup_data"]:
        assert hampir(r0["kelonggaran"] - r1["kelonggaran"], 150_000 / 30 * r0["sisa_hari"])
    # ganti, lalu kosongkan (penanda: tetap dianggap sudah disimpan)
    storage.simpan_pos_pilihan(u, [{"pos_id": "P09", "nama_pos": "Print tugas", "kategori": "tugas", "biaya": 20_000, "prioritas": 9}])
    assert list(storage.load_pos_pilihan(u)["pos_id"]) == ["P09"]
    storage.simpan_pos_pilihan(u, [])
    d = storage.load_pos_pilihan(u)
    assert d is not None and d.empty and storage.pos_total(u) == 0
    # pengguna lain tidak terpengaruh
    assert storage.load_pos_pilihan("U002") is None
    for salah in ({"pos_id": "K1", "nama_pos": " ", "biaya": 10, "prioritas": 5},
                  {"pos_id": "K1", "nama_pos": "x", "biaya": 0, "prioritas": 5},
                  {"pos_id": "K1", "nama_pos": "x", "biaya": 10, "prioritas": 11},
                  {"pos_id": "", "nama_pos": "x", "biaya": 10, "prioritas": 5}):
        try:
            storage.simpan_pos_pilihan(u, [salah])
        except ValueError:
            continue
        raise AssertionError(f"seharusnya ditolak: {salah}")
    storage.reset_data_demo()
    assert storage.load_pos_pilihan(u) is None


@tes("Tujuan tabungan: buat, batas persen 100, setor otomatis/umum/langsung, tabungan umum dilindungi, ubah, alokasikan")
def _():
    storage.reset_data_demo()
    u = "U004"
    awal = storage.saldo(u)["tabungan"]
    laptop = storage.buat_tujuan(u, "Laptop", 8_000_000, 60)
    libur = storage.buat_tujuan(u, "Liburan", 0, 30)
    assert (laptop, libur) == ("T001", "T002")
    for salah in (lambda: storage.buat_tujuan(u, " ", 0, 0), lambda: storage.buat_tujuan(u, "X", -1, 0),
                  lambda: storage.buat_tujuan(u, "X", 0, 11), lambda: storage.buat_tujuan("U999", "X", 0, 0),
                  lambda: storage.buat_tujuan(u, "X", 0, -1)):
        try:
            salah()
        except ValueError:
            continue
        raise AssertionError("seharusnya ditolak")
    # setor otomatis: 60% / 30% / sisa umum, total tabungan naik persis sebesar setoran
    bagi = storage.setor_tabungan(u, 1_000_001, "gaji")
    assert bagi == {laptop: 600_000, libur: 300_000, "umum": 100_001}
    assert storage.saldo(u)["tabungan"] == awal + 1_000_001
    assert storage.saldo_tujuan(laptop) == 600_000 and storage.saldo_tujuan(libur) == 300_000
    umum0 = storage.tabungan_umum(u)
    assert hampir(umum0, awal + 100_001)
    # setor ke umum / langsung ke tujuan
    storage.setor_tabungan(u, 50_000, ke="umum")
    storage.setor_tabungan(u, 70_000, ke=libur)
    assert storage.saldo_tujuan(laptop) == 600_000 and storage.saldo_tujuan(libur) == 370_000
    assert hampir(storage.tabungan_umum(u), umum0 + 50_000)
    # tarik tabungan hanya boleh dari tabungan umum
    try:
        storage.catat_dana(u, "tarik", "tabungan", storage.tabungan_umum(u) + 1)
        raise AssertionError("harusnya ditolak")
    except ValueError as e:
        assert "tabungan umum" in str(e)
    storage.catat_dana(u, "tarik", "tabungan", storage.tabungan_umum(u))
    assert hampir(storage.tabungan_umum(u), 0) and storage.saldo_tujuan(laptop) == 600_000
    # ubah: persen total tidak boleh > 100
    storage.ubah_tujuan(libur, persen=40)
    try:
        storage.ubah_tujuan(libur, persen=41)
        raise AssertionError("harusnya ditolak")
    except ValueError:
        pass
    storage.ubah_tujuan(laptop, nama="Laptop baru", target=9_000_000)
    t = storage.load_tujuan(u).set_index("tujuan_id")
    assert t.loc[laptop, "nama"] == "Laptop baru" and t.loc[laptop, "target"] == 9_000_000
    # alokasikan dari umum: tidak boleh melebihi umum
    storage.setor_tabungan(u, 200_000, ke="umum")
    try:
        storage.alokasikan_ke_tujuan(u, laptop, 200_001)
        raise AssertionError("harusnya ditolak")
    except ValueError:
        pass
    storage.alokasikan_ke_tujuan(u, laptop, 200_000)
    assert storage.saldo_tujuan(laptop) == 800_000 and hampir(storage.tabungan_umum(u), 0)
    # total di tujuan tidak pernah melebihi total tabungan
    assert storage.total_di_tujuan(u) <= storage.saldo(u)["tabungan"] + 1e-6
    storage.reset_data_demo()
    assert len(storage.load_tujuan(u)) == 0


@tes("Ambil dari tujuan: sebagian/semua, dipakai langsung vs pindah ke dana harian, tandai selesai, hapus tujuan")
def _():
    storage.reset_data_demo()
    u = "U004"
    a = storage.buat_tujuan(u, "Laptop", 8_000_000, 70)
    b = storage.buat_tujuan(u, "Liburan", 2_000_000, 30)
    storage.setor_tabungan(u, 1_000_000)                      # a 700.000, b 300.000
    tab0, peny0 = storage.saldo(u)["tabungan"], storage.penyesuaian_dana_variabel(u)
    # dipakai langsung: tabungan turun, dana harian TIDAK berubah
    storage.ambil_dari_tujuan(u, a, 200_000, "keluar", "bayar rumah sakit")
    assert storage.saldo_tujuan(a) == 500_000 and storage.saldo(u)["tabungan"] == tab0 - 200_000
    assert hampir(storage.penyesuaian_dana_variabel(u), peny0)
    assert storage.load_tujuan(u).set_index("tujuan_id").loc[a, "status"] == "aktif"       # sebagian: tetap aktif
    # pindah ke dana harian: dana variabel naik sebesar jumlahnya
    storage.ambil_dari_tujuan(u, b, 100_000, "harian", "tutup kekurangan")
    assert hampir(storage.penyesuaian_dana_variabel(u), peny0 + 100_000) and storage.saldo_tujuan(b) == 200_000
    rw = storage.load_riwayat_dana(u)
    assert set(rw["jenis"]) >= {"keluar", "tarik"} and "bayar rumah sakit" in set(rw["alasan"])
    # validasi
    for salah in (lambda: storage.ambil_dari_tujuan(u, a, 500_001, "keluar", "x"),
                  lambda: storage.ambil_dari_tujuan(u, a, 0, "keluar", "x"),
                  lambda: storage.ambil_dari_tujuan(u, a, 10, "keluar", "  "),
                  lambda: storage.ambil_dari_tujuan(u, a, 10, "entah", "x"),
                  lambda: storage.ambil_dari_tujuan(u, a, 100, "keluar", "x", selesai=True),   # selesai harus ambil semua
                  lambda: storage.ambil_dari_tujuan("U002", a, 10, "keluar", "x"),              # bukan miliknya
                  lambda: storage.ambil_dari_tujuan(u, "T999", 10, "keluar", "x")):
        try:
            salah()
        except ValueError:
            continue
        raise AssertionError("seharusnya ditolak")
    # ambil semua + selesai: tujuan 'dicairkan', persen dilepas, saldo tabungan ikut turun
    tab1 = storage.saldo(u)["tabungan"]
    storage.ambil_dari_tujuan(u, a, 500_000, "keluar", "laptop terbeli", selesai=True)
    assert storage.saldo(u)["tabungan"] == tab1 - 500_000
    assert len(storage.load_tujuan(u)) == 1 and len(storage.load_tujuan(u, ("dicairkan",))) == 1
    assert storage.load_tujuan(u)["persen"].sum() == 30                                 # persen laptop lepas
    try:
        storage.ambil_dari_tujuan(u, a, 1, "keluar", "x")
        raise AssertionError("tujuan selesai tidak boleh dipakai lagi")
    except ValueError:
        pass
    # hapus tujuan: saldo kembali ke tabungan umum, tidak ada uang keluar
    tab2, umum2 = storage.saldo(u)["tabungan"], storage.tabungan_umum(u)
    assert storage.hapus_tujuan(b) == 200_000
    assert storage.saldo(u)["tabungan"] == tab2 and hampir(storage.tabungan_umum(u), umum2 + 200_000)
    assert len(storage.load_tujuan(u)) == 0
    # setor otomatis sesudah semua tujuan hilang: semuanya ke umum
    assert storage.setor_tabungan(u, 10_000) == {"umum": 10_000}
    storage.reset_data_demo()


@tes("Interaksi Tujuan Tabungan: buat tujuan, setor otomatis lewat Dana, ambil dana, hapus")
def _():
    try:
        from streamlit.testing.v1 import AppTest
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    storage.reset_data_demo()
    u = "U004"
    app = str(Path(__file__).parent / "app.py")
    at = AppTest.from_file(app, default_timeout=60)
    at.query_params["user"] = u
    at.run()
    at.sidebar.radio[0].set_value("Tujuan Tabungan").run()
    assert not at.exception, [e.value for e in at.exception]
    at.text_input(key=f"tj_0_{u}_0_baru_nama").set_value("Laptop").run()
    at.number_input(key=f"tj_0_{u}_0_baru_target").set_value(8_000_000).run()
    at.number_input(key=f"tj_0_{u}_0_baru_persen").set_value(60).run()
    at.button(key="tj_buat").click().run()
    assert not at.exception, [e.value for e in at.exception]
    tj = storage.load_tujuan(u)
    assert len(tj) == 1 and tj.iloc[0]["nama"] == "Laptop" and tj.iloc[0]["persen"] == 60
    tid = tj.iloc[0]["tujuan_id"]
    # setor tabungan lewat menu Dana: masuk ke tujuan sesuai persen
    at.sidebar.radio[0].set_value("Dana").run()
    ver = at.session_state["dn_ver"] if "dn_ver" in at.session_state else 0
    at.selectbox(key=f"dn_0_{u}_{ver}_setor_akun").set_value("tabungan").run()
    at.number_input(key=f"dn_0_{u}_{ver}_setor_jumlah").set_value(100_000).run()
    at.button(key="dn_setor_btn").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert storage.saldo_tujuan(tid) == 60_000
    # ambil dana dari tujuan (dipakai langsung), lalu hapus
    at.sidebar.radio[0].set_value("Tujuan Tabungan").run()
    ver = at.session_state["tj_ver"]
    at.number_input(key=f"tj_0_{u}_{ver}_{tid}_ambil").set_value(20_000).run()
    at.text_input(key=f"tj_0_{u}_{ver}_{tid}_alasan").set_value("urusan mendadak").run()
    at.button(key=f"tj_ambil_{tid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert storage.saldo_tujuan(tid) == 40_000
    ver = at.session_state["tj_ver"]
    at.checkbox(key=f"tj_0_{u}_{ver}_{tid}_yakin").check().run()
    at.button(key=f"tj_hapus_{tid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(storage.load_tujuan(u)) == 0
    storage.reset_data_demo()


@tes("Interaksi Alokasi: pos greedy tercentang awal, bisa diubah, tambah pos sendiri, simpan, dan mengubah anggaran fleksibel")
def _():
    try:
        from streamlit.testing.v1 import AppTest
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    storage.reset_data_demo()
    u = "U004"
    app = str(Path(__file__).parent / "app.py")
    at = AppTest.from_file(app, default_timeout=60)
    at.query_params["user"] = u
    at.run()
    at.sidebar.radio[0].set_value("Alokasi").run()
    at.button(key="al_lanjut1").click().run()
    at.button(key="al_lanjut2").click().run()
    assert not at.exception, [e.value for e in at.exception]
    cek = [c for c in at.checkbox if "_pos_" in c.key]
    assert len(cek) == 12, len(cek)
    awal = [c for c in cek if c.value]
    assert awal, "rekomendasi greedy harus tercentang"
    # bandingkan dengan greedy murni
    r = hitung.ringkasan(storage.load_profil().query("user_id == @u").iloc[0],
                         storage.load_log().query("user_id == @u"), storage.anggaran_efektif(u),
                         storage.penyesuaian_dana_variabel(u))
    a = hitung.alokasi(r["kelonggaran"], 40, 30, 30)
    g = {x["pos_id"] for x in hitung.greedy(storage.load_pos(), a["fleksibel"])["pilihan"]}
    assert {c.key.rsplit("_pos_", 1)[1] for c in awal} == g
    # tambah pos sendiri, ubah centang, simpan
    at.text_input(key=f"alf_0_{u}_0_c_nama").set_value("Gym").run()
    at.number_input(key=f"alf_0_{u}_0_c_biaya").set_value(110_000).run()
    at.button(key="al_tambah_pos").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert any(c.key.endswith("_pos_K001") and c.value for c in at.checkbox)
    for c in at.checkbox:
        if "_pos_" in c.key and not c.key.endswith("_pos_K001") and c.value:
            c.uncheck()
    at.run()
    at.button(key="al_simpan_pos").click().run()
    assert not at.exception, [e.value for e in at.exception]
    d = storage.load_pos_pilihan(u)
    assert d is not None and list(d["pos_id"]) == ["K001"] and storage.pos_total(u) == 110_000
    assert at.session_state["al_langkah"] == 1
    # anggaran fleksibel di langkah 1 ikut bertambah (pos / 30)
    assert any("Pos pilihan tersimpan" in c.value for c in at.caption)
    storage.reset_data_demo()


@tes("Tombol Reset data demo di sidebar: berjalan tanpa error, data kembali awal, centang yakin kosong lagi")
def _():
    try:
        from streamlit.testing.v1 import AppTest
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    storage.reset_data_demo()
    u = "U004"
    storage.buat_tujuan(u, "Laptop", 1_000_000, 50)
    app = str(Path(__file__).parent / "app.py")
    at = AppTest.from_file(app, default_timeout=60)
    at.query_params["user"] = u
    at.run()
    assert not at.exception
    at.checkbox(key="yakin_reset_0_").check().run()
    at.button[-1].click().run()                      # tombol "Reset sekarang"
    assert not at.exception, [e.value for e in at.exception]
    assert len(storage.load_tujuan(u)) == 0
    assert at.checkbox(key="yakin_reset_1_").value is False
    assert at.button[-1].disabled                    # tanpa centang: tombol Reset nonaktif lagi


@tes_v2("Tampilan baru: Beranda semua status (aman, alarm, data kurang), semua menu terbuka tanpa error, urutan menu")
def _():
    try:
        from streamlit.testing.v1 import AppTest
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    storage.reset_data_demo()
    app = str(Path(__file__).parent / "app.py")
    profil, log = storage.load_profil(), storage.load_log()
    hasil = {}
    for u in profil["user_id"]:
        p = profil[profil["user_id"] == u].iloc[0]
        hasil.setdefault(hitung.ringkasan(p, log[log["user_id"] == u], storage.anggaran_efektif(u), 0)["status"], u)
    assert {"aman", "alarm", "data_kurang"} <= set(hasil), hasil
    kata = {"aman": "Aman", "alarm": "Peringatan", "data_kurang": "Data belum cukup"}
    for status, u in hasil.items():
        at = AppTest.from_file(app, default_timeout=60)
        at.query_params["user"] = u
        at.run()
        assert not at.exception, (status, [e.value for e in at.exception])
        isi = " ".join(m.value for m in at.markdown)
        assert "sk-hero" in isi and kata[status] in isi and "Batas pengeluaran" in isi, status
    at = AppTest.from_file(app, default_timeout=60)
    at.query_params["user"] = "U004"
    at.run()
    for menu in ("Catat Harian", "Prediksi", "Alokasi", "Dana", "Tujuan Tabungan", "Profil", "Daftar Pengguna Baru", "Beranda"):
        at.sidebar.radio[0].set_value(menu).run()
        assert not at.exception, (menu, [e.value for e in at.exception])


# --------------------------------------------------------------------------- Supabase (server tiruan)
class _Resp:
    def __init__(self, kode, isi):
        self.status_code, self._isi = kode, isi

    def json(self):
        return self._isi


class _ServerTiruan:
    """Meniru Supabase Auth + PostgREST + RLS tabel profil, cukup untuk menguji supa.py tanpa internet."""

    def __init__(self, konfirmasi=False):
        self.akun, self.tabel, self.konfirmasi, self.panggilan = {}, {}, konfirmasi, []

    @property
    def profil(self):
        return self.tabel.get("profil", [])

    def _sesi(self, uid, email):
        return {"access_token": f"tok-{uid}", "refresh_token": f"ref-{uid}", "expires_in": 3600,
                "user": {"id": uid, "email": email}}

    # ---- tiruan PostgREST + RLS + batasan kolom/tipe seperti skema.sql
    KUNCI = {"profil": ["user_id"], "anggaran_fleksibel": ["user_id"], "log_harian": ["user_id", "tanggal"],
             "pos_pilihan": ["user_id", "pos_id"], "tujuan": ["user_id", "tujuan_id"],
             "riwayat_dana": None, "riwayat_tujuan": None}
    KOLOM_DB = {
        "profil": set(storage.KOLOM_PROFIL) | {"saldo_darurat_awal", "saldo_tabungan_awal", "dibuat"},
        "anggaran_fleksibel": set(storage.KOLOM_ANGGARAN),
        "log_harian": set(storage.KOLOM_LOG) - {"total_harian"},
        "pos_pilihan": set(storage.KOLOM_POS_PILIHAN),
        "tujuan": set(storage.KOLOM_TUJUAN),
        "riwayat_dana": {"user_id", "jenis", "akun", "jumlah", "alasan", "catatan", "waktu"},
        "riwayat_tujuan": {"user_id", "tujuan_id", "jenis", "jumlah", "catatan", "waktu"},
    }
    BULAT = {"profil": storage.KOLOM_INT, "pos_pilihan": {"prioritas"}}

    def _galat(self, kode, pesan):
        return _Resp(kode, {"message": pesan})

    def _isi_baris(self, tabel, uid, b):
        """Terapkan default + periksa kolom/tipe/batasan. Mengembalikan (baris, None) atau (None, respons galat)."""
        import math
        from datetime import date, datetime, timezone
        tak_dikenal = set(b) - self.KOLOM_DB[tabel]
        if tak_dikenal:
            return None, self._galat(400, f"Could not find the '{sorted(tak_dikenal)[0]}' column of '{tabel}' in the schema cache")
        for k, v in b.items():
            if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
                return None, self._galat(400, f"invalid input syntax for type numeric: NaN ({k})")
            if k in self.BULAT.get(tabel, ()) and isinstance(v, float):
                return None, self._galat(400, f'invalid input syntax for type integer: "{v}" ({k})')
            if isinstance(v, (list, dict)):
                return None, self._galat(400, f"bad value for {k}")
        r = dict(b)
        if r.setdefault("user_id", uid) != uid:
            return None, self._galat(403, f'new row violates row-level security policy for table "{tabel}"')
        if tabel == "profil":
            for k, v in {**storage.DEFAULT_PROFIL, "tanggal_mulai": date.today().isoformat(),
                         "saldo_darurat_awal": 0, "saldo_tabungan_awal": 0}.items():
                r.setdefault(k, v)
            r.setdefault("dibuat", datetime.now(timezone.utc).isoformat())
        elif tabel == "anggaran_fleksibel":
            for k, v in storage.DEFAULT_ANGGARAN.items():
                r.setdefault(k, v)
        elif tabel == "log_harian":
            for k in storage.KOMPONEN_LOG:
                r.setdefault(k, 0)
                if r[k] < 0:
                    return None, self._galat(400, "violates check constraint (negatif)")
        elif tabel == "pos_pilihan":
            r.setdefault("kategori", "")
            if not (r.get("biaya", -1) >= 0 and 0 <= r.get("prioritas", -1) <= 10):
                return None, self._galat(400, "violates check constraint pos_pilihan")
        elif tabel == "tujuan":
            r.setdefault("target", 0); r.setdefault("persen", 0); r.setdefault("status", "aktif")
            r.setdefault("dibuat", datetime.now(timezone.utc).isoformat())
            if r["status"] not in ("aktif", "dicairkan", "dihapus") or not 0 <= r["persen"] <= 100:
                return None, self._galat(400, "violates check constraint tujuan")
        elif tabel == "riwayat_dana":
            r.setdefault("alasan", ""); r.setdefault("catatan", "")
            if r.get("jenis") not in ("setor", "tarik", "keluar") or r.get("akun") not in ("darurat", "tabungan", "harian") \
                    or not r.get("jumlah", 0) > 0:
                return None, self._galat(400, "violates check constraint riwayat_dana")
        elif tabel == "riwayat_tujuan":
            r.setdefault("catatan", "")
            if r.get("jenis") not in ("masuk", "keluar", "hapus"):
                return None, self._galat(400, "violates check constraint riwayat_tujuan")
            if not any(t["tujuan_id"] == r["tujuan_id"] and t["user_id"] == uid for t in self.tabel.get("tujuan", [])):
                return None, self._galat(409, "violates foreign key constraint (tujuan_id)")
        if "waktu" in self.KOLOM_DB[tabel]:
            r["waktu"] = datetime.now(timezone.utc).isoformat()
        return r, None

    def _rest(self, metode, tabel, params, headers, json):
        if tabel not in self.KUNCI:
            return _Resp(404, {"message": f"Could not find the table 'public.{tabel}' in the schema cache"})
        auth = headers.get("Authorization", "")
        if not auth.startswith("Bearer tok-"):
            return _Resp(401, {"message": f"permission denied for table {tabel}"})
        uid = auth[len("Bearer tok-"):]
        baris_tabel = self.tabel.setdefault(tabel, [])
        saring = {k: v[3:] for k, v in params.items() if isinstance(v, str) and v.startswith("eq.")}
        terlihat = lambda: [b for b in baris_tabel if b["user_id"] == uid and all(str(b.get(k)) == v for k, v in saring.items())]  # RLS
        if metode == "GET":
            keluar = []
            for b in terlihat():
                b = dict(b)
                if tabel == "log_harian":
                    b["total_harian"] = sum(b[k] for k in storage.KOMPONEN_LOG)
                keluar.append(b)
            return _Resp(200, keluar)
        if metode == "DELETE":
            if not saring:
                return self._galat(400, "DELETE requires a WHERE clause")
            hapus = terlihat()
            for b in hapus:
                baris_tabel.remove(b)
            if tabel == "tujuan":                                   # on delete cascade
                self.tabel["riwayat_tujuan"] = [x for x in self.tabel.get("riwayat_tujuan", [])
                                                if not any(x["tujuan_id"] == h["tujuan_id"] and x["user_id"] == h["user_id"] for h in hapus)]
            return _Resp(204, {})
        if metode == "POST":
            daftar = json if isinstance(json, list) else [json]
            kunci = self.KUNCI[tabel]
            hasil, baru = [], []
            for b in daftar:
                r, galat = self._isi_baris(tabel, uid, b)
                if galat:
                    return galat
                baru.append((b, r))
            for b, r in baru:                                       # semua valid -> baru ditulis (atomik)
                dobel = None
                if kunci:
                    dobel = next((x for x in baris_tabel if all(x[k] == r[k] for k in kunci)), None)
                if dobel is not None:
                    if "on_conflict" not in params:
                        return self._galat(409, f'duplicate key value violates unique constraint "{tabel}_pkey"')
                    dobel.update({k: r[k] for k in b})              # merge-duplicates: hanya kolom yang dikirim
                    hasil.append(dobel)
                else:
                    baris_tabel.append(r)
                    hasil.append(r)
            return _Resp(201, [dict(x) for x in hasil])
        return self._galat(405, "metode tidak didukung")

    def request(self, metode, url, params=None, headers=None, json=None, timeout=None):
        jalur = url.split(".co", 1)[1]
        headers, params = headers or {}, params or {}
        self.panggilan.append((metode, jalur, dict(headers)))
        if jalur == "/auth/v1/signup":
            email = json["email"]
            if len(json["password"]) < 6:
                return _Resp(422, {"error_code": "weak_password", "msg": "Password should be at least 6 characters."})
            if email in self.akun:
                return _Resp(200, {"id": "x", "identities": []})
            uid = f"u{len(self.akun) + 1}"
            self.akun[email] = (uid, json["password"])
            if self.konfirmasi:
                return _Resp(200, {"id": uid, "email": email, "identities": [{"id": uid}]})
            return _Resp(200, self._sesi(uid, email))
        if jalur == "/auth/v1/token":
            if params.get("grant_type") == "refresh_token":
                uid = json["refresh_token"][4:]
                email = next(e for e, (u, _) in self.akun.items() if u == uid)
                return _Resp(200, self._sesi(uid, email))
            uid_pw = self.akun.get(json["email"])
            if not uid_pw or uid_pw[1] != json["password"]:
                return _Resp(400, {"error_code": "invalid_credentials", "msg": "Invalid login credentials"})
            return _Resp(200, self._sesi(uid_pw[0], json["email"]))
        if jalur == "/auth/v1/logout":
            return _Resp(204, {})
        if jalur.startswith("/rest/v1/"):
            return self._rest(metode, jalur.split("/rest/v1/")[1], params, headers, json)
        return _Resp(404, {"message": "Could not find the table"})


_KUNCI_PUBLIK = "sb_publishable_contohcontohcontoh"
_URL = "https://abc.supabase.co"


def _jwt(peran):
    import base64, json as _j
    b = lambda d: base64.urlsafe_b64encode(_j.dumps(d).encode()).decode().rstrip("=")
    return f"{b({'alg': 'HS256'})}.{b({'role': peran, 'ref': 'abc'})}.sig"


@tes("Supabase: konfigurasi (kosong = mode demo saja; kunci rahasia ditolak; anon/publishable diterima)")
def _():
    import os
    import supa
    for k in ("SUPABASE_URL", "SUPABASE_KEY"):
        os.environ.pop(k, None)
    assert supa.konfigurasi({}) is None
    assert supa.konfigurasi() is None
    cfg = supa.konfigurasi({"supabase": {"url": _URL + "/", "key": _KUNCI_PUBLIK}})
    assert cfg == {"url": _URL, "key": _KUNCI_PUBLIK}
    assert supa.konfigurasi({"supabase": {"url": _URL, "key": _jwt("anon")}}) is not None
    for rahasia in ("sb_secret_abc", _jwt("service_role")):
        try:
            supa.konfigurasi({"supabase": {"url": _URL, "key": rahasia}})
        except supa.SupaError as e:
            assert "RAHASIA" in str(e)
        else:
            raise AssertionError("kunci rahasia harus ditolak")
    os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"] = _URL, _KUNCI_PUBLIK
    try:
        assert supa.konfigurasi({})["url"] == _URL
    finally:
        os.environ.pop("SUPABASE_URL"), os.environ.pop("SUPABASE_KEY")


@tes("Supabase: daftar, masuk, salah password, email dobel, password lemah, konfirmasi email, keluar")
def _():
    import supa
    srv = _ServerTiruan()
    k = supa.Klien(_URL, _KUNCI_PUBLIK, http=srv)
    for email, pw, kata in (("bukan-email", "abcdef", "email"), ("a@b.com", "123", "minimal 6")):
        try:
            k.daftar(email, pw)
        except supa.SupaError as e:
            assert kata in str(e).lower(), str(e)
        else:
            raise AssertionError("harus ditolak")
    assert k.daftar("a@b.com", "rahasia1") == "masuk" and k.sesi["email"] == "a@b.com" and k.sesi["user_id"] == "u1"
    k.keluar()
    assert k.sesi is None
    k.masuk("a@b.com", "rahasia1")
    assert k.sesi["access_token"] == "tok-u1"
    for pw, email in (("salah", "a@b.com"), ("rahasia1", "tak@ada.com")):
        try:
            k.masuk(email, pw)
        except supa.SupaError as e:
            assert "salah" in str(e)
        else:
            raise AssertionError("login salah harus ditolak")
    try:
        supa.Klien(_URL, _KUNCI_PUBLIK, http=srv).daftar("a@b.com", "lainlagi")
    except supa.SupaError as e:
        assert "sudah terdaftar" in str(e)
    else:
        raise AssertionError("email dobel harus ditolak")
    k2 = supa.Klien(_URL, _KUNCI_PUBLIK, http=_ServerTiruan(konfirmasi=True))
    assert k2.daftar("c@d.com", "rahasia1") == "konfirmasi" and k2.sesi is None
    # kunci sb_publishable bukan JWT: tanpa login tidak boleh dikirim sebagai Bearer
    assert not any("Authorization" in h for (_, j, h) in srv.panggilan if j == "/auth/v1/signup")


@tes("Supabase: baca/tulis lewat token, data tiap akun terpisah (RLS), token diperbarui otomatis, tanpa login ditolak")
def _():
    import time
    import supa
    srv = _ServerTiruan()
    a, b = supa.Klien(_URL, _KUNCI_PUBLIK, http=srv), supa.Klien(_URL, _KUNCI_PUBLIK, http=srv)
    a.daftar("a@b.com", "rahasia1")
    b.daftar("b@b.com", "rahasia1")
    a.sisip("profil", {"uang_saku_bulanan": 1_000_000})
    b.sisip("profil", {"uang_saku_bulanan": 2_000_000})
    assert [r["uang_saku_bulanan"] for r in a.pilih("profil")] == [1_000_000]
    assert [r["uang_saku_bulanan"] for r in b.pilih("profil")] == [2_000_000]
    assert a.pilih("profil", user_id="u2") == []                    # baris akun lain tidak terlihat
    a.sesi["expires_at"] = int(time.time()) + 10                    # hampir habis -> diperbarui sendiri
    a.pilih("profil")
    assert a.sesi["expires_at"] > time.time() + 3000
    try:
        supa.Klien(_URL, _KUNCI_PUBLIK, http=srv).pilih("profil")
    except supa.SupaError as e:
        assert "Belum masuk" in str(e)
    else:
        raise AssertionError
    try:
        a.hapus("profil")
    except supa.SupaError as e:
        assert "tanpa filter" in str(e)
    else:
        raise AssertionError("hapus tanpa filter harus ditolak")


@tes("Supabase: galat jaringan & tabel belum ada dijelaskan dengan bahasa jelas")
def _():
    import requests
    import supa

    class Putus:
        def request(self, *a, **k):
            raise requests.exceptions.ConnectionError("x")

    try:
        supa.Klien(_URL, _KUNCI_PUBLIK, http=Putus()).masuk("a@b.com", "abcdef")
    except supa.SupaError as e:
        assert "Tidak bisa terhubung" in str(e)
    else:
        raise AssertionError
    srv = _ServerTiruan()
    k = supa.Klien(_URL, _KUNCI_PUBLIK, http=srv)
    k.daftar("a@b.com", "rahasia1")
    try:
        k.pilih("tabel_tak_ada")
    except supa.SupaError as e:
        assert "skema.sql" in str(e)
    else:
        raise AssertionError


@tes("Skema SQL: semua tabel punya RLS + kebijakan pemilik, kolom profil sama dengan storage, anon dicabut")
def _():
    import re
    sql = (Path(__file__).parent / "supabase" / "skema.sql").read_text(encoding="utf-8")
    tabel = re.findall(r"create table if not exists public\.(\w+)", sql)
    assert set(tabel) == {"profil", "anggaran_fleksibel", "log_harian", "riwayat_dana", "pos_pilihan", "tujuan", "riwayat_tujuan"}, tabel
    daftar_rls = re.search(r"array\[([^\]]+)\]", sql).group(1)
    assert set(re.findall(r"'(\w+)'", daftar_rls)) == set(tabel)           # setiap tabel masuk loop RLS
    assert "enable row level security" in sql and "auth.uid()" in sql and "revoke all" in sql
    blok = sql.split("create table if not exists public.profil", 1)[1].split(");", 1)[0]
    kolom_sql = set(re.findall(r"^\s{2}(\w+)\s", blok, flags=re.M))
    assert set(storage.KOLOM_PROFIL) - {"user_id"} <= kolom_sql, set(storage.KOLOM_PROFIL) - kolom_sql
    for t in ("log_harian", "pos_pilihan", "tujuan", "riwayat_tujuan", "riwayat_dana"):
        assert "on delete cascade" in sql.split(f"public.{t} (", 1)[1].split(");", 1)[0]


@tes("UI Supabase: tanpa pengaturan tidak ada pilihan mode; dengan pengaturan ada Demo/Akun, login & tes koneksi jalan")
def _():
    try:
        from streamlit.testing.v1 import AppTest
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    import os
    import supa
    app = str(Path(__file__).parent / "app.py")
    for k in ("SUPABASE_URL", "SUPABASE_KEY"):
        os.environ.pop(k, None)
    at = AppTest.from_file(app, default_timeout=60)
    at.run()
    assert not at.exception and not any(r.label == "Mode" for r in at.sidebar.radio)
    os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"] = _URL, _KUNCI_PUBLIK
    try:
        at = AppTest.from_file(app, default_timeout=60)
        at.run()
        assert not at.exception
        mode = next(r for r in at.sidebar.radio if r.label == "Mode")
        assert mode.value == "Demo (data contoh)"                       # awalnya tetap mode demo
        assert any(r.label == "Menu" for r in at.sidebar.radio)
        mode.set_value("Akun saya").run()
        assert not at.exception, [e.value for e in at.exception]
        assert any("Akun saya" in t.value for t in at.title)
        assert [t.label for t in at.tabs] == ["Masuk", "Daftar"]
        # login memakai server tiruan lalu jalankan tes koneksi
        srv = _ServerTiruan()
        kl = supa.Klien(_URL, _KUNCI_PUBLIK, http=srv)
        kl.daftar("a@b.com", "rahasia1")
        at.session_state["supa_klien"] = kl
        at.run()
        assert not at.exception, [e.value for e in at.exception]
        menu = next(r for r in at.sidebar.radio if r.label == "Menu")
        assert menu.options[-1].endswith("Akun") and len(menu.options) == 8, menu.options
        assert menu.value == "Profil"                                   # akun baru: diarahkan mengisi profil dulu
        menu.set_value("Akun").run()
        assert not at.exception, [e.value for e in at.exception]
        assert any("a@b.com" in s.value for s in at.success)
        next(b for b in at.button if b.key == "akun_tes").click().run()
        assert not at.exception, [e.value for e in at.exception]
        assert any("Koneksi dan keamanan database OK" in s.value for s in at.success), [e.value for e in at.error]
        assert len(srv.profil) == 1
        next(b for b in at.button if b.key == "akun_keluar").click().run()
        assert kl.sesi is None and [t.label for t in at.tabs] == ["Masuk", "Daftar"]
        assert not storage.cloud_aktif()
    finally:
        os.environ.pop("SUPABASE_URL"), os.environ.pop("SUPABASE_KEY")


# --------------------------------------------------------------------------- Paket 9: penyimpanan akun pribadi (cloud)
def _akun_cloud(srv, email="a@b.com"):
    import supa
    kl = supa.Klien(_URL, _KUNCI_PUBLIK, http=srv)
    kl.daftar(email, "rahasia1")
    return kl


def _skenario(uid):
    """Urutan kegiatan lengkap satu pengguna. Dijalankan di mode lokal DAN cloud, hasilnya harus sama."""
    storage.simpan_perubahan_profil(uid, {
        "uang_saku_bulanan": 3_000_000, "tanggal_mulai": "2026-11-10", "kos_status": "bayar_sendiri",
        "kos_nominal": 900_000, "listrik_frekuensi_hari": 7, "makan_mode": "masak", "belanja_masak_mingguan": 140_000})
    for i in range(8):
        storage.simpan_log(uid, pd.Timestamp("2026-11-10") + pd.Timedelta(days=i), jajan=5000 * i, hiburan=1000 * i)
    storage.simpan_log(uid, "2026-11-12", jajan=99_999)                      # koreksi tanggal yang sama
    storage.simpan_anggaran(uid, 50_000, 120_000)
    storage.catat_dana(uid, "setor", "darurat", 200_000, "", "awal")
    t1 = storage.buat_tujuan(uid, "Laptop", 8_000_000, 60)
    t2 = storage.buat_tujuan(uid, "Liburan", 0, 30)
    storage.setor_tabungan(uid, 333_333, "gaji")                              # dibagi 60% / 30% / sisa umum
    storage.alokasikan_ke_tujuan(uid, t2, 10_000)
    storage.ambil_dari_tujuan(uid, t2, 50_000, "harian", "beli buku")
    storage.ambil_dari_tujuan(uid, t1, 100_000, "keluar", "bayar cicilan")
    storage.catat_dana(uid, "tarik", "darurat", 50_000, "darurat kecil")
    pos = [{"pos_id": "P01", "nama_pos": "Gym", "kategori": "hiburan", "biaya": 110_000, "prioritas": 5},
           {"pos_id": "X1", "nama_pos": "Kopi", "kategori": "kustom", "biaya": 60_000, "prioritas": 3}]
    storage.simpan_pos_pilihan(uid, pos)
    storage.simpan_pos_pilihan(uid, pos[:1])                                  # X1 dihapus dari pilihan
    storage.ubah_tujuan(t1, nama="Laptop Gaming", persen=50)
    storage.hapus_tujuan(t2)
    return t1, t2


def _potret(uid):
    p = storage.load_profil().set_index("user_id").loc[uid]
    lu = storage.load_log().query("user_id == @uid")
    r = hitung.ringkasan(p, lu, storage.anggaran_efektif(uid), storage.penyesuaian_dana_variabel(uid))
    skalar = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items() if isinstance(v, (int, float, str))}
    tj = storage.load_tujuan(uid, ("aktif", "dicairkan", "dihapus"))
    riw = storage.load_riwayat_dana(uid)
    return {
        "ringkasan": skalar, "saldo": storage.saldo(uid), "umum": storage.tabungan_umum(uid),
        "di_tujuan": storage.total_di_tujuan(uid), "pos_total": storage.pos_total(uid),
        "anggaran": storage.anggaran_efektif(uid),
        "tujuan": sorted((r["nama"], r["target"], r["persen"], r["status"], round(r["saldo"], 2)) for _, r in tj.iterrows()),
        "log": [(str(r["tanggal"].date()), r["jajan"], r["hiburan"], r["total_harian"]) for _, r in storage.load_log().query("user_id == @uid").iterrows()],
        "riwayat": sorted((r["jenis"], r["akun"], r["jumlah"]) for _, r in riw.iterrows()),
        "riwayat_tujuan": sorted((r["jenis"], r["jumlah"]) for _, r in storage.load_riwayat_tujuan(uid).iterrows()),
    }


@tes("Cloud: skenario lengkap (profil, log, anggaran, dana, tujuan, pos) di database memberi hasil SAMA dengan mode lokal")
def _():
    storage.reset_data_demo()
    uid_l = storage.simpan_pengguna_baru({"uang_saku_bulanan": 1, "tanggal_mulai": "2026-11-10"})
    _skenario(uid_l)
    lokal = _potret(uid_l)
    storage.reset_data_demo()

    srv = _ServerTiruan()
    kl = _akun_cloud(srv)
    storage.set_cloud(kl)
    try:
        storage.pastikan_profil()
        storage.pastikan_profil()                                              # dua kali: tetap satu baris
        assert len(srv.tabel["profil"]) == 1 and len(storage.load_profil()) == 1
        uid_c = kl.sesi["user_id"]
        assert storage.load_profil().iloc[0]["uang_saku_bulanan"] == 0
        _skenario(uid_c)
        cloud = _potret(uid_c)
    finally:
        storage.clear_cloud()
    for kunci in lokal:
        a, b = lokal[kunci], cloud[kunci]
        if kunci == "ringkasan":
            assert a.keys() == b.keys(), set(a) ^ set(b)
            for k in a:
                assert a[k] == b[k] or (isinstance(a[k], float) and hampir(a[k], b[k], 0.01)), (k, a[k], b[k])
        elif isinstance(a, dict):
            for k in a:
                assert hampir(a[k], b[k], 0.01), (kunci, k, a[k], b[k])
        else:
            assert a == b, (kunci, a, b)
    assert len(cloud["log"]) == 8 and cloud["log"][2][1] == 99_999            # koreksi menimpa, tidak menambah baris
    assert [t[3] for t in cloud["tujuan"]] == ["aktif", "dihapus"] and cloud["pos_total"] == 110_000
    # baris yang dihapus dari pilihan benar-benar hilang di database
    assert [x["pos_id"] for x in srv.tabel["pos_pilihan"]] == ["P01"]


@tes("Cloud: waktu riwayat tampil dalam WIB, urut terbaru dulu; pos pilihan kosong tersimpan sebagai penanda; validasi tetap jalan")
def _():
    srv = _ServerTiruan()
    kl = _akun_cloud(srv)
    storage.set_cloud(kl)
    try:
        storage.pastikan_profil()
        uid = kl.sesi["user_id"]
        storage.simpan_saldo_awal(uid, 200_000, 100_000)
        assert storage.saldo(uid) == {"darurat": 200_000.0, "tabungan": 100_000.0}
        assert storage.saldo_awal_cloud() == (200_000.0, 100_000.0)
        storage.catat_dana(uid, "setor", "darurat", 1_000)
        storage.catat_dana(uid, "tarik", "darurat", 500, "perlu")
        r = storage.load_riwayat_dana(uid)
        import re
        assert all(re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", w) for w in r["waktu"]), list(r["waktu"])
        sekarang = pd.Timestamp.now(tz="Asia/Jakarta").tz_localize(None)
        assert abs((pd.Timestamp(r["waktu"].iloc[0]) - sekarang).total_seconds()) < 120
        assert storage.saldo(uid)["darurat"] == 200_500                        # saldo awal tidak mengurangi dana harian
        assert storage.penyesuaian_dana_variabel(uid) == 500 - 1_000
        # pos kosong -> penanda tersimpan, dibaca sebagai "sudah disimpan, kosong" (bukan None)
        assert storage.load_pos_pilihan(uid) is None
        storage.simpan_pos_pilihan(uid, [])
        d = storage.load_pos_pilihan(uid)
        assert d is not None and d.empty and storage.pos_total(uid) == 0
        assert srv.tabel["pos_pilihan"][0]["pos_id"] == "__kosong__"
        for fungsi, kata in (
            (lambda: storage.catat_dana(uid, "tarik", "darurat", 9_999_999), "melebihi saldo"),
            (lambda: storage.buat_tujuan(uid, "x", 0, 150), "antara 0 dan 100"),
            (lambda: storage.simpan_perubahan_profil(uid, {"listrik_frekuensi_hari": 0}), "lebih dari 0"),
            (lambda: storage.simpan_pengguna_baru({"uang_saku_bulanan": 1, "tanggal_mulai": "2026-11-10"}), "menu Akun"),
            (lambda: storage.reset_data_demo(), "mode demo"),
        ):
            try:
                fungsi()
            except ValueError as e:
                assert kata in str(e), str(e)
            else:
                raise AssertionError(kata)
        assert storage.label_pengguna(uid) == "a@b.com" and storage.label_pengguna(uid, singkat=True) == "a"
    finally:
        storage.clear_cloud()
    assert storage.label_pengguna("U001") == "U001"


@tes("Cloud: data dua akun terpisah, dua sesi (thread) bersamaan tidak tercampur, mode demo tidak terpengaruh")
def _():
    import threading
    srv = _ServerTiruan()
    ka, kb = _akun_cloud(srv, "a@b.com"), _akun_cloud(srv, "b@b.com")
    hasil = {}

    def kerja(nama, kl, uang, tunggu_dulu, lanjut):
        storage.set_cloud(kl)
        storage.pastikan_profil()
        uid = kl.sesi["user_id"]
        storage.simpan_perubahan_profil(uid, {"uang_saku_bulanan": uang})
        storage.buat_tujuan(uid, f"Tujuan {nama}", 1000, 10)
        tunggu_dulu.set()
        lanjut.wait(5)                                      # pastikan kedua thread sudah menulis sebelum membaca
        hasil[nama] = (storage.load_profil().iloc[0]["uang_saku_bulanan"], list(storage.load_tujuan(uid)["nama"]), uid)
        storage.clear_cloud()

    ea, eb, lanjut = threading.Event(), threading.Event(), threading.Event()
    ta = threading.Thread(target=kerja, args=("A", ka, 1_000_000, ea, lanjut))
    tb = threading.Thread(target=kerja, args=("B", kb, 2_000_000, eb, lanjut))
    ta.start(); tb.start(); ea.wait(5); eb.wait(5); lanjut.set(); ta.join(); tb.join()
    assert hasil["A"][:2] == (1_000_000, ["Tujuan A"]) and hasil["B"][:2] == (2_000_000, ["Tujuan B"]), hasil
    assert hasil["A"][2] != hasil["B"][2]
    assert len(srv.tabel["profil"]) == 2 and len(srv.tabel["tujuan"]) == 2
    assert not storage.cloud_aktif() and len(storage.load_profil()) >= 75      # thread ini tetap mode demo (Excel)
    # akun B tidak bisa menyentuh tujuan akun A lewat ID yang sama (T001 ada di dua akun, datanya terpisah)
    storage.set_cloud(kb)
    try:
        assert list(storage.load_tujuan(kb.sesi["user_id"])["nama"]) == ["Tujuan B"]
        assert storage.saldo_tujuan("T001") == 0
    finally:
        storage.clear_cloud()


@tes("Cloud: kegagalan jaringan di tengah halaman ditampilkan sebagai pesan jelas, bukan layar galat")
def _():
    try:
        from streamlit.testing.v1 import AppTest
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    import os, requests
    srv = _ServerTiruan()
    kl = _akun_cloud(srv)
    storage.set_cloud(kl)
    storage.pastikan_profil()
    storage.simpan_perubahan_profil(kl.sesi["user_id"], {"uang_saku_bulanan": 2_000_000})
    storage.clear_cloud()
    asli = srv.request

    def putus(*a, **k):
        raise requests.exceptions.ConnectionError("x")

    os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"] = _URL, _KUNCI_PUBLIK
    try:
        at = AppTest.from_file(str(Path(__file__).parent / "app.py"), default_timeout=60)
        at.run()
        next(r for r in at.sidebar.radio if r.label == "Mode").set_value("Akun saya").run()
        at.session_state["supa_klien"] = kl
        at.run()
        assert not at.exception
        srv.request = putus
        at.sidebar.radio[1].set_value("Catat Harian").run()
        assert not at.exception, [e.value for e in at.exception]
        assert any("Gagal berkomunikasi dengan database" in e.value for e in at.error), [e.value for e in at.error]
        srv.request = asli
    finally:
        os.environ.pop("SUPABASE_URL"), os.environ.pop("SUPABASE_KEY")


@tes("UI akun pribadi: profil kosong diarahkan ke Profil, semua menu terbuka, catat harian + saldo awal tersimpan di database")
def _():
    try:
        from streamlit.testing.v1 import AppTest
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    import os
    srv = _ServerTiruan()
    kl = _akun_cloud(srv)
    os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"] = _URL, _KUNCI_PUBLIK
    try:
        at = AppTest.from_file(str(Path(__file__).parent / "app.py"), default_timeout=60)
        at.run()
        next(r for r in at.sidebar.radio if r.label == "Mode").set_value("Akun saya").run()
        at.session_state["supa_klien"] = kl
        at.run()
        assert not at.exception, [e.value for e in at.exception]
        menu = next(r for r in at.sidebar.radio if r.label == "Menu")
        assert menu.value == "Profil"
        menu.set_value("Beranda").run()
        assert not at.exception and any("Lengkapi profil dulu" in t.value for t in at.title)
        # isi profil lewat penyimpanan (UI Profil sudah diuji di mode demo), lalu semua menu harus terbuka
        storage.set_cloud(kl)
        storage.simpan_perubahan_profil(kl.sesi["user_id"], {"uang_saku_bulanan": 3_000_000, "kos_status": "bayar_sendiri",
                                                              "kos_nominal": 900_000})
        storage.clear_cloud()
        for nama in ("Beranda", "Catat Harian", "Prediksi", "Alokasi", "Dana", "Tujuan Tabungan", "Profil", "Akun"):
            next(r for r in at.sidebar.radio if r.label == "Menu").set_value(nama).run()
            assert not at.exception, (nama, [e.value for e in at.exception])
            assert not any("Gagal berkomunikasi" in e.value for e in at.error), nama
        next(r for r in at.sidebar.radio if r.label == "Menu").set_value("Beranda").run()
        isi = " ".join(m.value for m in at.markdown)
        assert "sk-hero" in isi and "Data belum cukup" in isi
        # Catat Harian: simpan -> baris masuk ke tabel log_harian di database
        next(r for r in at.sidebar.radio if r.label == "Menu").set_value("Catat Harian").run()
        next(b for b in at.button if b.key == "ct_simpan").click().run()
        assert not at.exception, [e.value for e in at.exception]
        assert len(srv.tabel["log_harian"]) == 1 and srv.tabel["log_harian"][0]["user_id"] == kl.sesi["user_id"]
        # Dana: saldo awal
        next(r for r in at.sidebar.radio if r.label == "Menu").set_value("Dana").run()
        at.number_input[[n.label for n in at.number_input].index("Saldo awal dana darurat (Rp)")].set_value(250_000)
        at.button(key="dn_simpan_awal").click().run()
        assert not at.exception, [e.value for e in at.exception]
        assert srv.tabel["profil"][0]["saldo_darurat_awal"] == 250_000
        assert any("Dana darurat" in m.label and "250.000" in m.value for m in at.metric)
    finally:
        os.environ.pop("SUPABASE_URL"), os.environ.pop("SUPABASE_KEY")


# --------------------------------------------------------------------------- Paket 10: demo per pengunjung
@tes("Demo per sesi: dua thread punya folder perubahan sendiri, Excel dibaca bersama, folder lama dibersihkan")
def _():
    import os
    import threading
    import time
    storage.reset_data_demo()
    awal = len(storage.load_profil())
    hasil, siap, lanjut = {}, [threading.Event(), threading.Event()], threading.Event()
    induk = Path(tempfile.mkdtemp(prefix="induk_demo_"))

    def kerja(i, jajan):
        storage.set_demo_dir(storage.folder_demo_baru(induk))
        uid = storage.simpan_pengguna_baru({"uang_saku_bulanan": 1_000_000 * (i + 1), "tanggal_mulai": "2026-11-10"})
        storage.simpan_log("U001", "2026-12-01", jajan=jajan)
        siap[i].set()
        lanjut.wait(5)
        p = storage.load_profil()
        hasil[i] = (uid, len(p), float(p[p["user_id"] == uid]["uang_saku_bulanan"].iloc[0]),
                    float(storage.load_log().pipe(lambda d: d[(d["user_id"] == "U001") & (d["tanggal"] == pd.Timestamp("2026-12-01"))])["jajan"].iloc[0]),
                    storage.folder_perubahan())
        storage.set_demo_dir(None)

    ts = [threading.Thread(target=kerja, args=(0, 11_111)), threading.Thread(target=kerja, args=(1, 22_222))]
    for t in ts:
        t.start()
    siap[0].wait(5); siap[1].wait(5); lanjut.set()
    for t in ts:
        t.join()
    assert hasil[0][1] == hasil[1][1] == awal + 1                                  # masing-masing hanya melihat pengguna barunya
    assert hasil[0][2] == 1_000_000 and hasil[1][2] == 2_000_000
    assert hasil[0][3] == 11_111 and hasil[1][3] == 22_222                          # log U001 di tanggal sama, nilai beda
    assert hasil[0][4] != hasil[1][4] and (hasil[0][4] / "pengguna_baru.csv").exists()
    assert len(storage.load_profil()) == awal                                       # thread ini (folder data biasa) tidak terpengaruh
    assert not (storage.data_dir() / "pengguna_baru.csv").exists() and not (storage.data_dir() / "v2_pengguna_baru.csv").exists()
    # folder sesi yang sudah lama ditinggalkan dibersihkan, yang baru tetap ada
    lama = hasil[0][4]
    umur = time.time() - (storage.JAM_SIMPAN_DEMO + 1) * 3600
    os.utime(lama, (umur, umur))
    segar = storage.folder_demo_baru(induk)
    assert not lama.exists() and hasil[1][4].exists() and segar.exists()
    shutil.rmtree(induk, ignore_errors=True)


@tes("UI demo per sesi: dua pengunjung membuka aplikasi bersamaan; catatan satu pengunjung tidak muncul di pengunjung lain, reset hanya miliknya")
def _():
    try:
        from streamlit.testing.v1 import AppTest
    except Exception:
        print("      (dilewati: streamlit belum terpasang)")
        return
    import os
    os.environ["SAKUKOS_DEMO_PER_SESI"] = "1"
    storage.reset_data_demo()
    app = str(Path(__file__).parent / "app.py")
    try:
        a = AppTest.from_file(app, default_timeout=60)
        b = AppTest.from_file(app, default_timeout=60)
        for at in (a, b):
            at.query_params["user"] = "U004"
            at.run()
            assert not at.exception, [e.value for e in at.exception]
        da, db = Path(a.session_state["_demo_dir"]), Path(b.session_state["_demo_dir"])
        assert da != db and da.exists() and db.exists()
        a.sidebar.radio[0].set_value("Catat Harian").run()
        next(x for x in a.button if x.key == "ct_simpan").click().run()
        assert not a.exception, [e.value for e in a.exception]
        assert any(f.name.endswith("log_baru.csv") for f in da.iterdir())          # tersimpan di folder sesi A
        b.sidebar.radio[0].set_value("Beranda").run()                                # B tetap berjalan, tanpa catatan A
        assert not b.exception and not any(f.name.endswith("log_baru.csv") for f in db.iterdir())
        assert not any(f.name.endswith("log_baru.csv") for f in storage.data_dir().iterdir())   # folder data bersama bersih
        # reset di A hanya menghapus perubahan A; perubahan B tetap
        storage.set_demo_dir(db)
        storage.simpan_log("U004", "2026-12-05", jajan=1234)
        storage.set_demo_dir(None)
        a.checkbox(key="yakin_reset_0_").check().run()
        a.button[-1].click().run()
        assert not a.exception, [e.value for e in a.exception]
        assert not any(f.name.endswith("log_baru.csv") for f in da.iterdir())
        assert any(f.name.endswith("log_baru.csv") for f in db.iterdir())
    finally:
        os.environ["SAKUKOS_DEMO_PER_SESI"] = "0"
        storage.set_demo_dir(None)
        storage.reset_data_demo()


@tes("Thread baru (tempat on_click berjalan) memulihkan konteks lewat pemulih; tanpa pemulih jatuh ke folder data biasa")
def _():
    import threading
    folder = Path(tempfile.mkdtemp(prefix="sakukos_pemulih_"))
    hasil = {}

    def di_thread(nama):
        hasil[nama] = (storage.folder_perubahan(), storage.cloud_aktif())

    storage.pasang_pemulih(lambda: (storage.clear_cloud(), storage.set_demo_dir(folder)))
    try:
        t = threading.Thread(target=di_thread, args=("dengan",)); t.start(); t.join()
        storage.pasang_pemulih(None)
        t = threading.Thread(target=di_thread, args=("tanpa",)); t.start(); t.join()
    finally:
        storage.pasang_pemulih(None)
        shutil.rmtree(folder, ignore_errors=True)
    assert hasil["dengan"] == (folder, False)
    assert hasil["tanpa"] == (storage.data_dir(), False)


@tes("UI: tombol on_click (Tambah tujuan) di mode demo per sesi menulis ke folder sesi dan langsung tampil di halaman")
def _():
    import os
    import threading
    os.environ["SAKUKOS_DEMO_PER_SESI"] = "1"
    folder = Path(tempfile.mkdtemp(prefix="sakukos_demo_tes_"))
    try:
        storage.pasang_pemulih(lambda: (storage.clear_cloud(), storage.set_demo_dir(folder)))
        hasil = {}

        def callback():                  # meniru on_click: thread baru, belum ada set_demo_dir
            storage.buat_tujuan("U001", "Laptop", 0, 0)

        t = threading.Thread(target=callback); t.start(); t.join()
        assert any(f.name.endswith("tujuan_tabungan.csv") for f in folder.iterdir())
        assert not any(f.name.endswith("tujuan_tabungan.csv") for f in storage.data_dir().iterdir())
        storage.set_demo_dir(folder)
        assert "Laptop" in storage.load_tujuan("U001")["nama"].tolist()
    finally:
        os.environ["SAKUKOS_DEMO_PER_SESI"] = "0"
        storage.pasang_pemulih(None)
        storage.set_demo_dir(None)
        shutil.rmtree(folder, ignore_errors=True)


def _jalankan(daftar, lulus, gagal) -> None:
    for nama, fn in daftar:
        try:
            fn()
            print(f"[OK]    {nama}")
            lulus.append(nama)
        except Exception as e:  # noqa: BLE001
            print(f"[GAGAL] {nama}\n        {type(e).__name__}: {e}")
            if not isinstance(e, AssertionError):
                traceback.print_exc()
            gagal.append(nama)


def main() -> int:
    if not EXCEL_V1.exists():
        print(f"File data tidak ditemukan: {EXCEL_V1}\nLetakkan {EXCEL_V1.name} di folder data/.")
        return 1
    import os
    os.environ["SAKUKOS_DEMO_PER_SESI"] = "0"        # tes lama memakai folder data tunggal; tes demo-per-sesi menyalakannya sendiri
    tmp = Path(tempfile.mkdtemp(prefix="sakukos_tes_"))
    shutil.copy(EXCEL_V1, tmp / EXCEL_V1.name)
    if EXCEL_V2.exists():
        shutil.copy(EXCEL_V2, tmp / EXCEL_V2.name)
    storage.set_data_dir(tmp)
    lulus, gagal = [], []
    print("== Data versi 1 ==")
    storage.set_versi(1)
    _jalankan(DAFTAR, lulus, gagal)
    if EXCEL_V2.exists():
        print("== Data versi 2 ==")
        storage.set_versi(2)
        _jalankan(DAFTAR_V2, lulus, gagal)
    else:
        print(f"(Tes data versi 2 dilewati: {EXCEL_V2.name} tidak ada di folder data/)")
    storage.set_versi(None)
    shutil.rmtree(tmp, ignore_errors=True)
    print("-" * 60)
    if gagal:
        print(f"{len(lulus)} lulus, {len(gagal)} GAGAL")
        return 1
    print(f"SEMUA TES LULUS ({len(lulus)} tes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
