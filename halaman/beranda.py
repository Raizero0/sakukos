"""Halaman Beranda: ringkasan keadaan uang saku satu pengguna (hero card, kartu angka, pemotongan, grafik mini, tujuan)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

import hitung
import storage
import tampilan
from tampilan import rp, tanggal_id


def _chip_hero(r: dict) -> tuple[str, str]:
    """Teks dan gaya chip status di hero card."""
    s = r["status"]
    if s == "data_kurang":
        return f"ℹ️ Data belum cukup · {r['n_log']} dari {hitung.MIN_HARI_EWMA} hari", "aman"
    if r["periode_selesai"] and s != "alarm":
        return "✅ Periode selesai", "aman"
    if s == "aman":
        return "✅ Aman · uang cukup sampai akhir periode", "aman"
    if s == "waspada":
        return "⚠️ Waspada · kelonggaran tipis", "waspada"
    if r["sisa_dana"] <= 0:
        return "🚨 Peringatan · dana harian sudah habis", "alarm"
    return f"🚨 Peringatan · uang diperkirakan habis {tanggal_id(r['tanggal_habis'])}", "alarm"


def _hero(r: dict) -> None:
    dinamis = r["batas_harian_dinamis"]
    nilai = dinamis if dinamis is not None else r["batas_harian"]
    if r["n_log"] == 0:
        ket = f"Dana harian {rp(r['dana_variabel'])} ÷ {hitung.HARI_PERIODE} hari"
        label = "Batas pengeluaran per hari"
    elif r["sisa_hari"] > 0:
        ket = f"Sisa dana {rp(r['sisa_dana'])} ÷ {r['sisa_hari']} hari tersisa"
        label = "Batas pengeluaran hari ini"
    else:
        ket = f"Periode berakhir · sisa dana {rp(r['sisa_dana'])}"
        label = "Batas pengeluaran per hari"
    chip, gaya = _chip_hero(r)
    ada = r["cukup_data"]
    tampilan.hero(label, rp(max(nilai, 0)) if nilai is not None else "-", ket, chip, gaya, samping=[
        ("Kelonggaran", rp(r["kelonggaran"]) if ada else "–"),
        ("Perkiraan pengeluaran / hari", rp(r["perkiraan_per_hari"]) if ada else "–"),
    ])


def _kpi(r: dict) -> None:
    ada = r["cukup_data"]
    tampilan.grid_kpi([
        tampilan.kpi("👛", "Uang saku", rp(r["uang_saku"]), f"per periode {hitung.HARI_PERIODE} hari"),
        tampilan.kpi("📌", "Tetap / hari", rp(r["tetap_per_hari"]), "sudah dipotong di awal"),
        tampilan.kpi("📊", "EWMA pokok", rp(r["ewma_pokok"]) if ada else "–",
                     "makan, jajan, lainnya / hari" if ada else f"butuh minimal {hitung.MIN_HARI_EWMA} hari catatan"),
        tampilan.kpi("⏳", "Sisa hari", f"{r['sisa_hari']} hari", f"periode berakhir {hitung.HARI_PERIODE} hari"),
    ])


def _kartu_pemotongan(p, r: dict) -> str:
    baris = hitung.rincian_per_hari(p)
    isi, nol = [], []
    for x in baris:
        if x["per_hari"] > 0:
            sub = x["status"] + (f" · {rp(x['nominal'])} {x['siklus']}" if x["nominal"] else "")
            isi.append((x["pos"], sub, rp(x["per_hari"]) + " / hari"))
        else:
            nol.append(f"{x['pos']} ({x['status'].lower()})")
    if nol:
        isi.append(("Tidak dipotong", "; ".join(nol), "Rp0"))
    rows = "".join(
        f'<div class="sk-row{" first" if i == 0 else ""}"><span>{a}<small>{b}</small></span><b>{c}</b></div>'
        for i, (a, b, c) in enumerate(isi))
    saku = r["uang_saku"]
    persen = (r["tetap_per_periode"] / saku * 100) if saku > 0 else 0
    return (f'<div class="sk-card"><h3>Pemotongan uang saku</h3>'
            f'<div class="sk-hint">Pengeluaran tetap dipotong lebih dulu dari uang saku. Sisanya jadi dana pengeluaran harian.</div>'
            f'{rows}<div class="sk-tot"><span>Tetap {hitung.HARI_PERIODE} hari</span><span>{rp(r["tetap_per_periode"])}</span></div>'
            f'{tampilan.bar(persen, tinggi=12)}'
            f'<div class="sk-hint" style="margin:6px 0 0">{persen:.0f}% dari uang saku dipotong di awal · '
            f'dana pengeluaran harian {rp(r["dana_variabel"])} · batas awal {rp(r["batas_harian"])} per hari</div></div>')


def _kartu_grafik(lu: pd.DataFrame, r: dict) -> str:
    if lu.empty:
        return ('<div class="sk-card"><h3>Pengeluaran terakhir</h3>'
                '<div class="sk-hint">Belum ada catatan pengeluaran. Isi dulu di menu Catat Harian.</div></div>')
    akhir = lu.sort_values("tanggal").tail(8)
    nilai = akhir["total_harian"].astype(float).tolist()
    tinggi = max(nilai) if max(nilai) > 0 else 1
    batang = "".join(
        f'<div><i style="height:{max(v / tinggi * 110, 3):.0f}px" title="{rp(v)}"></i><small>{pd.Timestamp(t).day}</small></div>'
        for v, t in zip(nilai, akhir["tanggal"]))
    ewma = f" · EWMA pokok {rp(r['ewma_pokok'])} / hari" if r["cukup_data"] else ""
    return (f'<div class="sk-card"><h3>Pengeluaran {len(nilai)} hari terakhir</h3>'
            f'<div class="sk-hint">Total per hari (angka di bawah = tanggal){ewma}</div>'
            f'<div class="sk-bars">{batang}</div>'
            f'<div class="sk-hint" style="margin:8px 0 0">Grafik lengkap dan prediksi ada di menu Prediksi.</div></div>')


def _kartu_dana(user: str) -> str:
    sal = storage.saldo(user)
    umum = storage.tabungan_umum(user)
    tj = storage.load_tujuan(user)
    kiri = (f'<div class="sk-row first"><span>Dana darurat</span><b>{rp(sal["darurat"])}</b></div>'
            f'<div class="sk-row"><span>Tabungan<small>tabungan umum {rp(umum)}</small></span><b>{rp(sal["tabungan"])}</b></div>')
    if tj.empty:
        goal = '<div class="sk-hint" style="margin-top:12px">Belum ada tujuan tabungan. Buat di menu Tujuan Tabungan.</div>'
    else:
        bagian = []
        for _, t in tj.iterrows():
            if t["target"] > 0:
                pc = min(t["saldo"] / t["target"], 1.0) * 100
                bagian.append(f'<div class="sk-goal"><div class="t"><b>{t["nama"]}</b>'
                              f'<span>{rp(t["saldo"])} / {rp(t["target"])}</span></div>{tampilan.bar(pc)}</div>')
            else:
                bagian.append(f'<div class="sk-goal"><div class="t"><b>{t["nama"]}</b><span>{rp(t["saldo"])}</span></div>'
                              f'{tampilan.bar(100, redup=True)}<small>Tanpa target</small></div>')
        goal = '<div style="margin-top:14px">' + "".join(bagian) + "</div>"
    return ('<div class="sk-card"><h3>Dana darurat, tabungan, dan tujuan</h3>'
            '<div class="sk-hint">Dipisah dari dana pengeluaran harian.</div>' + kiri + goal + "</div>")


def tampil(user: str, profil: pd.DataFrame, log: pd.DataFrame, pos: pd.DataFrame) -> None:
    p = profil[profil["user_id"] == user].iloc[0]
    lu = log[log["user_id"] == user]
    r = hitung.ringkasan(p, lu, storage.anggaran_efektif(user), storage.penyesuaian_dana_variabel(user))

    if r["n_log"]:
        ket = (f"Hari ke-{r['hari_berjalan']} dari {hitung.HARI_PERIODE} · data tercatat sampai "
               f"{tanggal_id(r['tanggal_acuan'])}")
    else:
        ket = f"Mulai {tanggal_id(r['mulai'])} · belum ada catatan pengeluaran"
    tampilan.judul_halaman(f"Halo, {storage.label_pengguna(user, singkat=True)} 👋", ket)

    _hero(r)
    if r["status"] in ("alarm", "waspada", "data_kurang"):
        tampilan.tampilkan_status(r)       # penjelasan lengkap di bawah hero
    _kpi(r)
    tampilan.html('<div class="sk-two">' + _kartu_pemotongan(p, r) + _kartu_grafik(lu, r) + "</div>")
    tampilan.html(_kartu_dana(user))

    if r["cukup_data"]:
        st.caption("Kelonggaran = sisa dana − sisa hari × (EWMA pokok + anggaran fleksibel per hari). "
                   "Negatif berarti uang diperkirakan tidak cukup sampai akhir periode. "
                   "Batas pengeluaran per hari dihitung ulang setiap hari: kalau kemarin boros, batas hari ini turun.")

    with st.expander("Profil pengguna"):
        ringkas = {
            "Kos": hitung.LABEL_STATUS.get(p["kos_status"]), "Listrik": hitung.LABEL_STATUS.get(p["listrik_status"]),
            "Laundry": hitung.LABEL_STATUS.get(p["laundry_status"]),
            "Makan": (f"{int(p['makan_per_hari'])}x sehari, masak (belanja {rp(p['belanja_masak_mingguan'])} per minggu)"
                      if hitung.makan_dipotong_dulu(p) else
                      f"{int(p['makan_per_hari'])}x sehari, {p['makan_mode']} (default {rp(p['harga_makan_default'])} per kali)"),
            "Transport": p["transport_tipe"], "Wifi kos": p["wifi_kosan"],
            "Merokok": p["merokok"] + (f" ({int(p['batang_per_hari'])} batang/hari)" if p["merokok"] == "ya" else ""),
        }
        st.table(pd.DataFrame({"Isi": ringkas}))
