"""
SakuKos - elemen tampilan yang dipakai bersama oleh semua halaman
(format Rupiah dan tanggal, kotak status, pesan sementara, grafik, tabel).
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import hitung

WARNA = {"utama": "#1F3864", "aman": "#16A34A", "waspada": "#F59E0B", "alarm": "#DC2626", "info": "#2563EB"}
STATUS = {  # warna garis, warna latar, ikon, judul
    "aman": ("#16A34A", "#F0FDF4", "✅", "Aman"),
    "waspada": ("#F59E0B", "#FFFBEB", "⚠️", "Waspada"),
    "alarm": ("#DC2626", "#FEF2F2", "🚨", "Peringatan"),
    "data_kurang": ("#2563EB", "#EFF6FF", "ℹ️", "Data belum cukup"),
}
BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


# --------------------------------------------------------------------------- kunci widget
def prefix(nama: str, *bagian) -> str:
    """
    Awalan kunci widget: nama_gen_bagian_..._ .
    Widget Streamlit di browser mengingat nilainya walau kuncinya dihapus dari session_state, jadi
    "reset form" dilakukan dengan mengganti kunci (gen naik saat reset data, bagian berisi pengguna/versi).
    """
    return "_".join([nama, str(st.session_state.get("gen", 0)), *[str(b) for b in bagian]]) + "_"


def naik(kunci: str) -> int:
    """Naikkan penghitung versi (kunci biasa, bukan widget) dan kembalikan nilai barunya."""
    st.session_state[kunci] = st.session_state.get(kunci, 0) + 1
    return st.session_state[kunci]


# --------------------------------------------------------------------------- format
def rp(x) -> str:
    """Format Rupiah: 1234567 -> Rp1.234.567 (negatif: -Rp18.714)."""
    if x is None or x != x:
        return "-"
    x = round(float(x))
    return ("-" if x < 0 else "") + "Rp" + f"{abs(x):,}".replace(",", ".")


def tanggal_id(t) -> str:
    """Format tanggal: 10 Nov 2026."""
    if t is None or t != t:
        return "-"
    t = pd.Timestamp(t)
    return f"{t.day} {BULAN[t.month - 1]} {t.year}"


# --------------------------------------------------------------------------- gaya
CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
:root{--ink:#1B1F3B;--mut:#6B7194;--line:#E8EAF5;--bg:#F6F7FC;--ind:#4F5BD5;--ind2:#7C86F0;--indl:#EEF0FE;
--ok:#16A34A;--okl:#E8F7EE;--warn:#D97706;--warnl:#FEF3C7;--bad:#DC2626;--badl:#FDECEC}
.stApp,.stApp p,.stApp label,.stApp input,.stApp textarea,.stApp button,.stApp h1,.stApp h2,.stApp h3,.stApp td,.stApp th,
.stApp [data-testid="stMarkdownContainer"],.stApp [data-baseweb]{font-family:Inter,'Segoe UI',system-ui,-apple-system,sans-serif}
/* ikon Material harus tetap memakai fontnya sendiri */
.stApp [data-testid="stIconMaterial"],.stApp .material-symbols-rounded{font-family:"Material Symbols Rounded"!important}
.stApp{background:var(--bg);color:var(--ink)}
[data-testid="stHeader"]{background:transparent}
.block-container{padding-top:2.2rem;padding-bottom:4rem;max-width:1180px}
h1{font-weight:800!important;letter-spacing:-.02em;color:var(--ink)!important;font-size:1.9rem!important}
h2,h3{font-weight:700!important;color:var(--ink)!important;letter-spacing:-.01em}
[data-testid="stCaptionContainer"],.stCaption{color:var(--mut)}
/* kartu: metric dan container bergaris */
[data-testid="stMetric"]{background:#fff;border:1px solid var(--line);border-radius:18px;padding:16px 18px;
  box-shadow:0 2px 10px rgba(30,35,80,.04)}
[data-testid="stMetricLabel"]{color:var(--mut)}
[data-testid="stMetricValue"]{font-weight:800;letter-spacing:-.02em;color:var(--ink);font-size:1.5rem}
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {border-radius:18px}
div[data-testid="stVerticalBlockBorderWrapper"]{border-color:var(--line)!important;border-radius:18px!important;background:#fff;
  box-shadow:0 2px 10px rgba(30,35,80,.04)}
[data-testid="stExpander"]{border:1px solid var(--line)!important;border-radius:14px!important;background:#fff}
[data-testid="stAlert"]{border-radius:14px}
h2{font-size:1.35rem!important}
[data-testid="stMain"] h3{font-size:1.2rem!important}
[data-testid="stCaptionContainer"],[data-testid="stCaptionContainer"] p{color:var(--mut)!important;opacity:1!important}
[data-testid="stMetricValue"]{font-size:clamp(1.05rem,1.7vw,1.5rem)!important}
[data-testid="stMetricValue"],[data-testid="stMetricValue"]>div,[data-testid="stMetricLabel"] p,[data-testid="stMetricLabel"]>div{
  white-space:normal!important;overflow:visible!important;text-overflow:clip!important;word-break:break-word}
[data-testid="stTable"]{overflow-x:auto}
[data-testid="stMain"] [data-testid="stElementContainer"]:has(> [data-testid="stCheckbox"]){width:100%!important}
[data-testid="stMain"] [data-testid="stCheckbox"]{width:100%!important;box-sizing:border-box;background:#fff;border:1px solid var(--line);border-radius:14px;padding:10px 14px;margin-bottom:4px}
[data-testid="stMain"] [data-testid="stCheckbox"]:has(input:checked){border-color:var(--ind2);background:#F8F9FF}
/* tombol */
.stButton>button,[data-testid^="stBaseButton"]{border-radius:12px;font-weight:600;padding:.55rem 1.1rem}
button[data-testid="stBaseButton-primary"]{background:var(--ind);border-color:var(--ind);color:#fff}
button[data-testid="stBaseButton-primary"]:hover{background:#3F4AC0;border-color:#3F4AC0}
button[data-testid="stBaseButton-secondary"]{border-color:var(--line);color:var(--ind);background:#fff}
button[data-testid="stBaseButton-secondary"]:hover{border-color:var(--ind2);color:var(--ind)}
[data-baseweb="input"],[data-baseweb="select"]>div,[data-baseweb="textarea"]{border-radius:12px!important}
[data-testid="stProgress"] [role="progressbar"]>div{background:linear-gradient(90deg,var(--ind),var(--ind2))}
/* sidebar */
[data-testid="stSidebar"]{background:#fff;border-right:1px solid var(--line)}
[data-testid="stSidebar"] [data-testid="stRadio"]>label{display:none}
[data-testid="stSidebar"] [data-testid="stRadioGroup"]{gap:2px}
[data-testid="stSidebar"] [data-testid="stRadioGroup"]>div{position:relative;margin:0;width:100%}
[data-testid="stSidebar"] [data-testid="stRadioOption"]{padding:9px 12px;border-radius:12px;cursor:pointer;margin:0;width:100%;display:flex;box-sizing:border-box}
[data-testid="stSidebar"] [data-testid="stRadioOption"]>div{width:100%}
[data-testid="stSidebar"] [data-testid="stRadioOption"]>div>div:first-child{display:none}
[data-testid="stSidebar"] [data-testid="stRadioOption"] p{font-weight:500;color:#454A72}
[data-testid="stSidebar"] [data-testid="stRadioOption"]:hover{background:#F4F5FD}
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"]{background:var(--indl)}
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] p{color:var(--ind);font-weight:700}
[data-testid="stSidebar"] [data-testid="stRadioGroup"]>div:nth-child(1),[data-testid="stSidebar"] [data-testid="stRadioGroup"]>div:nth-child(3),
[data-testid="stSidebar"] [data-testid="stRadioGroup"]>div:nth-child(5),[data-testid="stSidebar"] [data-testid="stRadioGroup"]>div:nth-child(7){margin-top:24px}
[data-testid="stSidebar"] [data-testid="stRadioGroup"]>div:nth-child(1)::before,[data-testid="stSidebar"] [data-testid="stRadioGroup"]>div:nth-child(3)::before,
[data-testid="stSidebar"] [data-testid="stRadioGroup"]>div:nth-child(5)::before,[data-testid="stSidebar"] [data-testid="stRadioGroup"]>div:nth-child(7)::before{
  position:absolute;top:-20px;left:12px;font-size:11px;letter-spacing:.08em;color:#9AA0C3;font-weight:700}
[data-testid="stSidebar"] [data-testid="stRadioGroup"]>div:nth-child(1)::before{content:"UTAMA"}
[data-testid="stSidebar"] [data-testid="stRadioGroup"]>div:nth-child(3)::before{content:"ANALISIS"}
[data-testid="stSidebar"] [data-testid="stRadioGroup"]>div:nth-child(5)::before{content:"DANA"}
[data-testid="stSidebar"] [data-testid="stRadioGroup"]>div:nth-child(7)::before{content:"AKUN"}
.sk-logo{display:flex;align-items:center;gap:10px;font-weight:800;font-size:1.3rem;color:var(--ind);margin:4px 0 2px}
.sk-logo i{width:34px;height:34px;border-radius:10px;background:linear-gradient(135deg,var(--ind),var(--ind2));
  display:grid;place-items:center;font-style:normal;font-size:18px}
.sk-tag{font-size:12px;color:var(--mut);margin-bottom:6px}
/* komponen */
.kotak-status{border-left:6px solid;border-radius:14px;padding:14px 18px;margin:6px 0 14px 0;color:#1F2937}
.kotak-status b{font-size:1.05rem}
.legenda span.kotak{display:inline-block;width:12px;height:12px;border-radius:3px;margin:0 6px 0 14px;vertical-align:middle}
.sk-sub{color:var(--mut);margin:-6px 0 18px;font-size:14px}
.sk-hero{background:linear-gradient(135deg,#4F5BD5 0%,#6C74E8 60%,#8A91F2 100%);color:#fff;border-radius:22px;padding:26px 28px;
  display:flex;justify-content:space-between;gap:20px;box-shadow:0 12px 30px rgba(79,91,213,.28);margin:0 0 18px 0}
.sk-hero .lab{opacity:.88;font-size:14px;font-weight:500}
.sk-hero .big{font-size:46px;font-weight:800;letter-spacing:-.03em;margin:4px 0;line-height:1.1}
.sk-hero .cap{opacity:.92;font-size:14px}
.sk-chip{display:inline-flex;gap:6px;align-items:center;padding:6px 12px;border-radius:999px;font-weight:700;font-size:13px;margin-top:14px;
  background:rgba(255,255,255,.2);color:#fff}
.sk-chip.alarm{background:#DC2626}.sk-chip.waspada{background:#F59E0B;color:#3A2400}
.sk-hs{display:flex;flex-direction:column;gap:12px;min-width:220px;justify-content:center}
.sk-hs div{background:rgba(255,255,255,.14);border-radius:14px;padding:10px 14px}
.sk-hs small{display:block;opacity:.85;font-size:12px}.sk-hs b{font-size:18px}
.sk-grid4{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:18px}
.sk-card{background:#fff;border:1px solid var(--line);border-radius:18px;padding:18px 20px;box-shadow:0 2px 10px rgba(30,35,80,.04);margin-bottom:14px}
.sk-kpi small{color:var(--mut);font-size:13px;display:flex;gap:8px;align-items:center}
.sk-kpi b{display:block;font-size:24px;font-weight:800;margin-top:6px;letter-spacing:-.02em}
.sk-kpi em{font-style:normal;font-size:12px;color:var(--mut);display:block;line-height:1.4;margin-top:4px}
.sk-ic{width:28px;height:28px;border-radius:9px;display:inline-grid;place-items:center;background:var(--indl);font-size:14px}
.sk-card h3{font-size:16px;margin:0 0 4px 0;padding:0}
.sk-hint{color:var(--mut);font-size:13px;margin-bottom:12px}
.sk-row{display:flex;justify-content:space-between;align-items:center;padding:9px 0;border-top:1px solid var(--line);font-size:14px;gap:12px}
.sk-row.first{border-top:0}
.sk-row small{color:var(--mut);display:block;font-size:12px}
.sk-bar{height:8px;border-radius:99px;background:var(--indl);overflow:hidden;margin-top:6px}
.sk-bar i{display:block;height:100%;background:linear-gradient(90deg,var(--ind),var(--ind2));border-radius:99px}
.sk-tot{display:flex;justify-content:space-between;font-weight:700;padding-top:12px;border-top:2px solid var(--line);margin-top:6px}
.sk-goal{margin-bottom:14px}.sk-goal .t{display:flex;justify-content:space-between;font-size:14px;gap:10px;flex-wrap:wrap}
.sk-goal small{color:var(--mut);font-size:12px}
.sk-bars{display:flex;gap:6px;height:140px;align-items:flex-end;border-bottom:1px solid var(--line);padding-bottom:6px}
.sk-bars>div{flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;gap:4px}
.sk-bars i{width:100%;max-width:26px;background:linear-gradient(180deg,#7C86F0,#4F5BD5);border-radius:6px 6px 3px 3px;display:block}
.sk-bars small{color:#9AA0C3;font-size:11px}
.sk-step{display:flex;gap:10px;margin:2px 0 20px;flex-wrap:wrap}
.sk-st{display:flex;align-items:center;gap:8px;padding:8px 14px;border-radius:999px;background:#fff;border:1px solid var(--line);font-weight:600;font-size:13px;color:var(--mut)}
.sk-st b{width:22px;height:22px;border-radius:50%;display:grid;place-items:center;background:var(--line);font-size:12px}
.sk-st.done{color:var(--ok)}.sk-st.done b{background:var(--okl)}
.sk-st.on{background:var(--ind);color:#fff;border-color:var(--ind)}.sk-st.on b{background:rgba(255,255,255,.25)}
.sk-two{display:grid;grid-template-columns:1.25fr 1fr;gap:14px}
@media(max-width:900px){.sk-grid4{grid-template-columns:1fr 1fr}.sk-two{grid-template-columns:1fr}}
@media(max-width:640px){
 .block-container{padding:3.4rem 1rem 3rem}
 h1{font-size:1.5rem!important}
 .sk-hero{flex-direction:column;padding:20px}.sk-hero .big{font-size:38px}
 .sk-hs{flex-direction:row;min-width:0}.sk-hs div{flex:1}
 .sk-card{padding:16px}
}
"""


