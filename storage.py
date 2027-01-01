"""
SakuKos - lapisan data.

Prinsip:
  * Excel asli TIDAK PERNAH diubah. Ada dua versi data:
      versi 1 = Data_Simulasi_Proyek_Akhir.xlsx     (data laporan kemajuan)
      versi 2 = Data_Simulasi_Proyek_Akhir_v2.xlsx  (menambah belanja bahan masak dan jajan)
    Versi dipilih lewat variabel lingkungan SAKUKOS_VERSI (1 atau 2). Kalau tidak diisi: versi 2 bila file-nya ada,
    kalau tidak versi 1.
  * Semua perubahan disimpan di file CSV terpisah di folder data/ (lapisan perubahan).
    Versi 1 memakai nama berkas biasa (pengguna_baru.csv, dst.), versi 2 diawali "v2_" supaya tidak bercampur.
  * Saat program jalan: baca data asli -> timpa dengan lapisan perubahan -> hasilnya dipakai.
  * reset_data_demo() menghapus lapisan perubahan versi yang aktif sehingga data kembali ke kondisi awal.

Modul ini tidak bergantung pada Streamlit, jadi bisa dites langsung.
"""
from __future__ import annotations

import os
import threading
import random
import tempfile
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import pandas as pd

# --------------------------------------------------------------------------- konfigurasi
VERSI = {
    1: {"excel": "Data_Simulasi_Proyek_Akhir.xlsx", "awalan": "", "nama": "versi 1 (data laporan)"},
    2: {"excel": "Data_Simulasi_Proyek_Akhir_v2.xlsx", "awalan": "v2_", "nama": "versi 2 (masak dan jajan)"},
}
SHEET = {
    "profil": "Profil Pengguna",
    "log": "Pengeluaran Harian",
    "pos": "Pos Fleksibel",
    "harga": "Harga Default",
}
FILE = {
    "pengguna_baru": "pengguna_baru.csv",
    "perubahan_profil": "perubahan_profil.csv",
    "log_baru": "log_baru.csv",
    "anggaran": "anggaran_fleksibel.csv",
    "riwayat_dana": "riwayat_dana.csv",
    "saldo_awal": "saldo_awal_demo.csv",  # bagian data demo, TIDAK ikut dihapus saat reset
    "pos_pilihan": "pos_pilihan.csv",
    "tujuan": "tujuan_tabungan.csv",
    "riwayat_tujuan": "riwayat_tujuan.csv",
}
# file yang dihapus saat reset (lapisan perubahan)
FILE_PERUBAHAN = ("pengguna_baru", "perubahan_profil", "log_baru", "anggaran", "riwayat_dana",
                  "pos_pilihan", "tujuan", "riwayat_tujuan")

KOLOM_PROFIL = [
    "user_id", "uang_saku_bulanan", "tanggal_mulai", "kos_status", "kos_nominal",
    "listrik_status", "listrik_nominal", "listrik_frekuensi_hari", "laundry_status",
    "laundry_nominal", "laundry_frekuensi_hari", "makan_per_hari", "makan_mode",
    "harga_makan_default", "transport_tipe", "transport_nominal", "transport_frekuensi_hari",
    "wifi_kosan", "internet_nominal", "internet_frekuensi_hari", "merokok",
    "batang_per_hari", "harga_per_bungkus", "batas_rokok_harian", "belanja_masak_mingguan",
]
KOLOM_LOG = ["user_id", "tanggal", "makan", "jajan", "tugas_fotokopi", "hiburan", "rokok", "lainnya", "total_harian"]
KOMPONEN_LOG = ["makan", "jajan", "tugas_fotokopi", "hiburan", "rokok", "lainnya"]
KOLOM_ANGGARAN = ["user_id", "fotokopi_mingguan", "hiburan_mingguan"]
KOLOM_RIWAYAT = ["waktu", "user_id", "jenis", "akun", "jumlah", "alasan", "catatan"]
KOLOM_POS_PILIHAN = ["user_id", "pos_id", "nama_pos", "kategori", "biaya", "prioritas"]
KOLOM_TUJUAN = ["tujuan_id", "user_id", "nama", "target", "persen", "status", "dibuat"]
KOLOM_RIWAYAT_TUJUAN = ["waktu", "user_id", "tujuan_id", "jenis", "jumlah", "catatan"]
PENANDA_KOSONG = "__kosong__"      # baris penanda: pengguna sudah menyimpan pilihan pos, isinya kosong
KOLOM_SALDO_AWAL = ["user_id", "saldo_darurat", "saldo_tabungan"]

KOLOM_INT = {
    "makan_per_hari", "batang_per_hari", "listrik_frekuensi_hari",
    "laundry_frekuensi_hari", "transport_frekuensi_hari", "internet_frekuensi_hari",
}
KOLOM_ANGKA = {
    "uang_saku_bulanan", "kos_nominal", "listrik_nominal", "laundry_nominal",
    "harga_makan_default", "transport_nominal", "internet_nominal",
    "harga_per_bungkus", "batas_rokok_harian", "belanja_masak_mingguan",
} | KOLOM_INT

DEFAULT_PROFIL = {
    "uang_saku_bulanan": 0, "kos_status": "dibayarin_ortu", "kos_nominal": 0,
    "listrik_status": "termasuk_kos", "listrik_nominal": 0, "listrik_frekuensi_hari": 7,
    "laundry_status": "termasuk_kos", "laundry_nominal": 0, "laundry_frekuensi_hari": 4,
    "makan_per_hari": 3, "makan_mode": "beli", "harga_makan_default": 15000,
    "transport_tipe": "umum", "transport_nominal": 10000, "transport_frekuensi_hari": 1,
    "wifi_kosan": "ya", "internet_nominal": 0, "internet_frekuensi_hari": 30,
    "merokok": "tidak", "batang_per_hari": 0, "harga_per_bungkus": 0, "batas_rokok_harian": 0,
    "belanja_masak_mingguan": 0,
}
DEFAULT_ANGGARAN = {"fotokopi_mingguan": 40_000, "hiburan_mingguan": 100_000}

