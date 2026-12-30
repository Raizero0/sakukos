"""
SakuKos - logika perhitungan.

Alur (sesuai rancangan):
  1. Pengeluaran tetap (kos, listrik, laundry, transport, internet, dan belanja bahan kalau memasak)
     dinormalisasi: nominal / N hari = Rp per hari. Belanja bahan dicatat per minggu (N = 7).
  2. Uang saku DIPOTONG DULU seluruh pengeluaran tetap untuk satu periode -> dana variabel.
  3. Dana variabel dikurangi pengeluaran yang sudah tercatat -> sisa dana.
  4. EWMA (dari pengeluaran pokok: makan, jajan, dan lainnya) menebak kebiasaan belanja per hari.
     Pengguna yang memasak sudah dipotong belanja bahannya di langkah 2, jadi tidak mencatat makan harian.
  5. Pos fleksibel (fotokopi, hiburan, rokok) memakai anggaran yang bisa diatur pengguna (boleh 0).
  6. kelonggaran = sisa dana - sisa hari x (EWMA pokok + anggaran fleksibel per hari)
       kelonggaran < 0   -> ALARM (uang diperkirakan habis sebelum periode berakhir)
       kelonggaran > 0   -> uang lebih, boleh dialokasikan (darurat, tabungan, pos fleksibel lewat greedy)

Modul ini tidak bergantung pada Streamlit, jadi bisa dites langsung.
"""
from __future__ import annotations

from datetime import timedelta

import pandas as pd

# --------------------------------------------------------------------------- parameter
HARI_PERIODE = 30          # 1 periode uang saku = 30 hari (sama dengan pembagi normalisasi)
HARI_MINGGU = 7            # belanja bahan masak dicatat per minggu
ALPHA = 0.4                # bobot data terbaru pada EWMA
MIN_HARI_EWMA = 5          # minimal hari tercatat agar EWMA dianggap cukup data
WASPADA_RASIO = 0.10       # kelonggaran < 10% dari kebutuhan ke depan -> status waspada
DEFAULT_FOTOKOPI_MINGGUAN = 40_000
DEFAULT_HIBURAN_MINGGUAN = 100_000

KATEGORI_POKOK = ("makan", "jajan", "lainnya")             # dasar EWMA
KATEGORI_FLEKSIBEL = ("tugas_fotokopi", "hiburan", "rokok")  # bisa dikurangi

LABEL_STATUS = {
    "dibayarin_ortu": "Dibayarin ortu",
    "bayar_sendiri": "Bayar sendiri",
    "termasuk_kos": "Termasuk kos",
    "cuci_sendiri": "Cuci sendiri (deterjen)",
}


# --------------------------------------------------------------------------- normalisasi per hari
def _num(p, kunci, default=0.0) -> float:
    try:
        v = p[kunci]
    except (KeyError, IndexError):
        return float(default)
    try:
        v = float(v)
    except (TypeError, ValueError):
        return float(default)
    return default if v != v else v  # NaN -> default


def _teks(p, kunci, default="") -> str:
    try:
        v = p[kunci]
    except (KeyError, IndexError):
        return default
    return default if v is None or v != v else str(v)


def makan_dipotong_dulu(p) -> bool:
    """True kalau pengguna memasak dan sudah mengisi belanja bahan: makannya dipotong di awal, bukan dicatat harian."""
    return _teks(p, "makan_mode") == "masak" and _num(p, "belanja_masak_mingguan") > 0


def pokok_harian(log: pd.DataFrame) -> pd.Series:
    """Pengeluaran pokok per hari (makan + jajan + lainnya). Kolom yang tidak ada (data versi lama) dianggap 0."""
    total = pd.Series(0.0, index=log.index)
    for k in KATEGORI_POKOK:
        if k in log.columns:
            total = total + pd.to_numeric(log[k], errors="coerce").fillna(0.0)
    return total


def per_hari(nominal: float, n_hari: float) -> float:
    """Rp per hari = nominal / N. N tidak boleh 0 (kalau 0, hasilnya 0 supaya program tidak error)."""
    return nominal / n_hari if n_hari and n_hari > 0 else 0.0


