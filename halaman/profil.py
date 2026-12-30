"""
Halaman Profil: lihat dan ubah profil pengguna.

Pilihan dropdown menentukan isian yang muncul (rule-based), dan Rp per hari
langsung dihitung ulang di panel kanan sebelum disimpan.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import hitung
import storage
import tampilan
from tampilan import rp

# nilai awal (patokan) saat nominal belum pernah diisi: (nominal, N hari)
AWAL_KOS = 1_000_000
AWAL_LISTRIK = (80_000, 7)
AWAL_LAUNDRY = {"bayar_sendiri": (35_000, 4), "cuci_sendiri": (25_000, 30)}
AWAL_TRANSPORT = {"umum": (10_000, 1), "pribadi": (30_000, 4)}
AWAL_MASAK = 225_000          # belanja bahan per minggu (patokan, sama dengan sheet Harga Default)
PAKET_INTERNET = {
    "Harian (Rp5.000)": (5_000, 1),
    "Mingguan (Rp30.000)": (30_000, 7),
    "Bulanan (Rp100.000)": (100_000, 30),
}
TANPA_PAKET, ATUR_SENDIRI = "Tanpa paket", "Atur sendiri"


# --------------------------------------------------------------------------- bantu
def _label(x: str) -> str:
    return hitung.LABEL_STATUS.get(x, x.replace("_", " ").capitalize())


def _pilih(label: str, opsi: list, nilai, kunci: str):
    indeks = opsi.index(nilai) if nilai in opsi else 0
    return st.selectbox(label, opsi, index=indeks, format_func=_label, key=kunci)


def _angka(label: str, nilai, kunci: str, step: int = 50_000):
    return st.number_input(label, min_value=0, value=int(nilai), step=step, key=kunci)


def _n_hari(label: str, nilai, kunci: str):
    return st.number_input(label, min_value=1, max_value=365, value=max(int(nilai), 1), step=1, key=kunci)


def _awal(p, status_kolom: str, status: str, nominal_kolom: str, n_kolom: str, bawaan: tuple):
    """Pakai nilai yang tersimpan kalau pilihannya sama dan sudah terisi, kalau tidak pakai patokan."""
    if p[status_kolom] == status and p[nominal_kolom] > 0:
        return p[nominal_kolom], p[n_kolom]
    return bawaan


def _batalkan() -> None:
    """Batalkan = ganti versi kunci, sehingga semua isian dibuat ulang dari data tersimpan."""
    tampilan.naik("pf_ver")


def _sama(p, b: dict) -> bool:
    """True kalau isian form sama persis dengan data tersimpan."""
    for k, v in b.items():
        lama = p[k]
        if k == "tanggal_mulai":
            if pd.Timestamp(lama).date() != pd.Timestamp(v).date():
                return False
        elif isinstance(v, str):
            if str(lama) != v:
                return False
        elif abs(float(lama) - float(v)) > 1e-9:
            return False
    return True


# --------------------------------------------------------------------------- form
def grup_saku(p, b: dict, k: str) -> None:
    with st.container(border=True):
        st.markdown("**Uang saku**")
        b["uang_saku_bulanan"] = _angka("Uang saku per periode (30 hari), Rp", p["uang_saku_bulanan"], k + "saku")
        b["tanggal_mulai"] = st.date_input("Tanggal mulai periode", value=pd.Timestamp(p["tanggal_mulai"]).date(),
                                           key=k + "mulai", format="DD/MM/YYYY")

def grup_kos_listrik(p, b: dict, k: str) -> None:
    with st.container(border=True):
        st.markdown("**Kos dan listrik**")
        b["kos_status"] = _pilih("Kos", ["dibayarin_ortu", "bayar_sendiri"], p["kos_status"], k + "kos_status")
        if b["kos_status"] == "bayar_sendiri":
            awal = p["kos_nominal"] if p["kos_nominal"] > 0 else AWAL_KOS
            b["kos_nominal"] = _angka("Biaya kos per bulan, Rp", awal, k + "kos_nominal")
            st.caption(f"≈ {rp(b['kos_nominal'] / hitung.HARI_PERIODE)} per hari (dibagi {hitung.HARI_PERIODE} hari)")
        else:
            b["kos_nominal"] = 0

        b["listrik_status"] = _pilih("Listrik", ["termasuk_kos", "dibayarin_ortu", "bayar_sendiri"],
                                     p["listrik_status"], k + "listrik_status")
        if b["listrik_status"] == "bayar_sendiri":
            nom, n = _awal(p, "listrik_status", "bayar_sendiri", "listrik_nominal", "listrik_frekuensi_hari", AWAL_LISTRIK)
            c1, c2 = st.columns(2)
            with c1:
                b["listrik_nominal"] = _angka("Biaya listrik, Rp", nom, k + "listrik_nominal", 5_000)
            with c2:
                b["listrik_frekuensi_hari"] = _n_hari("Dibayar tiap berapa hari", n, k + "listrik_n")
            st.caption(f"≈ {rp(hitung.per_hari(b['listrik_nominal'], b['listrik_frekuensi_hari']))} per hari")
        else:
            b["listrik_nominal"] = 0
            b["listrik_frekuensi_hari"] = int(p["listrik_frekuensi_hari"]) or 7

def grup_laundry(p, b: dict, k: str) -> None:
    with st.container(border=True):
        st.markdown("**Laundry**")
        b["laundry_status"] = _pilih("Laundry", ["termasuk_kos", "dibayarin_ortu", "bayar_sendiri", "cuci_sendiri"],
                                     p["laundry_status"], k + "laundry_status")
        st_l = b["laundry_status"]
        if st_l in AWAL_LAUNDRY:
            nom, n = _awal(p, "laundry_status", st_l, "laundry_nominal", "laundry_frekuensi_hari", AWAL_LAUNDRY[st_l])
            c1, c2 = st.columns(2)
            with c1:
                b["laundry_nominal"] = _angka("Biaya laundry, Rp" if st_l == "bayar_sendiri" else "Biaya deterjen, Rp",
                                              nom, f"{k}laundry_nominal_{st_l}", 5_000)
            with c2:
                b["laundry_frekuensi_hari"] = _n_hari("Tiap berapa hari", n, f"{k}laundry_n_{st_l}")
            st.caption(f"≈ {rp(hitung.per_hari(b['laundry_nominal'], b['laundry_frekuensi_hari']))} per hari")
        else:
            b["laundry_nominal"] = 0
            b["laundry_frekuensi_hari"] = int(p["laundry_frekuensi_hari"]) or 4

def grup_makan(p, b: dict, k: str) -> None:
    with st.container(border=True):
        st.markdown("**Makan**")
        c1, c2 = st.columns(2)
        with c1:
            b["makan_per_hari"] = st.number_input("Makan per hari", min_value=1, max_value=5,
                                                  value=min(max(int(p["makan_per_hari"]), 1), 5), step=1, key=k + "makan_per_hari")
        with c2:
            b["makan_mode"] = _pilih("Cara makan", ["beli", "masak"], p["makan_mode"], k + "makan_mode")
        if b["makan_mode"] == "masak":
            lama = float(p["belanja_masak_mingguan"])
            # pengguna masak lama yang belum mengisi belanja: mulai dari 0, jangan diubah diam-diam
            awal = lama if lama > 0 else (0 if p["makan_mode"] == "masak" else AWAL_MASAK)
            b["belanja_masak_mingguan"] = _angka("Belanja bahan per minggu, Rp", awal, k + "belanja_masak", 5_000)
            belanja = b["belanja_masak_mingguan"]
            if belanja > 0:
                per_kali = belanja / hitung.HARI_MINGGU / b["makan_per_hari"]
                b["harga_makan_default"] = int(round(per_kali))
                st.caption(f"≈ {rp(hitung.per_hari(belanja, hitung.HARI_MINGGU))} per hari "
                           f"(dibagi {hitung.HARI_MINGGU} hari), sekitar {rp(per_kali)} per kali makan. "
                           "Belanja bahan dipotong di awal seperti pengeluaran tetap, jadi tidak dicatat lagi sebagai makan harian.")
            else:
                b["harga_makan_default"] = int(p["harga_makan_default"])
                st.caption("Belanja bahan belum diisi, jadi makan masak belum dipotong di awal.")
        else:
            b["belanja_masak_mingguan"] = 0
            b["harga_makan_default"] = int(_angka("Harga per kali makan, Rp", p["harga_makan_default"], k + "harga_makan", 1_000))
            st.caption(f"Perkiraan makan sehari: {rp(b['makan_per_hari'] * b['harga_makan_default'])}. "
                       "Makan dihitung lewat catatan harian dan EWMA (bukan dipotong di awal).")
        st.caption("Jajan bersifat opsional: isi di menu Catat Harian pada hari kamu jajan. Jajan ikut perkiraan EWMA.")

def grup_transport(p, b: dict, k: str) -> None:
    with st.container(border=True):
        st.markdown("**Transport**")
        b["transport_tipe"] = _pilih("Transport", ["umum", "pribadi"], p["transport_tipe"], k + "transport_tipe")
        tipe = b["transport_tipe"]
        if p["transport_tipe"] == tipe and p["transport_nominal"] > 0:
            nom, n = p["transport_nominal"], p["transport_frekuensi_hari"]
        else:
            nom, n = AWAL_TRANSPORT[tipe]
        c1, c2 = st.columns(2)
        with c1:
            b["transport_nominal"] = _angka("Biaya transport, Rp", nom, f"{k}transport_nominal_{tipe}", 5_000)
        with c2:
            b["transport_frekuensi_hari"] = _n_hari("Tiap berapa hari", n, f"{k}transport_n_{tipe}")
        st.caption(f"≈ {rp(hitung.per_hari(b['transport_nominal'], b['transport_frekuensi_hari']))} per hari")

def grup_internet(p, b: dict, k: str) -> None:
    with st.container(border=True):
        st.markdown("**Internet**")
        b["wifi_kosan"] = _pilih("Wifi kos", ["ya", "tidak"], p["wifi_kosan"], k + "wifi")
        nom_lama, n_lama = float(p["internet_nominal"]), int(p["internet_frekuensi_hari"])
        if nom_lama <= 0:
            awal_paket = TANPA_PAKET
        else:
            awal_paket = next((k for k, v in PAKET_INTERNET.items() if v == (nom_lama, n_lama)), ATUR_SENDIRI)
        opsi = [TANPA_PAKET, *PAKET_INTERNET, ATUR_SENDIRI]
        paket = st.selectbox("Paket internet", opsi, index=opsi.index(awal_paket), key=k + "paket")
        if paket == TANPA_PAKET:
            b["internet_nominal"], b["internet_frekuensi_hari"] = 0, 30
        elif paket in PAKET_INTERNET:
            b["internet_nominal"], b["internet_frekuensi_hari"] = PAKET_INTERNET[paket]
        else:
            c1, c2 = st.columns(2)
            with c1:
                b["internet_nominal"] = _angka("Biaya paket, Rp", nom_lama if nom_lama > 0 else 100_000, k + "net_nominal", 5_000)
            with c2:
                b["internet_frekuensi_hari"] = _n_hari("Tiap berapa hari", n_lama if nom_lama > 0 else 30, k + "net_n")
        if b["internet_nominal"] > 0:
            st.caption(f"≈ {rp(hitung.per_hari(b['internet_nominal'], b['internet_frekuensi_hari']))} per hari")

def grup_rokok(p, b: dict, k: str) -> None:
    with st.container(border=True):
        st.markdown("**Rokok**")
        b["merokok"] = _pilih("Merokok", ["tidak", "ya"], p["merokok"], k + "merokok")
        if b["merokok"] == "ya":
            c1, c2 = st.columns(2)
            with c1:
                b["batang_per_hari"] = st.number_input("Batang per hari", min_value=0, max_value=100,
                                                       value=int(p["batang_per_hari"]) or 8, step=1, key=k + "batang")
            with c2:
                b["harga_per_bungkus"] = _angka("Harga per bungkus (isi 12), Rp",
                                                p["harga_per_bungkus"] or 25_000, k + "bungkus", 1_000)
            per_batang = b["harga_per_bungkus"] / 12
            saran = round(8 * per_batang)
            b["batas_rokok_harian"] = _angka("Batas rokok per hari, Rp",
                                             p["batas_rokok_harian"] if p["batas_rokok_harian"] > 0 else saran,
                                             k + "batas_rokok", 1_000)
            st.caption(f"≈ {rp(per_batang)} per batang. Saran batas: 8 batang × harga per batang = {rp(saran)}. "
                       "Rokok masuk pos fleksibel, dan batas ini dipakai sebagai anggaran harian rokok.")
        else:
            b["batang_per_hari"], b["harga_per_bungkus"], b["batas_rokok_harian"] = 0, 0, 0

GRUP = (grup_saku, grup_kos_listrik, grup_laundry, grup_makan, grup_transport, grup_internet, grup_rokok)


def _form(p, k: str, grup=GRUP) -> dict:
    """Tampilkan kelompok isian (default: semua) dan kembalikan isiannya sebagai dict."""
    b: dict = {}
    for g in grup:
        g(p, b, k)
    return b


# --------------------------------------------------------------------------- panel kanan
def _panel_ringkasan(p, b: dict) -> None:
    pb = {**p.to_dict(), **b, "tanggal_mulai": pd.Timestamp(b["tanggal_mulai"])}
    pot = hitung.potongan(pb)
    st.markdown("**Ringkasan (langsung berubah saat isian diubah)**")
    a, c = st.columns(2)
    a.metric("Tetap per hari", rp(pot["tetap_per_hari"]))
    c.metric(f"Tetap {hitung.HARI_PERIODE} hari", "-" + rp(pot["tetap_per_periode"]).replace("-", ""))
    d, e = st.columns(2)
    d.metric("Dana pengeluaran harian", rp(pot["dana_variabel"]))
    e.metric("Batas awal per hari", rp(pot["batas_harian"]))
    if pot["dana_variabel"] <= 0:
        st.error("Pengeluaran tetap sudah menghabiskan uang saku. Periksa kembali nominalnya.")
    st.table(tampilan.rincian_df(pb).set_index("Pos"))


# --------------------------------------------------------------------------- halaman
def tampil(user: str, profil_df: pd.DataFrame, log_df: pd.DataFrame, pos_df: pd.DataFrame) -> None:
    p = profil_df[profil_df["user_id"] == user].iloc[0]
    k = tampilan.prefix("pf", user, st.session_state.get("pf_ver", 0))   # isian tiap pengguna terpisah

    st.title("Profil")
    st.caption(f"Pengguna **{storage.label_pengguna(user)}**. Pilih dari dropdown, isian yang relevan muncul otomatis, "
               "dan hitungan per hari langsung terlihat di sebelah kanan.")

    kiri, kanan = st.columns([3, 2], gap="large")
    with kiri:
        b = _form(p, k)
    sama = _sama(p, b)
    with kanan:
        _panel_ringkasan(p, b)
        if sama:
            st.caption("Belum ada perubahan.")
        else:
            st.warning("Ada perubahan yang belum disimpan.")
        c1, c2 = st.columns(2)
        simpan = c1.button("Simpan perubahan", type="primary", key="pf_simpan", disabled=sama)
        c2.button("Batalkan perubahan", key="pf_batal", disabled=sama, on_click=_batalkan)

    if simpan:
        try:
            storage.simpan_perubahan_profil(user, b)
        except ValueError as e:
            st.error(str(e))
        else:
            tampilan.naik("pf_ver")
            tampilan.set_flash("success", f"Profil {storage.label_pengguna(user)} tersimpan. Perhitungan memakai data terbaru.")
            st.rerun()