_DATA_DIR = Path(__file__).resolve().parent / "data"


# --------------------------------------------------------------------------- lokasi data
def set_data_dir(path) -> None:
    """Ganti folder data (dipakai untuk pengujian)."""
    global _DATA_DIR
    _DATA_DIR = Path(path)


def data_dir() -> Path:
    return _DATA_DIR


# Folder perubahan demo (CSV) bisa dipisah per sesi browser, supaya pengunjung aplikasi yang di-hosting
# tidak melihat/menghapus data demo satu sama lain. File Excel asli tetap dibaca dari data_dir() (dipakai bersama).
_demo = threading.local()

# Streamlit menjalankan fungsi on_click SEBELUM badan skrip, di thread baru yang belum punya konteks (folder demo /
# klien akun). Tanpa pemulihan, aksi tombol (mis. "Tambah tujuan") tertulis ke tempat yang salah. Karena itu aplikasi
# mendaftarkan fungsi pemulih; fungsi ini dipanggil otomatis kalau thread belum disiapkan.
_konteks = threading.local()
_pemulih = None


def pasang_pemulih(fungsi) -> None:
    global _pemulih
    _pemulih = fungsi


def _pastikan_konteks() -> None:
    if getattr(_konteks, "siap", False):
        return
    _konteks.siap = True          # cegah rekursi: pemulih sendiri memanggil set_demo_dir/set_cloud
    if _pemulih is not None:
        _pemulih()


def set_demo_dir(path) -> None:
    """Pakai folder khusus untuk perubahan demo di thread (sesi) ini. None = folder data biasa."""
    _konteks.siap = True
    _demo.dir = Path(path) if path else None


def folder_perubahan() -> Path:
    _pastikan_konteks()
    return getattr(_demo, "dir", None) or _DATA_DIR


def folder_demo_baru(induk=None) -> Path:
    """Buat folder sementara baru untuk satu sesi; sekalian buang folder sesi lama yang sudah ditinggalkan."""
    import shutil
    import time
    akar = Path(induk or tempfile.gettempdir())
    for d in akar.glob("sakukos_demo_*"):
        try:
            if time.time() - d.stat().st_mtime > JAM_SIMPAN_DEMO * 3600:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass
    return Path(tempfile.mkdtemp(prefix="sakukos_demo_", dir=akar))


JAM_SIMPAN_DEMO = 12


_versi_pilihan: int | None = None   # None = otomatis (lihat versi_aktif)


def set_versi(n: int | None) -> None:
    """Pilih versi data (1 atau 2). None = kembali ke otomatis."""
    global _versi_pilihan
    if n is not None and n not in VERSI:
        raise ValueError(f"Versi data harus 1 atau 2, bukan {n}.")
    _versi_pilihan = n


def versi_aktif() -> int:
    """Urutan: pilihan lewat set_versi -> variabel lingkungan SAKUKOS_VERSI -> versi 2 bila file-nya ada -> versi 1."""
    if _versi_pilihan is not None:
        return _versi_pilihan
    env = os.environ.get("SAKUKOS_VERSI", "").strip()
    if env in ("1", "2"):
        return int(env)
    return 2 if (_DATA_DIR / VERSI[2]["excel"]).exists() else 1


def nama_versi() -> str:
    return VERSI[versi_aktif()]["nama"]


def nama_excel() -> str:
    return VERSI[versi_aktif()]["excel"]


def path_excel() -> Path:
    return _DATA_DIR / nama_excel()


def _path(key: str) -> Path:
    return folder_perubahan() / (VERSI[versi_aktif()]["awalan"] + FILE[key])


def versi_data() -> tuple:
    """Penanda perubahan data (versi data + waktu ubah file). Dipakai untuk menyegarkan cache di aplikasi."""
    def mt(p: Path) -> float:
        try:
            return p.stat().st_mtime
        except OSError:
            return 0.0
    return (versi_aktif(), str(folder_perubahan())) + tuple(mt(path_excel()) if k == "excel" else mt(_path(k)) for k in ["excel", *FILE])


# --------------------------------------------------------------------------- baca Excel asli
@lru_cache(maxsize=16)
def _baca_sheet(path: str, mtime: float, sheet: str) -> pd.DataFrame:
    return pd.read_excel(path, sheet_name=sheet)


def _excel(kunci: str) -> pd.DataFrame:
    p = path_excel()
    if not p.exists():
        raise FileNotFoundError(
            f"File data tidak ditemukan: {p}\n"
            f"Letakkan {nama_excel()} di dalam folder 'data' (di samping app.py)."
        )
    return _baca_sheet(str(p), p.stat().st_mtime, SHEET[kunci]).copy()



# --------------------------------------------------------------------------- mode cloud (Supabase)
# Akun pribadi menyimpan datanya di database Supabase, bukan di file CSV. Semua fungsi di bawah
# tetap sama; hanya dua pintu baca/tulis (_baca_csv, _tulis_csv, _tambah) yang dialihkan.
# Klien disimpan per-thread: setiap sesi browser punya thread sendiri, jadi akun tidak tercampur.
_cloud = threading.local()

# kunci penyimpanan -> (tabel, kolom yang disimpan, kolom kunci utama selain user_id; None = hanya-tambah)
CLOUD_TABEL = {
    "perubahan_profil": ("profil", KOLOM_PROFIL, []),
    "log_baru": ("log_harian", [k for k in KOLOM_LOG if k != "total_harian"], ["tanggal"]),
    "anggaran": ("anggaran_fleksibel", KOLOM_ANGGARAN, []),
    "riwayat_dana": ("riwayat_dana", KOLOM_RIWAYAT, None),
    "pos_pilihan": ("pos_pilihan", KOLOM_POS_PILIHAN, ["pos_id"]),
    "tujuan": ("tujuan", KOLOM_TUJUAN, ["tujuan_id"]),
    "riwayat_tujuan": ("riwayat_tujuan", KOLOM_RIWAYAT_TUJUAN, None),
}
_KOLOM_BULAT = KOLOM_INT | {"prioritas"}          # kolom bertipe integer di database
ZONA_LOKAL = "Asia/Jakarta"


