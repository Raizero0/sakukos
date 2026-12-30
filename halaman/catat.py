"""Halaman Catat Harian: isi pengeluaran satu hari, lalu lihat dampaknya pada batas harian."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import hitung
import storage
import tampilan
from tampilan import rp, tanggal_id

LABEL = {"makan": "Makan", "jajan": "Jajan (opsional)", "tugas_fotokopi": "Tugas dan fotokopi", "hiburan": "Hiburan",
         "rokok": "Rokok", "lainnya": "Lainnya"}


def _batas(r: dict):
    return r["batas_harian_dinamis"] if r["batas_harian_dinamis"] is not None else r["batas_harian"]


def _komponen_tampil(p) -> list[str]:
    """Kolom yang diisi: rokok hanya untuk perokok, makan disembunyikan bagi yang belanja bahannya sudah dipotong."""
    hasil = []
    for k in storage.KOMPONEN_LOG:
        if k == "rokok" and p["merokok"] != "ya":
            continue
        if k == "makan" and hitung.makan_dipotong_dulu(p):
            continue
        hasil.append(k)
    return hasil


def tampil(user: str, profil: pd.DataFrame, log: pd.DataFrame, pos: pd.DataFrame) -> None:
    p = profil[profil["user_id"] == user].iloc[0]
    lu = log[log["user_id"] == user]
    anggaran = storage.anggaran_efektif(user)
    peny = storage.penyesuaian_dana_variabel(user)
    r = hitung.ringkasan(p, lu, anggaran, peny)

    st.title("Catat Harian")
    st.caption(f"Pengguna **{storage.label_pengguna(user)}**. Isi pengeluaran per hari. Kalau tanggalnya sudah pernah diisi, isinya diganti (koreksi).")

    mulai = pd.Timestamp(p["tanggal_mulai"]).normalize()
    akhir = mulai + pd.Timedelta(days=hitung.HARI_PERIODE - 1)
    if len(lu):
        default = min(pd.Timestamp(lu["tanggal"].max()).normalize() + pd.Timedelta(days=1), akhir)
    else:
        default = mulai

    kunci_tgl = tampilan.prefix("ct", user) + "tgl"
    tgl = st.date_input("Tanggal", value=default.date(), min_value=mulai.date(), max_value=akhir.date(),
                        key=kunci_tgl, format="DD/MM/YYYY")
    tgl = pd.Timestamp(tgl)
    baris = lu[pd.to_datetime(lu["tanggal"]).dt.normalize() == tgl]
    ada = len(baris) > 0
    st.caption(("Tanggal ini sudah ada catatannya, nilai di bawah adalah isi yang tersimpan." if ada
                else "Tanggal ini belum ada catatannya."))

    masak = hitung.makan_dipotong_dulu(p)     # makan masak sudah dipotong di awal, tidak dicatat harian
    awal = {k: float(baris.iloc[0][k]) for k in storage.KOMPONEN_LOG} if ada else {
        "makan": 0.0 if masak else float(p["makan_per_hari"] * p["harga_makan_default"]),
        "jajan": 0.0, "tugas_fotokopi": 0.0, "hiburan": 0.0, "lainnya": 0.0,
        "rokok": float(p["batang_per_hari"] * p["harga_per_bungkus"] / 12) if p["merokok"] == "ya" else 0.0,
    }
    pre = tampilan.prefix("ct", user, tgl.date().isoformat())
    komponen = _komponen_tampil(p)
    if masak:
        st.info(f"Kamu memasak, jadi belanja bahan ({rp(hitung.komponen_tetap(p)['masak'])} per hari) sudah dipotong di awal. "
                "Isi hanya jajan atau makan di luar jika ada.")
    nilai = {k: 0.0 for k in storage.KOMPONEN_LOG}          # kolom yang disembunyikan tetap 0
    for baris_k in (komponen[i:i + 3] for i in range(0, len(komponen), 3)):   # tiga kolom per baris, enak di layar kecil
        for c, k in zip(st.columns(3), baris_k):
            with c:
                nilai[k] = st.number_input(f"{LABEL[k]} (Rp)", min_value=0, value=int(round(awal[k])),
                                           step=1_000, key=pre + k)
    total = sum(nilai.values())
    batas = _batas(r)
    st.metric("Total hari ini", rp(total), delta=f"{rp(total - batas)} dari batas {rp(batas)}",
              delta_color="inverse")

    if st.button("Simpan catatan", type="primary", key="ct_simpan"):
        sebelum = _batas(r)
        try:
            storage.simpan_log(user, tgl, **nilai)
        except ValueError as e:
            st.error(str(e))
        else:
            lu2 = pd.concat([lu[lu["tanggal"] != tgl], pd.DataFrame([{
                "user_id": user, "tanggal": tgl, **nilai, "total_harian": total}])], ignore_index=True)
            r2 = hitung.ringkasan(p, lu2, anggaran, peny)
            jenis = "warning" if total > sebelum else "success"
            teks = (f"Tersimpan: {tanggal_id(tgl)} total {rp(total)}. Batas sebelumnya {rp(sebelum)}, "
                    f"batas harian sekarang {rp(_batas(r2))}.")
            if total > sebelum:
                teks += " Pengeluaran hari ini melewati batas, jadi batas hari-hari berikutnya turun."
            tampilan.set_flash(jenis, teks)
            st.rerun()

    st.subheader("Riwayat terakhir")
    if len(lu) == 0:
        st.info("Belum ada catatan.")
        return
    h = lu.sort_values("tanggal", ascending=False).head(10)
    tabel = pd.DataFrame({"Tanggal": h["tanggal"].map(tanggal_id)})
    for k in _komponen_tampil(p):
        tabel[LABEL[k]] = h[k].map(rp).values
    tabel["Total"] = h["total_harian"].map(rp).values
    tampilan.tampilkan_tabel(tabel)