def pasang_gaya() -> None:
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


# --------------------------------------------------------------------------- komponen kartu (HTML)
def html(teks: str) -> None:
    """Tampilkan HTML. Dibersihkan dari spasi awal dan baris kosong agar tidak dianggap blok kode oleh Markdown."""
    st.markdown("\n".join(b.strip() for b in teks.splitlines() if b.strip()), unsafe_allow_html=True)


def judul_halaman(judul: str, keterangan: str = "") -> None:
    st.title(judul)
    if keterangan:
        st.markdown(f'<div class="sk-sub">{keterangan}</div>', unsafe_allow_html=True)


def hero(label: str, nilai: str, keterangan: str, chip: str, status: str = "aman", samping: list | None = None) -> None:
    sisi = "".join(f"<div><small>{a}</small><b>{b}</b></div>" for a, b in (samping or []))
    html(f"""<div class="sk-hero"><div><div class="lab">{label}</div><div class="big">{nilai}</div>
    <div class="cap">{keterangan}</div><span class="sk-chip {status}">{chip}</span></div>
    <div class="sk-hs">{sisi}</div></div>""")


def kpi(ikon: str, label: str, nilai: str, ket: str = "") -> str:
    return (f'<div class="sk-card sk-kpi" style="margin:0"><small><span class="sk-ic">{ikon}</span>{label}</small>'
            f'<b>{nilai}</b><em>{ket}</em></div>')