def set_cloud(klien) -> None:
    """Aktifkan mode cloud untuk sesi (thread) ini. Dipanggil di awal setiap eksekusi skrip."""
    _konteks.siap = True
    _cloud.klien = klien
    _cloud.memo = {}


def clear_cloud() -> None:
    _konteks.siap = True
    _cloud.klien = None
    _cloud.memo = {}


def cloud_aktif() -> bool:
    _pastikan_konteks()
    return getattr(_cloud, "klien", None) is not None


def label_pengguna(user_id: str, singkat: bool = False) -> str:
    """Nama yang ditampilkan: ID demo apa adanya, atau email akun (singkat = bagian sebelum @)."""
    if cloud_aktif():
        email = (_cloud.klien.sesi or {}).get("email") or "akun saya"
        return email.split("@")[0] if singkat else email
    return user_id


def _nilai_json(kolom: str, v):
    """Ubah nilai pandas/numpy menjadi nilai yang aman dikirim sebagai JSON ke database."""
    if v is None or (isinstance(v, float) and v != v) or v is pd.NaT:
        return None
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d")
    if hasattr(v, "item"):
        v = v.item()
    if kolom in _KOLOM_BULAT:
        return int(round(float(v)))
    if isinstance(v, float):
        return float(v)
    return v


def _cloud_baca(kunci: str, kolom: list[str]) -> pd.DataFrame:
    tabel = CLOUD_TABEL[kunci][0]
    memo = _cloud.memo
    if tabel not in memo:
        memo[tabel] = _cloud.klien.pilih(tabel)
    df = pd.DataFrame(memo[tabel])
    for k in kolom:
        if k not in df.columns:
            df[k] = None
    if "waktu" in kolom and len(df):             # database menyimpan UTC; tampilkan waktu setempat
        df["waktu"] = (pd.to_datetime(df["waktu"], utc=True, format="ISO8601").dt.tz_convert(ZONA_LOKAL)
                       .dt.strftime("%Y-%m-%d %H:%M:%S"))
    return df[kolom].copy()


def _cloud_sama(a, b) -> bool:
    try:
        return abs(float(a) - float(b)) < 1e-9
    except (TypeError, ValueError):
        return str(a) == str(b)


def _cloud_tulis(df: pd.DataFrame, kunci: str) -> None:
    """Samakan baris milik akun ini di database dengan isi df: tambah/ubah yang beda, hapus yang tidak ada lagi."""
    tabel, kolom, kunci_kolom = CLOUD_TABEL[kunci]
    if kunci_kolom is None:
        raise RuntimeError(f"Tabel {tabel} hanya-tambah; pakai _tambah().")
    kk = ["user_id", *kunci_kolom]
    klien = _cloud.klien
    ada = {tuple(str(r[k]) for k in kk): r for r in klien.pilih(tabel)}
    baru, dipakai = [], set()
    for _, r in df.iterrows():
        baris = {k: _nilai_json(k, r[k]) for k in kolom if k in df.columns}
        if kunci == "log_baru":
            baris["tanggal"] = pd.Timestamp(baris["tanggal"]).strftime("%Y-%m-%d")
        kunci_baris = tuple(str(baris[k]) for k in kk)
        dipakai.add(kunci_baris)
        lama = ada.get(kunci_baris)
        if lama is None or not all(_cloud_sama(lama.get(k), v) for k, v in baris.items() if k != "dibuat"):
            baru.append(baris)
    if baru:
        klien.upsert(tabel, baru, ",".join(kk))
    for kb, r in ada.items():
        if kb not in dipakai:
            klien.hapus(tabel, **{k: r[k] for k in kk})
    _cloud.memo.pop(tabel, None)


def _tambah(kunci: str, baris: pd.DataFrame, kolom: list[str]) -> None:
    """Tambahkan baris ke catatan hanya-tambah (riwayat). Lokal: ke file CSV; cloud: INSERT ke tabel."""
    if cloud_aktif():
        tabel = CLOUD_TABEL[kunci][0]
        data = [{k: _nilai_json(k, r[k]) for k in kolom if k != "waktu"}      # waktu diisi database (now())
                for _, r in baris.iterrows()]
        _cloud.klien.sisip(tabel, data)
        _cloud.memo.pop(tabel, None)
        return
    lama = _baca_csv(kunci, kolom)
    _tulis_csv(_gabung([lama, baris]) if len(lama) else baris, kunci)


def pastikan_profil() -> None:
    """Cloud: buat baris profil awal untuk akun yang baru pertama kali masuk."""
    if not _cloud.klien.pilih("profil"):
        _cloud.klien.sisip("profil", {"tanggal_mulai": datetime.now().strftime("%Y-%m-%d")})
    _cloud.memo.pop("profil", None)


def simpan_saldo_awal(user_id: str, darurat: float, tabungan: float) -> None:
    """Cloud: saldo yang sudah dimiliki sebelum memakai SakuKos (tidak mengubah dana harian)."""
    if not cloud_aktif():
        raise ValueError("Saldo awal hanya bisa diatur di akun pribadi.")
    if darurat < 0 or tabungan < 0:
        raise ValueError("Saldo awal tidak boleh negatif.")
    _cloud.klien.upsert("profil", [{"user_id": user_id, "saldo_darurat_awal": float(darurat),
                                    "saldo_tabungan_awal": float(tabungan)}], "user_id")
    _cloud.memo.pop("profil", None)


