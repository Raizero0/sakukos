"""
SakuKos - Pengatur uang saku mahasiswa kos.

Jalankan dari folder Saku_Kos:
    streamlit run app.py

File ini hanya berisi kerangka (sidebar, menu, pemilihan halaman).
Isi tiap halaman ada di folder halaman/, dan elemen tampilan bersama ada di tampilan.py.
"""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import streamlit as st

import storage
import supa
import tampilan
from halaman import akun as hal_akun
from halaman import alokasi as hal_alokasi
from halaman import beranda as hal_beranda
from halaman import catat as hal_catat
from halaman import dana as hal_dana
from halaman import pengguna_baru as hal_pengguna_baru
from halaman import prediksi as hal_prediksi
from halaman import tujuan as hal_tujuan
from halaman import profil as hal_profil

st.set_page_config(page_title="SakuKos", page_icon="💰", layout="wide")
tampilan.pasang_gaya()

MENU = ["Beranda", "Catat Harian", "Prediksi", "Alokasi", "Dana", "Tujuan Tabungan", "Profil", "Daftar Pengguna Baru"]
IKON = {"Beranda": "🏠", "Catat Harian": "✏️", "Prediksi": "📈", "Alokasi": "🧮", "Dana": "🏦",
        "Tujuan Tabungan": "🎯", "Profil": "👤", "Daftar Pengguna Baru": "➕"}   # hanya tampilan; nilai menu tetap nama biasa

# halaman yang sudah jadi: nama menu -> fungsi tampil(user, profil, log, pos)
HALAMAN = {
    "Beranda": hal_beranda.tampil,
    "Profil": hal_profil.tampil,
    "Catat Harian": hal_catat.tampil,
    "Prediksi": hal_prediksi.tampil,
    "Alokasi": hal_alokasi.tampil,
    "Dana": hal_dana.tampil,
    "Tujuan Tabungan": hal_tujuan.tampil,
    "Daftar Pengguna Baru": hal_pengguna_baru.tampil,
}
@st.cache_data(show_spinner=False)
def muat_semua(versi: tuple):
    """versi dipakai sebagai kunci cache: berubah kalau ada file data yang berubah."""
    return storage.load_profil(), storage.load_log(), storage.load_pos()


def parameter_url(nama: str):
    try:
        return st.query_params.get(nama)
    except Exception:  # versi Streamlit lama
        return None


def sidebar(profil: pd.DataFrame) -> str:
    st.sidebar.caption(f"Data: {storage.nama_versi()}")
    ids = profil["user_id"].tolist()
    awal = parameter_url("user")
    indeks = ids.index(awal) if awal in ids else 0
    if st.session_state.get("pengguna") not in ids:   # mis. pengguna baru terhapus saat reset
        st.session_state.pop("pengguna", None)
    user = st.sidebar.selectbox("Pilih pengguna", ids, index=indeks, key="pengguna")
    st.sidebar.radio("Menu", MENU, key="menu", format_func=lambda m: f"{IKON[m]}  {m}")
    st.sidebar.divider()
    with st.sidebar.expander("Reset data demo"):
        st.caption("Menghapus semua perubahan (pengguna baru, log baru, saldo, anggaran) dan mengembalikan data ke kondisi awal. "
                   "File Excel asli tidak berubah.")
        yakin = st.checkbox("Saya yakin ingin mereset", key=tampilan.prefix("yakin_reset"))   # kunci ikut "gen": naik saat reset -> centang kosong lagi
        if st.button("Reset sekarang", disabled=not yakin):
            n = storage.reset_data_demo()
            st.cache_data.clear()
            st.session_state["gen"] = st.session_state.get("gen", 0) + 1   # semua kunci widget diganti -> form kosong
            for k in ("pb_data", "pb_langkah", "al_langkah", "al_user", "al_rencana", "al_custom", "tj_ver"):
                st.session_state.pop(k, None)
            tampilan.set_flash("success", f"Data dikembalikan ke kondisi awal ({n} file perubahan dihapus).")
            st.rerun()
    return user


def pilih_mode(cfg) -> str:
    """Mode demo (data contoh) atau akun pribadi. Pilihan mode hanya muncul kalau Supabase sudah diatur."""
    if not cfg:
        return "demo"
    return "akun" if st.sidebar.radio("Mode", ["Demo (data contoh)", "Akun saya"], key="mode_app") == "Akun saya" else "demo"