def komponen_tetap(p) -> dict:
    """Pengeluaran tetap per hari tiap pos. Hanya pilihan 'bayar sendiri' (atau cuci sendiri) yang dihitung.
    Belanja bahan masak ikut dihitung kalau pengguna memasak dan belanja bahannya sudah diisi."""
    kos = _num(p, "kos_nominal") / HARI_PERIODE if p["kos_status"] == "bayar_sendiri" else 0.0
    listrik = (per_hari(_num(p, "listrik_nominal"), _num(p, "listrik_frekuensi_hari"))
               if p["listrik_status"] == "bayar_sendiri" else 0.0)
    laundry = (per_hari(_num(p, "laundry_nominal"), _num(p, "laundry_frekuensi_hari"))
               if p["laundry_status"] in ("bayar_sendiri", "cuci_sendiri") else 0.0)
    transport = per_hari(_num(p, "transport_nominal"), _num(p, "transport_frekuensi_hari"))
    internet = per_hari(_num(p, "internet_nominal"), _num(p, "internet_frekuensi_hari"))
    masak = per_hari(_num(p, "belanja_masak_mingguan"), HARI_MINGGU) if makan_dipotong_dulu(p) else 0.0
    return {"kos": kos, "listrik": listrik, "laundry": laundry, "transport": transport, "internet": internet,
            "masak": masak}


def potongan(p) -> dict:
    """Potong uang saku dengan seluruh pengeluaran tetap -> dana variabel dan batas per hari."""
    komp = komponen_tetap(p)
    total_hari = sum(komp.values())
    total_periode = total_hari * HARI_PERIODE
    saku = _num(p, "uang_saku_bulanan")
    dana_variabel = saku - total_periode
    return {
        "uang_saku": saku,
        "komponen": komp,
        "tetap_per_hari": total_hari,
        "tetap_per_periode": total_periode,
        "dana_variabel": dana_variabel,
        "batas_harian": dana_variabel / HARI_PERIODE,
    }


def rincian_per_hari(p) -> list[dict]:
    """Tabel rincian pengeluaran tetap untuk ditampilkan (status, nominal, siklus, per hari)."""
    komp = komponen_tetap(p)
    label = LABEL_STATUS

    def baris(pos, status, nominal, siklus, nilai):
        return {"pos": pos, "status": status, "nominal": nominal, "siklus": siklus, "per_hari": nilai}

    kos_ok = p["kos_status"] == "bayar_sendiri"
    lis_ok = p["listrik_status"] == "bayar_sendiri"
    lau_ok = p["laundry_status"] in ("bayar_sendiri", "cuci_sendiri")
    net = _num(p, "internet_nominal")
    if p["wifi_kosan"] == "ya":
        net_status = "Wifi kos + paket" if net > 0 else "Hanya wifi kos"
    else:
        net_status = "Paket internet" if net > 0 else "Tanpa internet"
    tr_label = "Umum" if p["transport_tipe"] == "umum" else "Pribadi (bensin)"
    hasil = [
        baris("Kos", label.get(p["kos_status"], p["kos_status"]),
              _num(p, "kos_nominal") if kos_ok else 0.0, "per bulan" if kos_ok else "-", komp["kos"]),
        baris("Listrik", label.get(p["listrik_status"], p["listrik_status"]),
              _num(p, "listrik_nominal") if lis_ok else 0.0,
              f"tiap {int(_num(p, 'listrik_frekuensi_hari'))} hari" if lis_ok else "-", komp["listrik"]),
        baris("Laundry", label.get(p["laundry_status"], p["laundry_status"]),
              _num(p, "laundry_nominal") if lau_ok else 0.0,
              f"tiap {int(_num(p, 'laundry_frekuensi_hari'))} hari" if lau_ok else "-", komp["laundry"]),
        baris("Transport", tr_label, _num(p, "transport_nominal"),
              f"tiap {int(_num(p, 'transport_frekuensi_hari'))} hari", komp["transport"]),
        baris("Internet", net_status, net,
              f"tiap {int(_num(p, 'internet_frekuensi_hari'))} hari" if net > 0 else "-", komp["internet"]),
    ]
    if makan_dipotong_dulu(p):
        hasil.append(baris("Belanja bahan masak", "Masak sendiri", _num(p, "belanja_masak_mingguan"),
                           "per minggu", komp["masak"]))
    return hasil


# --------------------------------------------------------------------------- EWMA
def ewma(nilai, alpha: float = ALPHA):
    """EWMA_baru = alpha x nilai_hari_ini + (1 - alpha) x EWMA_kemarin. Mengembalikan None kalau data kosong."""
    nilai = [float(v) for v in nilai]
    if not nilai:
        return None
    hasil = nilai[0]
    for v in nilai[1:]:
        hasil = alpha * v + (1 - alpha) * hasil
    return hasil


def anggaran_fleksibel_per_hari(p, anggaran: dict) -> float:
    """Anggaran fleksibel per hari = (fotokopi + hiburan) mingguan / 7 + batas rokok harian (kalau merokok)
    + biaya pos pilihan (kunci 'pos_total', biaya per periode) / 30. Kunci 'pos_total' boleh tidak ada (dianggap 0)."""
    mingguan = float(anggaran.get("fotokopi_mingguan", 0)) + float(anggaran.get("hiburan_mingguan", 0))
    rokok = _num(p, "batas_rokok_harian") if p["merokok"] == "ya" else 0.0
    pos = float(anggaran.get("pos_total", 0) or 0) / HARI_PERIODE
    return mingguan / 7 + rokok + pos


