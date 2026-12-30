"""Halaman 'Akun saya': daftar, masuk, dan tes koneksi ke database Supabase."""
from __future__ import annotations

import uuid
from datetime import date

import streamlit as st

import storage
import supa
import tampilan


def klien(cfg: dict) -> supa.Klien:
    """Satu klien per sesi browser (menyimpan token login)."""
    if "supa_klien" not in st.session_state:
        st.session_state["supa_klien"] = supa.Klien(cfg["url"], cfg["key"])
    return st.session_state["supa_klien"]


def sudah_masuk(cfg: dict) -> bool:
    k = st.session_state.get("supa_klien")
    return bool(k and k.sesi)


def _form_masuk(k: supa.Klien) -> None:
    with st.form("form_masuk"):
        email = st.text_input("Email", key="akun_masuk_email")
        pw = st.text_input("Password", type="password", key="akun_masuk_pw")
        kirim = st.form_submit_button("Masuk", type="primary")
    if kirim:
        try:
            k.masuk(email, pw)
        except supa.SupaError as e:
            st.error(str(e))
            return
        st.session_state.pop("menu", None)          # mulai dari Beranda (atau Profil kalau belum diisi)
        tampilan.set_flash("success", f"Berhasil masuk sebagai {k.sesi['email']}.")
        st.rerun()


def _form_daftar(k: supa.Klien) -> None:
    with st.form("form_daftar"):
        email = st.text_input("Email", key="akun_daftar_email")
        pw = st.text_input("Password (minimal 6 karakter)", type="password", key="akun_daftar_pw")
        pw2 = st.text_input("Ulangi password", type="password", key="akun_daftar_pw2")
        kirim = st.form_submit_button("Buat akun", type="primary")
    if kirim:
        if pw != pw2:
            st.error("Kedua password tidak sama.")
            return
        try:
            hasil = k.daftar(email, pw)
        except supa.SupaError as e:
            st.error(str(e))
            return
        if hasil == "masuk":
            st.session_state.pop("menu", None)
            tampilan.set_flash("success", f"Akun dibuat dan langsung masuk sebagai {k.sesi['email']}.")
            st.rerun()
        else:
            st.success("Akun dibuat. Buka inbox email lu, klik link konfirmasi, lalu kembali ke sini dan masuk lewat tab **Masuk**.")


def _tes_koneksi(k: supa.Klien) -> None:
    """Simpan + baca satu baris profil, lalu cek RLS. Dipakai untuk memastikan database siap."""
    hasil = []
    try:
        uid = k.sesi["user_id"]
        ada = k.pilih("profil", user_id=uid)
        if not ada:
            k.sisip("profil", {"tanggal_mulai": date.today().isoformat()})
            hasil.append(("Menulis baris profil ke database", "berhasil (baris baru dibuat)"))
        else:
            hasil.append(("Menulis baris profil ke database", "dilewati (baris sudah ada)"))
        baca = k.pilih("profil", user_id=uid)
        hasil.append(("Membaca kembali baris profil milik akun ini", f"berhasil ({len(baca)} baris)"))
        semua = k.pilih("profil")
        hasil.append(("Jumlah baris profil yang terlihat oleh akun ini (harus 1)", f"{len(semua)} baris"))
        # RLS: baris milik akun lain tidak boleh terlihat. ID acak = akun yang tidak ada -> harus kosong.
        orang_lain = k.pilih("profil", user_id=str(uuid.uuid4()))
        hasil.append(("Mencoba membaca baris akun lain (harus 0)", f"{len(orang_lain)} baris"))
        aman = len(baca) == 1 and len(semua) == 1 and len(orang_lain) == 0
    except supa.SupaError as e:
        st.error(str(e))
        return
    for nama, isi in hasil:
        st.write(f"- {nama}: **{isi}**")
    if aman:
        st.success("Koneksi dan keamanan database OK. Akun ini hanya bisa melihat datanya sendiri.")
    else:
        st.error("Ada hasil yang tidak sesuai harapan. Cek apakah seluruh isi skema.sql sudah dijalankan sampai selesai.")


def tampil(cfg: dict) -> None:
    k = klien(cfg)
    tampilan.judul_halaman("Akun saya", "Masuk untuk menyimpan data keuangan lu secara pribadi di database online.")
    if not k.sesi:
        tampilan.tampilkan_flash()
        st.info("Belum masuk. Pilih tab **Masuk** kalau sudah punya akun, atau **Daftar** untuk membuat akun baru.")
        tab_masuk, tab_daftar = st.tabs(["Masuk", "Daftar"])
        with tab_masuk:
            _form_masuk(k)
        with tab_daftar:
            _form_daftar(k)
        return
    try:
        k.pastikan_sesi()
    except supa.SupaError as e:
        k.sesi = None
        tampilan.set_flash("warning", str(e))
        st.rerun()
    st.success(f"Masuk sebagai **{k.sesi['email']}**")
    if st.button("Keluar", key="akun_keluar"):
        k.keluar()
        storage.clear_cloud()
        st.session_state.pop("menu", None)
        tampilan.set_flash("info", "Sudah keluar.")
        st.rerun()
    st.divider()
    st.subheader("Tes koneksi database")
    st.caption("Mengecek bahwa database bisa dibaca dan ditulis oleh akun ini, dan bahwa baris milik akun lain tidak terlihat.")
    if st.button("Jalankan tes koneksi", key="akun_tes"):
        _tes_koneksi(k)