def grid_kpi(daftar: list[str]) -> None:
    html('<div class="sk-grid4">' + "".join(daftar) + "</div>")


def bar(persen: float, redup: bool = False, tinggi: int = 8) -> str:
    p = max(0.0, min(float(persen), 100.0))
    gaya = " opacity:.4;" if redup else ""
    return f'<div class="sk-bar" style="height:{tinggi}px"><i style="width:{p:.0f}%;{gaya}"></i></div>'


def kotak_status(status: str, judul: str, isi: str) -> None:
    garis, latar, ikon, _ = STATUS[status]
    st.markdown(
        f'<div class="kotak-status" style="border-left-color:{garis};background:{latar}">'
        f"<b>{ikon} {judul}</b><br>{isi}</div>",
        unsafe_allow_html=True,
    )


def _sebelum_akhir(hari) -> str:
    if hari is None or hari != hari or hari < 1:
        return "kurang dari 1 hari sebelum periode berakhir"
    return f"sekitar {hari:.0f} hari sebelum periode berakhir"


def tampilkan_status(r: dict) -> None:
    """Kotak status (aman, waspada, peringatan, data belum cukup) dari hasil hitung.ringkasan."""
    s = r["status"]
    if s == "data_kurang":
        if r["n_log"] == 0:
            patokan = r["batas_harian"]
        else:
            patokan = r["batas_harian_dinamis"] if r["batas_harian_dinamis"] is not None else r["batas_harian"]
        kotak_status("data_kurang", "Data belum cukup",
                     f"Baru ada <b>{r['n_log']} hari</b> catatan. Prediksi membutuhkan minimal "
                     f"{hitung.MIN_HARI_EWMA} hari. Untuk sementara, patokan pengeluaran harian kamu: "
                     f"<b>{rp(patokan)} per hari</b>.")
    elif r["periode_selesai"] and s != "alarm":
        kotak_status("aman", "Periode selesai", f"Periode {hitung.HARI_PERIODE} hari sudah berakhir. "
                     f"Sisa dana pengeluaran harian: <b>{rp(r['sisa_dana'])}</b>.")
    elif s == "aman":
        kotak_status("aman", "Aman", f"Uang diperkirakan cukup sampai akhir periode. "
                     f"Kelonggaran: <b>{rp(r['kelonggaran'])}</b>.")
    elif s == "waspada":
        kotak_status("waspada", "Waspada", f"Uang masih cukup, tetapi kelonggaran tipis: <b>{rp(r['kelonggaran'])}</b>. "
                     "Pantau pengeluaran harian.")
    else:  # alarm
        if r["sisa_dana"] <= 0:
            kotak_status("alarm", "Peringatan",
                         f"Dana pengeluaran harian sudah habis (sisa <b>{rp(r['sisa_dana'])}</b>).")
        else:
            kotak_status("alarm", "Peringatan",
                         f"Uang diperkirakan habis sekitar <b>{tanggal_id(r['tanggal_habis'])}</b> "
                         f"({_sebelum_akhir(r['hari_sebelum_akhir'])}). "
                         f"Kekurangan sekitar <b>{rp(r['kekurangan'])}</b>.")