# --------------------------------------------------------------------------- ringkasan utama
def ringkasan(p, log_user: pd.DataFrame, anggaran: dict, penyesuaian: float = 0.0, alpha: float = ALPHA) -> dict:
    """
    Hitung seluruh angka untuk satu pengguna.

    p            : baris profil (Series atau dict)
    log_user     : log pengeluaran pengguna tersebut (kolom tanggal, makan, jajan, tugas_fotokopi, hiburan, rokok, lainnya, total_harian)
    anggaran     : {'fotokopi_mingguan': ..., 'hiburan_mingguan': ...}
    penyesuaian  : pengaruh riwayat dana terhadap dana variabel (tarik +, setor -)
    """
    pot = potongan(p)
    mulai = pd.Timestamp(p["tanggal_mulai"]).normalize()

    log = log_user.copy()
    if len(log):
        log["tanggal"] = pd.to_datetime(log["tanggal"]).dt.normalize()
        log = log.sort_values("tanggal")
    n_log = int(len(log))
    tanggal_acuan = log["tanggal"].max() if n_log else None
    hari_berjalan = int((tanggal_acuan - mulai).days + 1) if n_log else 0
    hari_berjalan = max(0, min(hari_berjalan, HARI_PERIODE))
    sisa_hari = HARI_PERIODE - hari_berjalan

    total_terpakai = float(log["total_harian"].sum()) if n_log else 0.0
    sisa_dana = pot["dana_variabel"] - total_terpakai + penyesuaian

    fleks_hari = anggaran_fleksibel_per_hari(p, anggaran)
    hasil = {
        **pot,
        "mulai": mulai,
        "n_log": n_log,
        "tanggal_acuan": tanggal_acuan,
        "hari_berjalan": hari_berjalan,
        "sisa_hari": sisa_hari,
        "periode_selesai": sisa_hari == 0 and n_log > 0,
        "total_terpakai": total_terpakai,
        "penyesuaian": penyesuaian,
        "sisa_dana": sisa_dana,
        "batas_harian_dinamis": (max(sisa_dana, 0.0) / sisa_hari) if sisa_hari > 0 else None,
        "fleksibel_per_hari": fleks_hari,
        "cukup_data": n_log >= MIN_HARI_EWMA,
        "ewma_pokok": None, "perkiraan_per_hari": None, "kebutuhan": None, "kelonggaran": None,
        "kekurangan": None, "hari_bertahan": None, "tanggal_habis": None, "hari_sebelum_akhir": None,
        "status": "data_kurang",
    }
    if not hasil["cukup_data"]:
        return hasil

    pokok = pokok_harian(log).tolist()
    e = ewma(pokok, alpha)
    perkiraan = e + fleks_hari
    kebutuhan = perkiraan * sisa_hari
    kelonggaran = sisa_dana - kebutuhan
    if sisa_dana <= 0:
        bertahan = 0.0
    elif perkiraan <= 0:
        bertahan = float("inf")
    else:
        bertahan = sisa_dana / perkiraan
    habis = (tanggal_acuan + timedelta(days=int(bertahan))) if bertahan != float("inf") else None

    if kelonggaran < 0:
        status = "alarm"
    elif kebutuhan > 0 and kelonggaran < WASPADA_RASIO * kebutuhan:
        status = "waspada"
    else:
        status = "aman"

    hasil.update({
        "ewma_pokok": e, "perkiraan_per_hari": perkiraan, "kebutuhan": kebutuhan,
        "kelonggaran": kelonggaran, "kekurangan": max(-kelonggaran, 0.0),
        "hari_bertahan": bertahan, "tanggal_habis": habis,
        "hari_sebelum_akhir": (sisa_hari - bertahan) if bertahan != float("inf") else 0.0,
        "status": status,
    })
    return hasil


# --------------------------------------------------------------------------- alokasi kelonggaran
def alokasi(kelonggaran: float, persen_darurat: float, persen_tabungan: float, persen_fleksibel: float) -> dict:
    """Bagi kelonggaran ke darurat, tabungan, dan pos fleksibel. Total persen harus 100."""
    if abs(persen_darurat + persen_tabungan + persen_fleksibel - 100) > 1e-6:
        raise ValueError("Total persen harus 100.")
    if min(persen_darurat, persen_tabungan, persen_fleksibel) < 0:
        raise ValueError("Persen tidak boleh negatif.")
    if kelonggaran <= 0:
        raise ValueError("Tidak ada kelonggaran yang bisa dialokasikan.")
    total = round(kelonggaran)
    darurat = round(total * persen_darurat / 100)
    tabungan = round(total * persen_tabungan / 100)
    fleksibel = total - darurat - tabungan   # sisa pembulatan masuk ke pos fleksibel
    return {"darurat": darurat, "tabungan": tabungan, "fleksibel": fleksibel, "total": total}


