"""
Halaman Daftar Pengguna Baru (3 langkah, ada tombol Kembali dan Lanjut):
  1. Uang saku, kos, listrik, laundry
  2. Transport, internet, makan, rokok
  3. Periksa ringkasan, lalu simpan
Isian setiap langkah disimpan di session_state["pb_data"] supaya aman saat Kembali.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import hitung
import storage
import tampilan
from halaman import profil as hal_profil
from tampilan import rp

LANGKAH = ["Uang saku dan tagihan", "Gaya hidup", "Periksa dan simpan"]


def _pseudo() -> pd.Series:
    """Baris profil sementara: nilai bawaan + isian yang sudah diisi."""
    dasar = {**storage.DEFAULT_PROFIL, "user_id": "(baru)", "uang_saku_bulanan": 0,
             "tanggal_mulai": pd.Timestamp.today().normalize()}
    dasar.update(st.session_state.get("pb_data", {}))
    return pd.Series(dasar)


def _ke(n: int, b: dict | None = None) -> None:
    if b is not None:
        st.session_state.setdefault("pb_data", {}).update(b)
    st.session_state["pb_langkah"] = n


def _simpan() -> None:
    data = dict(st.session_state.get("pb_data", {}))
    try:
        uid = storage.simpan_pengguna_baru(data)
    except ValueError as e:
        tampilan.set_flash("error", str(e))
        return
    st.session_state.pop("pb_data", None)       # form berikutnya mulai dari kosong
    st.session_state.pop("pb_langkah", None)
    tampilan.naik("pb_ver")
    st.session_state["pengguna"] = uid          # pindah ke pengguna baru
    st.session_state["menu"] = "Catat Harian"   # langkah berikutnya: catat pengeluaran
    tampilan.set_flash("success", f"Pengguna {uid} berhasil dibuat. Sekarang catat pengeluaran hariannya di sini.")


def _penunjuk(n: int) -> None:
    bagian = []
    for i, nama in enumerate(LANGKAH, 1):
        tebal = "**" if i == n else ""
        tanda = "✅ " if i < n else ""
        bagian.append(f"{tanda}{tebal}{i}. {nama}{tebal}")
    st.markdown("  →  ".join(bagian))


def tampil(user: str, profil: pd.DataFrame, log: pd.DataFrame, pos: pd.DataFrame) -> None:
    st.title("Daftar Pengguna Baru")
    st.caption("Isi data uang saku dan pengeluaran tetap. Pengguna baru mulai dengan catatan kosong, "
               "dan prediksi muncul setelah minimal 5 hari catatan.")
    n = st.session_state.get("pb_langkah", 1)
    _penunjuk(n)
    st.divider()
    p = _pseudo()
    k = tampilan.prefix("pbf", st.session_state.get("pb_ver", 0))

    if n == 1:
        b: dict = {}
        hal_profil.grup_saku(p, b, k)
        hal_profil.grup_kos_listrik(p, b, k)
        hal_profil.grup_laundry(p, b, k)
        ok = b["uang_saku_bulanan"] > 0
        if not ok:
            st.warning("Isi uang saku per periode lebih dari 0 untuk melanjutkan.")
        st.button("Lanjut", type="primary", key="pb_lanjut1", disabled=not ok, on_click=_ke, args=(2, b))

    elif n == 2:
        b = {}
        hal_profil.grup_transport(p, b, k)
        hal_profil.grup_internet(p, b, k)
        hal_profil.grup_makan(p, b, k)
        hal_profil.grup_rokok(p, b, k)
        k1, k2, _ = st.columns([1, 1, 4])
        k1.button("Kembali", key="pb_kembali2", on_click=_ke, args=(1, b))
        k2.button("Lanjut", type="primary", key="pb_lanjut2", on_click=_ke, args=(3, b))

    else:
        data = p.to_dict()
        pot = hitung.potongan({**data, "tanggal_mulai": pd.Timestamp(data["tanggal_mulai"])})
        st.subheader("Periksa data")
        st.caption(f"Mulai periode: {tampilan.tanggal_id(data['tanggal_mulai'])}. Uang saku per periode: {rp(data['uang_saku_bulanan'])}.")
        st.table(tampilan.rincian_df({**data, "tanggal_mulai": pd.Timestamp(data["tanggal_mulai"])}).set_index("Pos"))
        a, c = st.columns(2)
        a.metric("Dana pengeluaran harian", rp(pot["dana_variabel"]))
        c.metric("Batas awal per hari", rp(pot["batas_harian"]))
        sah = pot["dana_variabel"] > 0
        if not sah:
            st.error("Pengeluaran tetap sudah menghabiskan uang saku. Kembali dan periksa nominalnya.")
        k1, k2, _ = st.columns([1, 1, 4])
        k1.button("Kembali", key="pb_kembali3", on_click=_ke, args=(2,))
        k2.button("Simpan pengguna", type="primary", key="pb_simpan", disabled=not sah, on_click=_simpan)