def saldo_awal_cloud() -> tuple[float, float]:
    _cloud_baca("perubahan_profil", KOLOM_PROFIL)                       # mengisi memo['profil']
    baris = _cloud.memo["profil"]
    if not baris:
        return 0.0, 0.0
    return float(baris[0].get("saldo_darurat_awal") or 0), float(baris[0].get("saldo_tabungan_awal") or 0)


# --------------------------------------------------------------------------- baca / tulis CSV
def _baca_csv(kunci: str, kolom: list[str]) -> pd.DataFrame:
    if cloud_aktif() and kunci in CLOUD_TABEL:
        return _cloud_baca(kunci, kolom)
    p = _path(kunci)
    if not p.exists() or p.stat().st_size == 0:
        return pd.DataFrame(columns=kolom)
    df = pd.read_csv(p)
    for k in kolom:
        if k not in df.columns:
            df[k] = None
    return df[kolom]


def _tulis_csv(df: pd.DataFrame, kunci: str) -> None:
    """Tulis atomik: tulis ke file sementara lalu ganti, supaya file tidak rusak kalau terhenti."""
    if cloud_aktif() and kunci in CLOUD_TABEL:
        _cloud_tulis(df, kunci)
        return
    folder = folder_perubahan()
    folder.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, suffix=".tmp")
    os.close(fd)
    try:
        df.to_csv(tmp, index=False)
        os.replace(tmp, _path(kunci))
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _tgl_teks(nilai) -> str:
    return pd.Timestamp(nilai).strftime("%Y-%m-%d")