def greedy(pos: pd.DataFrame, dana: float) -> dict:
    """
    Greedy by density: urutkan pos dari prioritas / biaya terbesar, ambil kalau masih muat.
    Bila biaya sama-sama kecil, yang lebih murah didahulukan (agar hasil konsisten).
    """
    if pos is None or len(pos) == 0 or dana <= 0:
        return {"pilihan": [], "total": 0.0, "sisa": max(float(dana), 0.0)}
    df = pos.copy()
    df["densitas"] = df["prioritas"] / df["biaya"]
    df = df.sort_values(["densitas", "biaya", "pos_id"], ascending=[False, True, True])
    sisa = float(dana)
    pilihan = []
    for _, r in df.iterrows():
        if r["biaya"] <= sisa:
            pilihan.append({"pos_id": r["pos_id"], "nama_pos": r["nama_pos"], "kategori": r["kategori"],
                            "biaya": float(r["biaya"]), "prioritas": float(r["prioritas"]),
                            "densitas": float(r["densitas"])})
            sisa -= float(r["biaya"])
    return {"pilihan": pilihan, "total": float(dana) - sisa, "sisa": sisa}


# --------------------------------------------------------------------------- tarik dana
def validasi_tarik(akun: str, jumlah: float, saldo_akun: float, alasan: str = "") -> str | None:
    """Mengembalikan pesan kesalahan, atau None kalau penarikan boleh dilakukan."""
    if akun not in ("darurat", "tabungan"):
        return "Pilih sumber dana: darurat atau tabungan."
    if jumlah is None or jumlah <= 0:
        return "Jumlah tarik harus lebih dari 0."
    if jumlah > saldo_akun + 1e-6:
        return "Jumlah tarik melebihi saldo."
    if akun == "tabungan" and not (alasan or "").strip():
        return "Alasan wajib diisi untuk penarikan tabungan."
    return None


def saran_tutup_kekurangan(kekurangan: float, saldo_darurat: float, saldo_tabungan: float) -> dict:
    """Saran menutup kekurangan: dana darurat dulu, tabungan terakhir."""
    kekurangan = max(float(kekurangan), 0.0)
    dari_darurat = min(kekurangan, max(saldo_darurat, 0.0))
    sisa = kekurangan - dari_darurat
    dari_tabungan = min(sisa, max(saldo_tabungan, 0.0))
    return {"darurat": dari_darurat, "tabungan": dari_tabungan, "belum_tertutup": sisa - dari_tabungan}


# --------------------------------------------------------------------------- pos pilihan dan tujuan tabungan
def pos_paling_bisa_dikurangi(terpilih: list[dict]) -> dict | None:
    """Dari pos yang dicentang, pos dengan prioritas / biaya terkecil (paling layak dikurangi lebih dulu)."""
    if not terpilih:
        return None
    return sorted(terpilih, key=lambda x: (float(x["prioritas"]) / float(x["biaya"]), -float(x["biaya"]), str(x["pos_id"])))[0]


def bagi_persen(jumlah: float, tujuan: list[tuple[str, float]]) -> dict:
    """
    Bagi setoran tabungan ke tujuan menurut persen. tujuan = [(id, persen), ...] dengan total persen <= 100.
    Hasil: {id: Rp, ..., 'umum': Rp}; jumlah semuanya SELALU persis sama dengan jumlah (dalam rupiah bulat).
    Pembulatan ke bawah per tujuan; sisa pembulatan masuk tabungan umum.
    """
    jumlah = round(float(jumlah))
    if jumlah < 0:
        raise ValueError("Jumlah tidak boleh negatif.")
    if sum(p for _, p in tujuan) > 100 + 1e-6 or any(p < 0 for _, p in tujuan):
        raise ValueError("Total persen tujuan tidak boleh lebih dari 100.")
    hasil = {tid: int(jumlah * p // 100) for tid, p in tujuan}
    hasil["umum"] = jumlah - sum(hasil.values())
    return hasil


def estimasi_periode(sisa_target: float, setoran: list[float]) -> int | None:
    """
    Perkiraan berapa periode (1 periode = 30 hari) lagi sampai target, kalau tiap periode menyetor
    sebesar rata-rata setoran yang sudah masuk. 0 = target sudah tercapai; None = belum bisa diperkirakan.
    """
    if sisa_target <= 0:
        return 0
    setoran = [float(x) for x in setoran if float(x) > 0]
    if not setoran:
        return None
    rata = sum(setoran) / len(setoran)
    return int(-(-sisa_target // rata))   # pembulatan ke atas