MENU_AKUN = ["Beranda", "Catat Harian", "Prediksi", "Alokasi", "Dana", "Tujuan Tabungan", "Profil", "Akun"]
IKON["Akun"] = "🔐"


def jalankan_akun(cfg) -> None:
    """Mode akun pribadi: data dari database Supabase. Belum masuk -> hanya halaman masuk/daftar."""
    k = hal_akun.klien(cfg)
    if not k.sesi:
        storage.clear_cloud()
        hal_akun.tampil(cfg)
        return
    try:
        k.pastikan_sesi()
    except supa.SupaError as e:
        k.sesi = None
        tampilan.set_flash("warning", str(e))
        st.rerun()
    storage.set_cloud(k)
    try:
        storage.pastikan_profil()
        profil, log, pos = storage.load_profil(), storage.load_log(), storage.load_pos()
        user = k.sesi["user_id"]
        lengkap = float(profil.iloc[0]["uang_saku_bulanan"]) > 0
        st.sidebar.caption(f"Masuk: {k.sesi['email']}")
        if st.session_state.get("menu") not in MENU_AKUN:          # sisa pilihan dari mode lain
            st.session_state["menu"] = MENU_AKUN[0] if lengkap else "Profil"
        st.sidebar.radio("Menu", MENU_AKUN, key="menu", format_func=lambda m: f"{IKON[m]}  {m}")
        menu = st.session_state["menu"]
        tampilan.tampilkan_flash()
        if menu == "Akun":
            hal_akun.tampil(cfg)
        elif not lengkap and menu != "Profil":
            st.title("Lengkapi profil dulu")
            st.info("Akun ini belum punya data. Buka menu **Profil**, isi uang saku bulanan dan biaya tetap lu, "
                    "lalu klik Simpan. Setelah itu semua menu bisa dipakai.")
        else:
            HALAMAN[menu](user, profil, log, pos)
    except supa.SupaError as e:
        st.error(f"Gagal berkomunikasi dengan database: {e}")
        st.caption("Coba muat ulang halaman (F5). Kalau masih gagal, cek koneksi internet atau status Supabase.")


def siapkan_demo_sesi() -> None:
    """Tiap pengunjung (sesi browser) mendapat folder perubahan demo sendiri, jadi data demo tidak tercampur.
    Matikan dengan variabel lingkungan SAKUKOS_DEMO_PER_SESI=0 (misalnya untuk pemakaian pribadi di laptop)."""
    if os.environ.get("SAKUKOS_DEMO_PER_SESI", "1") == "0":
        storage.set_demo_dir(None)
        return
    folder = st.session_state.get("_demo_dir")
    if not folder or not Path(folder).exists():
        folder = str(storage.folder_demo_baru())
        st.session_state["_demo_dir"] = folder
    storage.set_demo_dir(folder)


def pulihkan_konteks() -> None:
    """Dipanggil storage kalau thread belum disiapkan (yaitu saat fungsi on_click berjalan, sebelum badan skrip):
    bentuk ulang konteks yang sama seperti di awal eksekusi skrip."""
    storage.clear_cloud()
    siapkan_demo_sesi()
    if st.session_state.get("mode_app") == "Akun saya":
        k = st.session_state.get("supa_klien")
        if k is not None and k.sesi:
            storage.set_cloud(k)


def konfigurasi_supabase():
    try:
        return supa.konfigurasi(st.secrets)
    except supa.SupaError as e:
        st.sidebar.error(str(e))
        return None


def main() -> None:
    st.sidebar.markdown('<div class="sk-logo"><i>💰</i>SakuKos</div>'
                        '<div class="sk-tag">Pengatur uang saku mahasiswa kos</div>', unsafe_allow_html=True)
    storage.pasang_pemulih(pulihkan_konteks)
    storage.clear_cloud()                      # setiap eksekusi mulai dari mode demo; mode akun mengaktifkannya lagi
    siapkan_demo_sesi()
    cfg = konfigurasi_supabase()
    if pilih_mode(cfg) == "akun":
        jalankan_akun(cfg)
        return
    if st.session_state.get("menu") not in MENU:                # sisa pilihan dari mode akun
        st.session_state["menu"] = MENU[0]
    try:
        profil, log, pos = muat_semua(storage.versi_data())
    except FileNotFoundError as e:
        st.error(str(e))
        st.stop()
    user = sidebar(profil)
    menu = st.session_state.get("menu", MENU[0])

    tampilan.tampilkan_flash()
    HALAMAN[menu](user, profil, log, pos)


main()