# --------------------------------------------------------------------------- normalisasi tipe
def _norm_profil(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for k in KOLOM_PROFIL:                       # data lama belum punya kolom baru -> pakai nilai awal
        if k not in df.columns:
            df[k] = DEFAULT_PROFIL.get(k, "")
    df["tanggal_mulai"] = pd.to_datetime(df["tanggal_mulai"]).dt.normalize()
    for k in KOLOM_ANGKA:
        df[k] = pd.to_numeric(df[k], errors="coerce").fillna(0)
        df[k] = df[k].astype(int) if k in KOLOM_INT else df[k].astype(float)
    for k in KOLOM_PROFIL:
        if k not in KOLOM_ANGKA and k != "tanggal_mulai":
            df[k] = df[k].fillna("").astype(str)
    return df[KOLOM_PROFIL]


def _norm_log(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for k in KOMPONEN_LOG:                       # data lama belum punya kolom jajan -> dianggap 0
        if k not in df.columns:
            df[k] = 0.0
    df["user_id"] = df["user_id"].astype(str)
    df["tanggal"] = pd.to_datetime(df["tanggal"]).dt.normalize()
    for k in KOMPONEN_LOG:
        df[k] = pd.to_numeric(df[k], errors="coerce").fillna(0).astype(float)
    df["total_harian"] = df[KOMPONEN_LOG].sum(axis=1)
    df = df.drop_duplicates(["user_id", "tanggal"], keep="last")
    return df.sort_values(["user_id", "tanggal"]).reset_index(drop=True)[KOLOM_LOG]


def _gabung(bagian: list[pd.DataFrame]) -> pd.DataFrame:
    bagian = [b for b in bagian if len(b)]
    return pd.concat(bagian, ignore_index=True) if len(bagian) > 1 else bagian[0].copy()


# --------------------------------------------------------------------------- muat data
def load_profil() -> pd.DataFrame:
    """Profil = Excel asli + pengguna baru, lalu ditimpa perubahan profil (yang terbaru menang).
    Di mode cloud: hanya profil milik akun yang sedang masuk (dari database)."""
    if cloud_aktif():
        return _norm_profil(_baca_csv("perubahan_profil", KOLOM_PROFIL)).reset_index(drop=True)
    df = _norm_profil(_excel("profil"))
    baru = _baca_csv("pengguna_baru", KOLOM_PROFIL)
    if len(baru):
        df = _gabung([df, _norm_profil(baru)])
    ubah = _baca_csv("perubahan_profil", KOLOM_PROFIL)
    if len(ubah):
        ubah = _norm_profil(ubah).drop_duplicates("user_id", keep="last")
        df = _gabung([df[~df["user_id"].isin(ubah["user_id"])], ubah])
    return df.sort_values("user_id").reset_index(drop=True)


def load_log() -> pd.DataFrame:
    """Log = Excel asli + log baru. Kalau (user, tanggal) sama, yang terbaru menang."""
    df = pd.DataFrame(columns=KOLOM_LOG) if cloud_aktif() else _excel("log")
    for k in KOLOM_LOG:                          # Excel versi 1 belum punya kolom jajan
        if k not in df.columns:
            df[k] = 0.0
    baru = _baca_csv("log_baru", KOLOM_LOG)
    if len(baru):
        df = _gabung([df[KOLOM_LOG], baru])
    return _norm_log(df)


def load_pos() -> pd.DataFrame:
    df = _excel("pos")
    df["biaya"] = pd.to_numeric(df["biaya"]).astype(float)
    df["prioritas"] = pd.to_numeric(df["prioritas"]).astype(float)
    return df


def load_harga() -> pd.DataFrame:
    return _excel("harga")


# --------------------------------------------------------------------------- validasi
def validasi_profil(data: dict) -> None:
    """Tolak isian yang akan merusak perhitungan (misal N hari = 0)."""
    for k, v in data.items():
        if k.endswith("_frekuensi_hari") and float(v) <= 0:
            raise ValueError(f"{k} harus lebih dari 0 (jumlah hari satu siklus bayar).")
        if k in KOLOM_ANGKA and float(v) < 0:
            raise ValueError(f"{k} tidak boleh negatif.")


def _id_ada(user_id: str) -> bool:
    return user_id in set(load_profil()["user_id"])


# --------------------------------------------------------------------------- simpan profil
def simpan_pengguna_baru(data: dict) -> str:
    """Tambah pengguna baru. Mengembalikan ID baru (U076, U077, dst.)."""
    if cloud_aktif():
        raise ValueError("Akun pribadi dibuat lewat menu Akun (daftar), bukan lewat Daftar Pengguna Baru.")
    isi = {k: v for k, v in data.items() if k in KOLOM_PROFIL and k != "user_id"}
    validasi_profil(isi)
    if "tanggal_mulai" not in isi:
        raise ValueError("tanggal_mulai wajib diisi.")
    profil = load_profil()
    nomor = int(profil["user_id"].str[1:].astype(int).max()) + 1 if len(profil) else 1
    uid = f"U{nomor:03d}"
    baris = {**DEFAULT_PROFIL, **isi, "user_id": uid}
    baris["tanggal_mulai"] = _tgl_teks(baris["tanggal_mulai"])
    lama = _baca_csv("pengguna_baru", KOLOM_PROFIL)
    baru = pd.DataFrame([baris])[KOLOM_PROFIL]
    _tulis_csv(_gabung([lama, baru]) if len(lama) else baru, "pengguna_baru")
    return uid


def simpan_perubahan_profil(user_id: str, data: dict) -> None:
    """Ubah profil pengguna mana pun (asli maupun baru). Disimpan sebagai baris penuh (upsert)."""
    profil = load_profil()
    baris = profil[profil["user_id"] == user_id]
    if baris.empty:
        raise ValueError(f"Pengguna {user_id} tidak ditemukan.")
    isi = {k: v for k, v in data.items() if k in KOLOM_PROFIL and k != "user_id"}
    validasi_profil(isi)
    gabung = {**baris.iloc[0].to_dict(), **isi}
    gabung["tanggal_mulai"] = _tgl_teks(gabung["tanggal_mulai"])
    lama = _baca_csv("perubahan_profil", KOLOM_PROFIL)
    lama = lama[lama["user_id"] != user_id]
    baru = pd.DataFrame([gabung])[KOLOM_PROFIL]
    _tulis_csv(_gabung([lama, baru]) if len(lama) else baru, "perubahan_profil")


# --------------------------------------------------------------------------- simpan log
def simpan_log(user_id: str, tanggal, **jumlah) -> None:
    """Catat pengeluaran harian. Kalau tanggal itu sudah ada, isinya diganti (koreksi)."""
    if not _id_ada(user_id):
        raise ValueError(f"Pengguna {user_id} tidak ditemukan.")
    baris = {k: float(jumlah.get(k, 0) or 0) for k in KOMPONEN_LOG}
    if any(v < 0 for v in baris.values()):
        raise ValueError("Pengeluaran tidak boleh negatif.")
    baris.update(user_id=user_id, tanggal=_tgl_teks(tanggal), total_harian=sum(baris.values()))
    lama = _baca_csv("log_baru", KOLOM_LOG)
    if len(lama):
        sama = (lama["user_id"] == user_id) & (pd.to_datetime(lama["tanggal"]) == pd.Timestamp(tanggal))
        lama = lama[~sama]
    baru = pd.DataFrame([baris])[KOLOM_LOG]
    _tulis_csv(_gabung([lama, baru]) if len(lama) else baru, "log_baru")


# --------------------------------------------------------------------------- anggaran fleksibel
def load_anggaran(user_id: str) -> dict:
    """Anggaran mingguan fotokopi dan hiburan. Kalau belum diatur, pakai nilai awal."""
    df = _baca_csv("anggaran", KOLOM_ANGGARAN)
    df = df[df["user_id"] == user_id]
    if df.empty:
        return dict(DEFAULT_ANGGARAN)
    r = df.iloc[-1]
    return {k: float(r[k]) for k in DEFAULT_ANGGARAN}


def simpan_anggaran(user_id: str, fotokopi_mingguan: float, hiburan_mingguan: float) -> None:
    if fotokopi_mingguan < 0 or hiburan_mingguan < 0:
        raise ValueError("Anggaran tidak boleh negatif.")
    if not _id_ada(user_id):
        raise ValueError(f"Pengguna {user_id} tidak ditemukan.")
    lama = _baca_csv("anggaran", KOLOM_ANGGARAN)
    lama = lama[lama["user_id"] != user_id]
    baru = pd.DataFrame([{"user_id": user_id, "fotokopi_mingguan": float(fotokopi_mingguan),
                          "hiburan_mingguan": float(hiburan_mingguan)}])
    _tulis_csv(_gabung([lama, baru]) if len(lama) else baru, "anggaran")


# --------------------------------------------------------------------------- dana darurat dan tabungan
def _saldo_awal() -> pd.DataFrame:
    """Saldo awal demo: sekitar 20 pengguna contoh punya saldo, sisanya Rp0. Dibuat sekali (seed 42).
    Di mode cloud: saldo awal yang diisi akun itu sendiri (kolom profil)."""
    if cloud_aktif():
        d, t = saldo_awal_cloud()
        uid = _cloud.klien.sesi["user_id"]
        return pd.DataFrame([{"user_id": uid, "saldo_darurat": d, "saldo_tabungan": t}], columns=KOLOM_SALDO_AWAL)
    p = _path("saldo_awal")
    if not p.exists():
        ids = sorted(_norm_profil(_excel("profil"))["user_id"])
        rng = random.Random(42)
        terpilih = sorted(rng.sample(ids, 20))
        baris = [{"user_id": u,
                  "saldo_darurat": rng.randrange(100_000, 500_001, 50_000),
                  "saldo_tabungan": rng.randrange(0, 500_001, 50_000)} for u in terpilih]
        _tulis_csv(pd.DataFrame(baris, columns=KOLOM_SALDO_AWAL), "saldo_awal")
    return _baca_csv("saldo_awal", KOLOM_SALDO_AWAL)


def load_riwayat_dana(user_id: str | None = None) -> pd.DataFrame:
    df = _baca_csv("riwayat_dana", KOLOM_RIWAYAT)
    if user_id is not None:
        df = df[df["user_id"] == user_id]
    df = df.copy()
    df["jumlah"] = pd.to_numeric(df["jumlah"], errors="coerce").fillna(0.0)
    return df.sort_values("waktu", ascending=False).reset_index(drop=True)


def saldo(user_id: str) -> dict:
    """Saldo = saldo awal demo + total setor - total tarik, per akun."""
    awal = _saldo_awal()
    awal = awal[awal["user_id"] == user_id]
    hasil = {"darurat": 0.0, "tabungan": 0.0}
    if not awal.empty:
        hasil["darurat"] = float(awal.iloc[0]["saldo_darurat"])
        hasil["tabungan"] = float(awal.iloc[0]["saldo_tabungan"])
    for _, r in load_riwayat_dana(user_id).iterrows():
        tanda = 1 if r["jenis"] == "setor" else -1
        hasil[r["akun"]] += tanda * float(r["jumlah"])
    return hasil


def catat_dana(user_id: str, jenis: str, akun: str, jumlah: float, alasan: str = "", catatan: str = "",
               _dari_tujuan: bool = False) -> None:
    """Catat setor, tarik, atau keluar (uang dipakai di luar aplikasi, tidak masuk dana harian).
    Tarik/keluar tidak boleh melebihi saldo. Untuk tabungan, yang bisa diambil hanya tabungan umum
    (uang di tujuan tabungan dilindungi, diambil lewat tujuannya)."""
    if jenis not in ("setor", "tarik", "keluar"):
        raise ValueError("jenis harus 'setor', 'tarik', atau 'keluar'.")
    if akun not in ("darurat", "tabungan"):
        raise ValueError("akun harus 'darurat' atau 'tabungan'.")
    if jumlah <= 0:
        raise ValueError("Jumlah harus lebih dari 0.")
    if not _id_ada(user_id):
        raise ValueError(f"Pengguna {user_id} tidak ditemukan.")
    if jenis in ("tarik", "keluar"):
        if jumlah > saldo(user_id)[akun] + 1e-6:
            raise ValueError("Jumlah tarik melebihi saldo.")
        if akun == "tabungan" and not _dari_tujuan and jumlah > tabungan_umum(user_id) + 1e-6:
            raise ValueError("Jumlah melebihi tabungan umum. Sisanya ada di tujuan tabungan dan diambil lewat tujuannya.")
    baru = pd.DataFrame([{
        "waktu": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "user_id": user_id, "jenis": jenis,
        "akun": akun, "jumlah": float(jumlah), "alasan": alasan, "catatan": catatan,
    }])[KOLOM_RIWAYAT]
    _tambah("riwayat_dana", baru, KOLOM_RIWAYAT)


def penyesuaian_dana_variabel(user_id: str) -> float:
    """
    Pengaruh riwayat dana terhadap dana variabel:
      tarik  -> uang pindah ke dana variabel (+)
      setor  -> uang keluar dari dana variabel ke darurat/tabungan (-)
    """
    r = load_riwayat_dana(user_id)
    if r.empty:
        return 0.0
    tarik = r.loc[r["jenis"] == "tarik", "jumlah"].sum()
    setor = r.loc[r["jenis"] == "setor", "jumlah"].sum()
    return float(tarik - setor)


# --------------------------------------------------------------------------- pos fleksibel pilihan pengguna
def load_pos_pilihan(user_id: str) -> pd.DataFrame | None:
    """Pos yang sudah disimpan pengguna. None = belum pernah menyimpan (maka rekomendasi greedy dipakai)."""
    df = _baca_csv("pos_pilihan", KOLOM_POS_PILIHAN)
    df = df[df["user_id"] == user_id]
    if df.empty:
        return None
    df = df[df["pos_id"] != PENANDA_KOSONG].copy()
    df["biaya"] = pd.to_numeric(df["biaya"]).astype(float)
    df["prioritas"] = pd.to_numeric(df["prioritas"]).astype(float)
    return df.reset_index(drop=True)[KOLOM_POS_PILIHAN]


def simpan_pos_pilihan(user_id: str, daftar: list[dict]) -> None:
    """Simpan pos yang dicentang (menggantikan pilihan lama pengguna). Daftar boleh kosong. Biaya = Rp per periode."""
    if not _id_ada(user_id):
        raise ValueError(f"Pengguna {user_id} tidak ditemukan.")
    baris, dipakai = [], set()
    for x in daftar:
        nama = str(x.get("nama_pos", "")).strip()
        biaya, prio = float(x.get("biaya", 0)), float(x.get("prioritas", 0))
        pid = str(x.get("pos_id", "")).strip()
        if not nama:
            raise ValueError("Nama pos tidak boleh kosong.")
        if biaya <= 0:
            raise ValueError(f"Biaya pos '{nama}' harus lebih dari 0.")
        if not 1 <= prio <= 10:
            raise ValueError(f"Prioritas pos '{nama}' harus antara 1 dan 10.")
        if not pid or pid in dipakai or pid == PENANDA_KOSONG:
            raise ValueError(f"ID pos '{nama}' tidak valid atau ganda.")
        dipakai.add(pid)
        baris.append({"user_id": user_id, "pos_id": pid, "nama_pos": nama, "kategori": x.get("kategori", "kustom"),
                      "biaya": biaya, "prioritas": prio})
    if not baris:
        baris = [{"user_id": user_id, "pos_id": PENANDA_KOSONG, "nama_pos": "", "kategori": "", "biaya": 0, "prioritas": 0}]
    lama = _baca_csv("pos_pilihan", KOLOM_POS_PILIHAN)
    lama = lama[lama["user_id"] != user_id]
    baru = pd.DataFrame(baris)[KOLOM_POS_PILIHAN]
    _tulis_csv(_gabung([lama, baru]) if len(lama) else baru, "pos_pilihan")


def pos_total(user_id: str) -> float:
    df = load_pos_pilihan(user_id)
    return 0.0 if df is None or df.empty else float(df["biaya"].sum())


def anggaran_efektif(user_id: str) -> dict:
    """Anggaran fleksibel + total biaya pos pilihan (kunci 'pos_total'). Dipakai untuk semua perhitungan."""
    a = load_anggaran(user_id)
    a["pos_total"] = pos_total(user_id)
    return a


# --------------------------------------------------------------------------- tujuan tabungan
def _tujuan_semua() -> pd.DataFrame:
    df = _baca_csv("tujuan", KOLOM_TUJUAN)
    df = df.copy()
    df["target"] = pd.to_numeric(df["target"], errors="coerce").fillna(0.0)
    df["persen"] = pd.to_numeric(df["persen"], errors="coerce").fillna(0.0)
    return df


def _riwayat_tujuan_semua() -> pd.DataFrame:
    df = _baca_csv("riwayat_tujuan", KOLOM_RIWAYAT_TUJUAN).copy()
    df["jumlah"] = pd.to_numeric(df["jumlah"], errors="coerce").fillna(0.0)
    return df


def load_riwayat_tujuan(user_id: str, tujuan_id: str | None = None) -> pd.DataFrame:
    df = _riwayat_tujuan_semua()
    df = df[df["user_id"] == user_id]
    if tujuan_id is not None:
        df = df[df["tujuan_id"] == tujuan_id]
    return df.sort_values("waktu", ascending=False).reset_index(drop=True)


def saldo_tujuan(tujuan_id: str) -> float:
    """Saldo tujuan = total masuk - total keluar."""
    r = _riwayat_tujuan_semua()
    r = r[r["tujuan_id"] == tujuan_id]
    return float(r.loc[r["jenis"] == "masuk", "jumlah"].sum() - r.loc[r["jenis"] == "keluar", "jumlah"].sum())


def load_tujuan(user_id: str, status: tuple = ("aktif",)) -> pd.DataFrame:
    """Tujuan tabungan pengguna (default hanya yang aktif), dengan kolom saldo."""
    df = _tujuan_semua()
    df = df[(df["user_id"] == user_id) & (df["status"].isin(status))].copy()
    df["saldo"] = [saldo_tujuan(t) for t in df["tujuan_id"]]
    return df.reset_index(drop=True)


def total_di_tujuan(user_id: str) -> float:
    d = load_tujuan(user_id)
    return float(d["saldo"].sum()) if len(d) else 0.0


def tabungan_umum(user_id: str) -> float:
    """Tabungan yang belum masuk tujuan mana pun = total tabungan - total saldo tujuan aktif."""
    return saldo(user_id)["tabungan"] - total_di_tujuan(user_id)


def _catat_tujuan(user_id: str, tujuan_id: str, jenis: str, jumlah: float, catatan: str = "") -> None:
    baru = pd.DataFrame([{"waktu": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "user_id": user_id,
                          "tujuan_id": tujuan_id, "jenis": jenis, "jumlah": float(jumlah), "catatan": catatan}])[KOLOM_RIWAYAT_TUJUAN]
    _tambah("riwayat_tujuan", baru, KOLOM_RIWAYAT_TUJUAN)


def _cek_persen(user_id: str, persen: float, kecuali: str | None = None) -> None:
    if persen < 0 or persen > 100:
        raise ValueError("Persen harus antara 0 dan 100.")
    d = load_tujuan(user_id)
    lain = float(d.loc[d["tujuan_id"] != kecuali, "persen"].sum()) if len(d) else 0.0
    if lain + persen > 100 + 1e-6:
        raise ValueError(f"Total persen semua tujuan tidak boleh lebih dari 100% (sisa yang tersedia {100 - lain:g}%).")


def buat_tujuan(user_id: str, nama: str, target: float = 0, persen: float = 0) -> str:
    """Buat tujuan tabungan. target 0 = tanpa target. Mengembalikan ID (T001, T002, ...)."""
    if not _id_ada(user_id):
        raise ValueError(f"Pengguna {user_id} tidak ditemukan.")
    nama = (nama or "").strip()
    if not nama:
        raise ValueError("Nama tujuan tidak boleh kosong.")
    if target < 0:
        raise ValueError("Target tidak boleh negatif.")
    _cek_persen(user_id, float(persen))
    df = _tujuan_semua()
    nomor = int(df["tujuan_id"].str[1:].astype(int).max()) + 1 if len(df) else 1
    tid = f"T{nomor:03d}"
    baru = pd.DataFrame([{"tujuan_id": tid, "user_id": user_id, "nama": nama, "target": float(target),
                          "persen": float(persen), "status": "aktif",
                          "dibuat": datetime.now().strftime("%Y-%m-%d")}])[KOLOM_TUJUAN]
    _tulis_csv(_gabung([df[KOLOM_TUJUAN], baru]) if len(df) else baru, "tujuan")
    return tid


def _tujuan_aktif(tujuan_id: str) -> pd.Series:
    df = _tujuan_semua()
    r = df[df["tujuan_id"] == tujuan_id]
    if r.empty:
        raise ValueError(f"Tujuan {tujuan_id} tidak ditemukan.")
    r = r.iloc[-1]
    if r["status"] != "aktif":
        raise ValueError(f"Tujuan '{r['nama']}' sudah tidak aktif.")
    return r


def _ubah_tujuan_baris(tujuan_id: str, **isi) -> None:
    df = _tujuan_semua()
    for k, v in isi.items():
        df.loc[df["tujuan_id"] == tujuan_id, k] = v
    _tulis_csv(df[KOLOM_TUJUAN], "tujuan")


def ubah_tujuan(tujuan_id: str, nama: str | None = None, target: float | None = None, persen: float | None = None) -> None:
    """Ubah nama, target, atau persen. Persen baru hanya berlaku untuk setoran berikutnya."""
    r = _tujuan_aktif(tujuan_id)
    isi = {}
    if nama is not None:
        if not nama.strip():
            raise ValueError("Nama tujuan tidak boleh kosong.")
        isi["nama"] = nama.strip()
    if target is not None:
        if target < 0:
            raise ValueError("Target tidak boleh negatif.")
        isi["target"] = float(target)
    if persen is not None:
        _cek_persen(r["user_id"], float(persen), kecuali=tujuan_id)
        isi["persen"] = float(persen)
    _ubah_tujuan_baris(tujuan_id, **isi)


def hapus_tujuan(tujuan_id: str) -> float:
    """Batalkan tujuan: saldonya kembali ke tabungan umum (tidak ada uang yang keluar). Mengembalikan saldo yang dikembalikan."""
    r = _tujuan_aktif(tujuan_id)
    sisa = saldo_tujuan(tujuan_id)
    _ubah_tujuan_baris(tujuan_id, status="dihapus", persen=0.0)
    _catat_tujuan(r["user_id"], tujuan_id, "hapus", sisa, "Dikembalikan ke tabungan umum")
    return sisa


def setor_tabungan(user_id: str, jumlah: float, catatan: str = "", ke: str = "otomatis") -> dict:
    """
    Setor ke tabungan. ke = 'otomatis' (dibagi ke tujuan menurut persen, sisanya tabungan umum),
    'umum' (semua ke tabungan umum), atau ID tujuan (semua ke tujuan itu).
    Mengembalikan pembagiannya {id: Rp, 'umum': Rp}.
    """
    if jumlah <= 0:
        raise ValueError("Jumlah harus lebih dari 0.")
    aktif = load_tujuan(user_id)
    if ke == "otomatis":
        bagi = hitung_bagi(jumlah, aktif)
    elif ke == "umum":
        bagi = {"umum": round(float(jumlah))}
    else:
        r = _tujuan_aktif(ke)
        if r["user_id"] != user_id:
            raise ValueError("Tujuan itu bukan milik pengguna ini.")
        bagi = {ke: round(float(jumlah)), "umum": 0}
    catat_dana(user_id, "setor", "tabungan", jumlah, "", catatan)
    for tid, nilai in bagi.items():
        if tid != "umum" and nilai > 0:
            _catat_tujuan(user_id, tid, "masuk", nilai, catatan or "Setoran tabungan")
    return bagi


def hitung_bagi(jumlah: float, aktif: pd.DataFrame) -> dict:
    import hitung
    return hitung.bagi_persen(jumlah, [(r["tujuan_id"], float(r["persen"])) for _, r in aktif.iterrows()])


def alokasikan_ke_tujuan(user_id: str, tujuan_id: str, jumlah: float) -> None:
    """Pindahkan uang dari tabungan umum ke sebuah tujuan (total tabungan tidak berubah)."""
    r = _tujuan_aktif(tujuan_id)
    if r["user_id"] != user_id:
        raise ValueError("Tujuan itu bukan milik pengguna ini.")
    if jumlah <= 0:
        raise ValueError("Jumlah harus lebih dari 0.")
    if jumlah > tabungan_umum(user_id) + 1e-6:
        raise ValueError("Jumlah melebihi tabungan umum.")
    _catat_tujuan(user_id, tujuan_id, "masuk", jumlah, "Dari tabungan umum")


def ambil_dari_tujuan(user_id: str, tujuan_id: str, jumlah: float, ke: str, alasan: str,
                      selesai: bool = False) -> None:
    """
    Ambil/cairkan uang dari tujuan, berapa saja asal tidak melebihi saldonya, kapan saja.
    ke = 'keluar'  : uang dipakai di luar aplikasi (tidak mengubah dana harian)
         'harian'  : uang pindah ke dana pengeluaran harian (seperti tarik)
    selesai=True hanya boleh kalau seluruh saldo diambil: tujuan ditandai 'dicairkan'.
    """
    if ke not in ("keluar", "harian"):
        raise ValueError("Pilih: dipakai langsung (keluar) atau pindah ke dana harian.")
    r = _tujuan_aktif(tujuan_id)
    if r["user_id"] != user_id:
        raise ValueError("Tujuan itu bukan milik pengguna ini.")
    if jumlah <= 0:
        raise ValueError("Jumlah harus lebih dari 0.")
    s = saldo_tujuan(tujuan_id)
    if jumlah > s + 1e-6:
        raise ValueError("Jumlah melebihi saldo tujuan.")
    if not (alasan or "").strip():
        raise ValueError("Alasan wajib diisi.")
    if selesai and abs(jumlah - s) > 1e-6:
        raise ValueError("Tujuan hanya bisa ditandai selesai kalau seluruh saldonya diambil.")
    ket = f"Tujuan {r['nama']}: {alasan.strip()}"
    catat_dana(user_id, "tarik" if ke == "harian" else "keluar", "tabungan", jumlah, alasan.strip(), ket,
               _dari_tujuan=True)
    _catat_tujuan(user_id, tujuan_id, "keluar", jumlah, alasan.strip())
    if selesai:
        _ubah_tujuan_baris(tujuan_id, status="dicairkan", persen=0.0)


# --------------------------------------------------------------------------- reset
def reset_data_demo() -> int:
    """Hapus lapisan perubahan versi data yang aktif. Data asli (Excel) dan saldo awal demo tetap.
    Mengembalikan jumlah file dihapus."""
    if cloud_aktif():
        raise ValueError("Reset hanya untuk mode demo. Data akun pribadi tidak bisa direset dari sini.")
    n = 0
    for k in FILE_PERUBAHAN:
        p = _path(k)
        if p.exists():
            p.unlink()
            n += 1
    return n
