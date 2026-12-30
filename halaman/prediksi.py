"""Halaman Prediksi: EWMA, perkiraan pengeluaran, kelonggaran, dan grafik."""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

import hitung
import storage
import tampilan
from halaman import dana as hal_dana
from tampilan import rp, tanggal_id


def data_grafik(p, log_user: pd.DataFrame, anggaran: dict) -> pd.DataFrame:
    """Satu baris per hari tercatat: total, pokok, EWMA pokok, perkiraan, batas awal."""
    cols = ["tanggal", "total", "pokok", "ewma_pokok", "perkiraan", "batas_awal"]
    if len(log_user) == 0:
        return pd.DataFrame(columns=cols)
    lu = log_user.sort_values("tanggal")
    pokok = hitung.pokok_harian(lu).astype(float).tolist()
    flek = hitung.anggaran_fleksibel_per_hari(p, anggaran)
    ew = [hitung.ewma(pokok[: i + 1]) for i in range(len(pokok))]
    batas = hitung.potongan(p)["batas_harian"]
    return pd.DataFrame({
        "tanggal": pd.to_datetime(lu["tanggal"]).values,
        "total": lu["total_harian"].astype(float).values,
        "pokok": pokok,
        "ewma_pokok": ew,
        "perkiraan": [e + flek for e in ew],
        "batas_awal": batas,
    })


def _chart(df: pd.DataFrame, cukup: bool):
    dasar = alt.Chart(df).encode(x=alt.X("tanggal:T", title="Tanggal", axis=alt.Axis(format="%d %b", tickCount="day", labelOverlap=True)))
    tip = [alt.Tooltip("tanggal:T", title="Tanggal", format="%d %b %Y"),
           alt.Tooltip("total:Q", title="Total", format=",.0f")]
    lapis = [dasar.mark_bar(color="#9DB2D6", size=10).encode(y=alt.Y("total:Q", title="Rp per hari"), tooltip=tip)]
    if cukup:
        lapis.append(dasar.mark_line(color="#2563EB", strokeWidth=2.5, point=True).encode(
            y="perkiraan:Q", tooltip=[alt.Tooltip("tanggal:T", title="Tanggal", format="%d %b %Y"),
                                      alt.Tooltip("perkiraan:Q", title="Perkiraan", format=",.0f")]))
    lapis.append(alt.Chart(df).mark_rule(color="#F59E0B", strokeDash=[6, 4], strokeWidth=2).encode(
        y="mean(batas_awal):Q"))
    return alt.layer(*lapis).properties(height=340)


def tampil(user: str, profil: pd.DataFrame, log: pd.DataFrame, pos: pd.DataFrame) -> None:
    p = profil[profil["user_id"] == user].iloc[0]
    lu = log[log["user_id"] == user]
    anggaran = storage.anggaran_efektif(user)
    r = hitung.ringkasan(p, lu, anggaran, storage.penyesuaian_dana_variabel(user))

    st.title("Prediksi")
    st.caption(f"Pengguna **{storage.label_pengguna(user)}** · prediksi memakai EWMA (α = {hitung.ALPHA}) dari pengeluaran pokok.")
    if r["n_log"] == 0:
        st.info("Belum ada catatan pengeluaran. Isi dulu di menu Catat Harian.")
        return

    tampilan.tampilkan_status(r)
    df = data_grafik(p, lu, anggaran)
    tampilan.tampilkan_chart(_chart(df, r["cukup_data"]))
    st.markdown(
        '<div class="legenda"><span class="kotak" style="background:#9DB2D6"></span>Pengeluaran per hari'
        + ('<span class="kotak" style="background:#2563EB"></span>Perkiraan (EWMA pokok + fleksibel)'
           if r["cukup_data"] else "")
        + '<span class="kotak" style="background:#F59E0B"></span>Batas awal per hari</div>',
        unsafe_allow_html=True)
    if not r["cukup_data"]:
        st.caption(f"Garis perkiraan muncul setelah minimal {hitung.MIN_HARI_EWMA} hari tercatat.")
        return

    a = st.columns(4)
    a[0].metric("EWMA pokok / hari", rp(r["ewma_pokok"]))
    a[1].metric("Fleksibel / hari", rp(r["fleksibel_per_hari"]))
    a[2].metric("Perkiraan / hari", rp(r["perkiraan_per_hari"]))
    a[3].metric("Batas awal / hari", rp(r["batas_harian"]))
    b = st.columns(4)
    b[0].metric("Sisa dana", rp(r["sisa_dana"]))
    b[1].metric("Sisa hari", f"{r['sisa_hari']} hari")
    b[2].metric("Kebutuhan", rp(r["kebutuhan"]))
    b[3].metric("Kelonggaran", rp(r["kelonggaran"]))
    if (not r["periode_selesai"] and r["hari_bertahan"] is not None and r["status"] == "alarm"
            and r["tanggal_habis"] is not None):
        c = st.columns(2)
        c[0].metric("Dana bertahan", f"{r['hari_bertahan']:.0f} hari")
        c[1].metric("Perkiraan habis", tanggal_id(r["tanggal_habis"]))

    with st.expander("Cara menghitung"):
        st.markdown(
            f"- **EWMA** = {hitung.ALPHA} × pengeluaran pokok hari ini + {1 - hitung.ALPHA:.1f} × EWMA kemarin. "
            "Hari terbaru lebih berpengaruh.\n"
            "- **Perkiraan per hari** = EWMA pokok + anggaran fleksibel per hari.\n"
            "- **Kebutuhan** = sisa hari × perkiraan per hari.\n"
            "- **Kelonggaran** = sisa dana − kebutuhan. Negatif berarti alarm, "
            f"di bawah {hitung.WASPADA_RASIO:.0%} dari kebutuhan berarti waspada.")

    if r["status"] == "alarm" and (r["kekurangan"] or 0) > 0:
        sal = storage.saldo(user)
        s = hitung.saran_tutup_kekurangan(r["kekurangan"], sal["darurat"], storage.tabungan_umum(user))
        st.subheader("Saran menutup kekurangan")
        bagian = []
        if s["darurat"] > 0:
            bagian.append(f"dana darurat {rp(s['darurat'])}")
        if s["tabungan"] > 0:
            bagian.append(f"tabungan {rp(s['tabungan'])}")
        teks = f"Kekurangan sekitar {rp(r['kekurangan'])}."
        if bagian:
            teks += " Bisa ditutup dari " + ", lalu ".join(bagian) + " (darurat dulu, tabungan terakhir)."
        if s["belum_tertutup"] > 0:
            teks += f" Sisa {rp(s['belum_tertutup'])} belum tertutup saldo, pertimbangkan mengurangi pengeluaran."
        st.info(teks)
        akun = "darurat" if s["darurat"] > 0 else "tabungan"
        jumlah = s["darurat"] if s["darurat"] > 0 else s["tabungan"]
        if jumlah > 0:
            st.button("Buka menu Dana untuk menarik dana", type="primary", key="pr_ke_dana",
                      on_click=hal_dana.buka_menu_dana, args=(user, akun, jumlah))
