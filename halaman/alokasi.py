"""
Halaman Alokasi (3 langkah, ada tombol Kembali dan Lanjut):
  1. Atur anggaran fleksibel (fotokopi, hiburan, rokok) -> kelonggaran dihitung ulang
  2. Bagi kelonggaran ke dana darurat, tabungan, dan pos fleksibel (persen)
  3. Hasil: pos fleksibel dipilih dengan greedy (prioritas / biaya)
Hasil alokasi hanya rencana, belum mengubah saldo (setor ke saldo dikerjakan di menu Dana, Paket 4).
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import hitung
import storage
import tampilan
from halaman import dana as hal_dana
from tampilan import rp

LANGKAH = ["Anggaran fleksibel", "Bagi kelonggaran", "Hasil"]


def _sinkron(user: str) -> None:
    if st.session_state.get("al_user") != user:
        st.session_state["al_user"] = user
        st.session_state["al_langkah"] = 1
        st.session_state.pop("al_rencana", None)
        st.session_state.pop("al_custom", None)


def _k(user: str) -> str:
    return tampilan.prefix("al", user)


def _ke(n: int) -> None:
    st.session_state["al_langkah"] = n


def _penunjuk(n: int) -> None:
    tampilan.stepper(LANGKAH, n)


def _hitung(p, lu, anggaran, user):
    return hitung.ringkasan(p, lu, anggaran, storage.penyesuaian_dana_variabel(user))


def _kartu_kelonggaran(r: dict) -> None:
    a, b, c = st.columns(3)
    a.metric("Sisa dana", rp(r["sisa_dana"]))
    b.metric("Kebutuhan sampai akhir periode", rp(r["kebutuhan"]))
    c.metric("Kelonggaran", rp(r["kelonggaran"]))


def _setor(user: str, darurat: float, tabungan: float) -> None:
    try:
        if darurat > 0:
            storage.catat_dana(user, "setor", "darurat", darurat, "", "Dari alokasi")
        if tabungan > 0:
            storage.setor_tabungan(user, tabungan, "Dari alokasi", "otomatis")   # dibagi ke tujuan menurut persen
    except ValueError as e:
        tampilan.set_flash("error", str(e))
        return
    ada_tujuan = len(storage.load_tujuan(user)) > 0
    tampilan.set_flash("success", f"Tersetor: dana darurat {rp(darurat)} dan tabungan {rp(tabungan)}"
                                  f"{' (dibagi ke tujuan tabungan menurut persen)' if ada_tujuan and tabungan > 0 else ''}. "
                                  "Lihat saldo dan riwayat di menu Dana.")
    st.session_state["al_langkah"] = 1


# --------------------------------------------------------------------------- langkah 1
def _langkah1(user: str, p, lu: pd.DataFrame, r_simpan: dict) -> None:
    ang = storage.load_anggaran(user)
    st.subheader("1. Anggaran fleksibel")
    st.caption("Pos fleksibel adalah pengeluaran yang boleh diatur. Isi 0 kalau tidak ingin menganggarkannya. "
               "Anggaran ini ikut dihitung dalam perkiraan pengeluaran harian.")
    c1, c2 = st.columns(2)
    with c1:
        fk = st.number_input("Fotokopi dan tugas per minggu (Rp)", min_value=0, value=int(ang["fotokopi_mingguan"]),
                             step=5_000, key=_k(user) + "fotokopi")
    with c2:
        hb = st.number_input("Hiburan per minggu (Rp)", min_value=0, value=int(ang["hiburan_mingguan"]),
                             step=10_000, key=_k(user) + "hiburan")
    rokok = float(p["batas_rokok_harian"]) if p["merokok"] == "ya" else 0.0
    if p["merokok"] == "ya":
        st.caption(f"Rokok: batas {rp(rokok)} per hari (diatur di menu Profil).")
    draft = {"fotokopi_mingguan": float(fk), "hiburan_mingguan": float(hb)}
    pos_total = storage.pos_total(user)
    flek = hitung.anggaran_fleksibel_per_hari(p, {**draft, "pos_total": pos_total})
    st.info(f"Anggaran fleksibel total: **{rp(flek)} per hari** "
            f"((fotokopi + hiburan) ÷ 7{' + rokok' if rokok else ''}{' + pos pilihan ÷ 30' if pos_total else ''}).")
    if pos_total:
        st.caption(f"Pos pilihan tersimpan: {rp(pos_total)} per periode (diatur di langkah 3).")

    r = _hitung(p, lu, {**draft, "pos_total": pos_total}, user)
    st.markdown("**Kelonggaran dengan anggaran ini**")
    _kartu_kelonggaran(r)
    tampilan.tampilkan_status(r)

    tersimpan = draft == {k: float(v) for k, v in ang.items()}
    st.button("Lanjut", type="primary", key="al_lanjut1",
              on_click=lambda: (storage.simpan_anggaran(user, fk, hb), _ke(2)))
    if not tersimpan:
        st.caption("Anggaran akan tersimpan saat menekan Lanjut.")


# --------------------------------------------------------------------------- langkah 2
def _langkah2(user: str, p, lu: pd.DataFrame, pos: pd.DataFrame) -> None:
    r = _hitung(p, lu, storage.anggaran_efektif(user), user)
    st.subheader("2. Bagi kelonggaran")
    _kartu_kelonggaran(r)
    kel = r["kelonggaran"]
    if kel <= 0:
        st.error("Belum ada kelonggaran untuk dialokasikan. Uang diperkirakan tidak cukup sampai akhir periode. "
                 "Kurangi anggaran fleksibel di langkah 1, atau lihat saran di menu Prediksi.")
        st.button("Kembali", key="al_kembali2", on_click=_ke, args=(1,))
        return

    st.caption("Geser persen untuk dana darurat dan tabungan. Sisanya otomatis menjadi pos fleksibel, jadi total selalu 100%.")
    awal_d, awal_t = st.session_state.get("al_rencana", (40, 30))
    kt = _k(user) + "persen_tabungan"
    c1, c2 = st.columns(2)
    with c1:
        pd_ = st.slider("Dana darurat (%)", 0, 100, awal_d, 5, key=_k(user) + "persen_darurat")
    with c2:
        if st.session_state.get(kt, 0) > 100 - pd_:      # batas atas slider turun saat darurat naik
            st.session_state[kt] = 100 - pd_
        pt = st.slider("Tabungan (%)", 0, 100 - pd_, min(awal_t, 100 - pd_), 5, key=kt)
    st.session_state["al_rencana"] = (pd_, pt)           # disimpan di luar widget agar tidak hilang di langkah 3
    pf = 100 - pd_ - pt
    a = hitung.alokasi(kel, pd_, pt, pf)
    m = st.columns(3)
    m[0].metric(f"Dana darurat ({pd_}%)", rp(a["darurat"]))
    m[1].metric(f"Tabungan ({pt}%)", rp(a["tabungan"]))
    m[2].metric(f"Pos fleksibel ({pf}%)", rp(a["fleksibel"]))
    st.caption(f"Total {rp(a['total'])} = kelonggaran.")

    k1, k2, _ = st.columns([1, 1, 4])
    k1.button("Kembali", key="al_kembali2", on_click=_ke, args=(1,))
    k2.button("Lanjut", type="primary", key="al_lanjut2", on_click=_ke, args=(3,))


# --------------------------------------------------------------------------- pos fleksibel pilihan
def _simpan_pos(user: str, terpilih: list[dict]) -> None:
    try:
        storage.simpan_pos_pilihan(user, terpilih)
    except ValueError as e:
        tampilan.set_flash("error", str(e))
        return
    st.session_state.pop("al_custom", None)
    total = sum(x["biaya"] for x in terpilih)
    tampilan.set_flash("success", f"Pilihan pos tersimpan ({len(terpilih)} pos, {rp(total)} per periode). "
                                  f"Biayanya dihitung dalam anggaran fleksibel (sekitar {rp(total / hitung.HARI_PERIODE)} per hari).")
    st.session_state["al_langkah"] = 1


def _tambah_custom(user: str, nama: str, biaya: float, prioritas: int) -> None:
    nama = (nama or "").strip()
    if not nama:
        tampilan.set_flash("error", "Nama pos tidak boleh kosong.")
        return
    if biaya <= 0:
        tampilan.set_flash("error", "Biaya pos harus lebih dari 0.")
        return
    lst = st.session_state.setdefault("al_custom", [])
    saved = storage.load_pos_pilihan(user)
    ada = {x["pos_id"] for x in lst} | (set(saved["pos_id"]) if saved is not None else set())
    n = 1
    while f"K{n:03d}" in ada:
        n += 1
    lst.append({"pos_id": f"K{n:03d}", "nama_pos": nama, "kategori": "kustom", "biaya": float(biaya),
                "prioritas": float(prioritas)})
    tampilan.naik("al_fver")                        # form tambah dikosongkan


def _bagian_pos(user: str, pos: pd.DataFrame, g: dict, dana_fleksibel: float) -> None:
    st.markdown("**Pos fleksibel**")
    saved = storage.load_pos_pilihan(user)
    rekom = [x["pos_id"] for x in g["pilihan"]]
    if saved is None:
        st.caption("Tanda centang awal = rekomendasi greedy (prioritas ÷ biaya terbesar, selama masih muat di dana pos fleksibel). "
                   "Kamu boleh menambah atau menghapus centang, atau menambah pos sendiri.")
        awal = set(rekom)
        sig = "rek" + "-".join(rekom)
    else:
        st.caption("Ini pilihan pos yang pernah kamu simpan. Rekomendasi greedy untuk dana sekarang ditandai ⭐.")
        awal = set(saved["pos_id"])
        sig = "simpan"
    # semua pilihan = pos bawaan + pos sendiri yang tersimpan + pos sendiri yang baru ditambah (belum disimpan)
    opsi = [{"pos_id": r["pos_id"], "nama_pos": r["nama_pos"], "kategori": r["kategori"],
             "biaya": float(r["biaya"]), "prioritas": float(r["prioritas"])} for _, r in pos.iterrows()]
    if saved is not None:
        opsi += [r for r in saved.to_dict("records") if r["pos_id"].startswith("K")]
    baru_ids = set()
    for x in st.session_state.get("al_custom", []):
        opsi.append(x)
        baru_ids.add(x["pos_id"])
    awal |= baru_ids                                     # pos yang baru ditambah langsung tercentang

    k = tampilan.prefix("alp", user) + sig + "_"
    terpilih = []
    for x in opsi:
        tanda = " ⭐" if x["pos_id"] in rekom and saved is not None else ""
        label = f"{x['nama_pos']}{tanda} · {rp(x['biaya'])} · prioritas {int(x['prioritas'])}"
        if st.checkbox(label, value=x["pos_id"] in awal, key=k + "pos_" + x["pos_id"]):
            terpilih.append(x)

    total = sum(x["biaya"] for x in terpilih)
    m = st.columns(3)
    m[0].metric("Dana pos fleksibel", rp(dana_fleksibel))
    m[1].metric("Total pos dicentang", rp(total))
    m[2].metric("Selisih", rp(dana_fleksibel - total))
    if not terpilih:
        st.info("Tidak ada pos dicentang. Dana pos fleksibel tidak dialokasikan ke pos apa pun dan tetap di dana pengeluaran harian.")
    elif total > dana_fleksibel + 1e-6:
        sar = hitung.pos_paling_bisa_dikurangi(terpilih)
        st.warning(f"Total pos melebihi dana pos fleksibel sebesar {rp(total - dana_fleksibel)}. "
                   f"Pos yang paling layak dikurangi dulu: **{sar['nama_pos']}** (prioritas ÷ biaya terkecil).")
    else:
        st.caption(f"Sisa dana pos fleksibel yang tidak terpakai ({rp(dana_fleksibel - total)}) tetap di dana pengeluaran harian.")

    with st.expander("Tambah pos sendiri"):
        kv = tampilan.prefix("alf", user, st.session_state.get("al_fver", 0))
        c1, c2, c3 = st.columns(3)
        nama = c1.text_input("Nama pos", key=kv + "c_nama")
        biaya = c2.number_input("Biaya per periode (Rp)", min_value=0, step=5_000, key=kv + "c_biaya")
        prio = c3.slider("Prioritas (1-10)", 1, 10, 5, key=kv + "c_prio")
        st.button("Tambah pos", key="al_tambah_pos", on_click=_tambah_custom, args=(user, nama, biaya, prio))

    st.caption("Biaya pos yang disimpan dianggap per periode (30 hari) dan ikut dihitung dalam anggaran fleksibel, "
               "jadi batas harian dan status ikut menyesuaikan.")
    st.button("Simpan pilihan pos", key="al_simpan_pos", on_click=_simpan_pos, args=(user, terpilih))


# --------------------------------------------------------------------------- langkah 3
def _langkah3(user: str, p, lu: pd.DataFrame, pos: pd.DataFrame) -> None:
    r = _hitung(p, lu, storage.anggaran_efektif(user), user)
    st.subheader("3. Hasil alokasi")
    kel = r["kelonggaran"]
    if kel <= 0:
        st.error("Kelonggaran sudah tidak ada. Kembali ke langkah 1.")
        st.button("Kembali", key="al_kembali3", on_click=_ke, args=(1,))
        return
    pd_, pt = st.session_state.get("al_rencana", (40, 30))
    a = hitung.alokasi(kel, pd_, pt, 100 - pd_ - pt)
    g = hitung.greedy(pos, a["fleksibel"])

    m = st.columns(3)
    m[0].metric("Dana darurat", rp(a["darurat"]))
    m[1].metric("Tabungan", rp(a["tabungan"]))
    m[2].metric("Pos fleksibel", rp(a["fleksibel"]))

    _bagian_pos(user, pos, g, a["fleksibel"])

    st.info("Kalau setuju, setor bagian dana darurat dan tabungan sekarang. Uangnya pindah dari dana pengeluaran harian "
            "ke saldo, dan kelonggaran dihitung ulang. Bagian pos fleksibel tetap di dana harian.")
    k1, k2, _ = st.columns([1, 2, 3])
    k1.button("Kembali", key="al_kembali3", on_click=_ke, args=(2,))
    k2.button("Setor ke darurat dan tabungan", type="primary", key="al_setor",
              disabled=(a["darurat"] + a["tabungan"]) <= 0,
              on_click=_setor, args=(user, a["darurat"], a["tabungan"]))


# --------------------------------------------------------------------------- halaman
def tampil(user: str, profil: pd.DataFrame, log: pd.DataFrame, pos: pd.DataFrame) -> None:
    p = profil[profil["user_id"] == user].iloc[0]
    lu = log[log["user_id"] == user]
    _sinkron(user)

    st.title("Alokasi")
    r0 = _hitung(p, lu, storage.anggaran_efektif(user), user)
    if not r0["cukup_data"]:
        st.info(f"Data belum cukup. Alokasi memakai prediksi, jadi butuh minimal {hitung.MIN_HARI_EWMA} hari "
                f"catatan (sekarang {r0['n_log']} hari). Isi dulu di menu Catat Harian.")
        return

    n = st.session_state.get("al_langkah", 1)
    _penunjuk(n)
    st.divider()
    if n == 1:
        _langkah1(user, p, lu, r0)
    elif n == 2:
        _langkah2(user, p, lu, pos)
    else:
        _langkah3(user, p, lu, pos)