# --------------------------------------------------------------------------- pesan sementara
def set_flash(jenis: str, teks: str) -> None:
    """Simpan pesan untuk ditampilkan sekali setelah halaman dimuat ulang (jenis: success, info, warning, error)."""
    st.session_state["_flash"] = (jenis, teks)


def tampilkan_flash() -> None:
    pesan = st.session_state.pop("_flash", None)
    if pesan:
        jenis, teks = pesan
        getattr(st, jenis, st.info)(teks)


# --------------------------------------------------------------------------- tabel dan grafik
def rincian_df(p) -> pd.DataFrame:
    """Tabel rincian pengeluaran tetap per pos (status, nominal, siklus, Rp per hari)."""
    return pd.DataFrame([{
        "Pos": x["pos"], "Pilihan": x["status"],
        "Nominal": rp(x["nominal"]) if x["nominal"] else "–",
        "Siklus": "–" if x["siklus"] == "-" else x["siklus"],
        "Per hari": rp(x["per_hari"]),
    } for x in hitung.rincian_per_hari(p)])


def tampilkan_tabel(df: pd.DataFrame) -> None:
    """Tabel selebar halaman, tanpa nomor baris. Aman untuk versi Streamlit lama maupun baru."""
    try:
        st.dataframe(df, hide_index=True, width="stretch")
    except Exception:  # versi lama
        st.dataframe(df, hide_index=True, use_container_width=True)


def tampilkan_chart(chart) -> None:
    try:
        st.altair_chart(chart, width="stretch")
    except Exception:  # versi lama
        st.altair_chart(chart, use_container_width=True)


def placeholder(judul: str, paket: str, isi: str) -> None:
    st.title(judul)
    st.info(f"Halaman ini dikerjakan di **{paket}**.\n\n{isi}")


def stepper(langkah: list[str], aktif: int) -> None:
    """Penunjuk langkah berbentuk pil: selesai (hijau), sedang berjalan (indigo), belum (abu)."""
    bagian = []
    for i, nama in enumerate(langkah, 1):
        if i < aktif:
            bagian.append(f'<div class="sk-st done"><b>✓</b>{nama}</div>')
        elif i == aktif:
            bagian.append(f'<div class="sk-st on"><b>{i}</b>{nama}</div>')
        else:
            bagian.append(f'<div class="sk-st"><b>{i}</b>{nama}</div>')
    html('<div class="sk-step">' + "".join(bagian) + "</div>")
