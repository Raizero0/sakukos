"""
Halaman Dana: saldo dana darurat dan tabungan, tarik dana (dengan alasan), setor dana, dan riwayat.

Aturan:
  - Tarik = uang pindah ke dana pengeluaran harian (bukan pengeluaran, jadi EWMA tidak berubah).
  - Setor = uang keluar dari dana pengeluaran harian ke darurat/tabungan (tidak boleh melebihi sisa dana).
  - Tarik tabungan wajib memakai alasan.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import hitung
import storage
import tampilan
from tampilan import rp

AKUN = ["darurat", "tabungan"]
OTOMATIS, UMUM = "otomatis", "umum"
NAMA_AKUN = {"darurat": "Dana darurat", "tabungan": "Tabungan"}
PILIH_ALASAN = "Pilih alasan"
ALASAN = [PILIH_ALASAN, "Menutup kekurangan uang harian", "Kebutuhan kesehatan", "Biaya kuliah atau tugas",
          "Kebutuhan mendadak lain", "Lainnya (tulis di catatan)"]


def cek_setor(jumlah: float, sisa_dana: float) -> str | None:
    """Pesan kesalahan untuk setor dana, atau None kalau boleh."""
    if jumlah is None or jumlah <= 0:
        return "Jumlah setor harus lebih dari 0."
    if jumlah > max(sisa_dana, 0) + 1e-6:
        return f"Jumlah setor melebihi sisa dana pengeluaran harian ({rp(max(sisa_dana, 0))})."
    return None


def cek_tarik(akun: str, jumlah: float, saldo_akun: float, alasan: str, catatan: str) -> str | None:
    """Pesan kesalahan untuk tarik dana, atau None kalau boleh."""
    alasan = "" if alasan == PILIH_ALASAN else alasan
    if akun == "tabungan" and alasan.startswith("Lainnya") and not (catatan or "").strip():
        return "Alasan 'Lainnya' perlu dijelaskan di kolom catatan."
    return hitung.validasi_tarik(akun, jumlah, saldo_akun, alasan)


def _k(user: str) -> str:
    return tampilan.prefix("dn", user, st.session_state.get("dn_ver", 0))


def buka_menu_dana(user: str, akun: str | None = None, jumlah: float | None = None) -> None:
    """Dipakai tombol di halaman lain (callback): pindah ke menu Dana, opsional mengisi form tarik."""
    st.session_state["menu"] = "Dana"
    tampilan.naik("dn_ver")                       # form dibuat baru
    if akun and jumlah:
        k = _k(user)
        st.session_state[k + "tarik_akun"] = akun
        st.session_state[k + "tarik_jumlah"] = int(jumlah)
        st.session_state[k + "tarik_alasan"] = ALASAN[1]


def _lakukan_tarik(user: str, akun: str, jumlah: float, alasan: str, catatan: str) -> None:
    try:
        storage.catat_dana(user, "tarik", akun, jumlah, "" if alasan == PILIH_ALASAN else alasan, catatan)
    except ValueError as e:
        tampilan.set_flash("error", str(e))
        return
    tampilan.set_flash("success", f"Berhasil menarik {rp(jumlah)} dari {NAMA_AKUN[akun].lower()}. "
                                  "Dana pengeluaran harian bertambah sebesar itu.")
    tampilan.naik("dn_ver")                       # kosongkan form


def _lakukan_setor(user: str, akun: str, jumlah: float, catatan: str, ke: str = OTOMATIS) -> None:
    try:
        if akun == "tabungan":
            storage.setor_tabungan(user, jumlah, catatan, ke)
        else:
            storage.catat_dana(user, "setor", akun, jumlah, "", catatan)
    except ValueError as e:
        tampilan.set_flash("error", str(e))
        return
    tampilan.set_flash("success", f"Berhasil menyetor {rp(jumlah)} ke {NAMA_AKUN[akun].lower()}. "
                                  "Dana pengeluaran harian berkurang sebesar itu.")
    tampilan.naik("dn_ver")                       # kosongkan form


def _saldo_awal(user: str, sal: dict) -> None:
    """Akun pribadi: isi uang darurat/tabungan yang SUDAH dimiliki sebelum memakai SakuKos.
    Ini bukan setoran, jadi dana pengeluaran harian tidak berkurang."""
    awal_d, awal_t = storage.saldo_awal_cloud()
    with st.expander("Saldo awal (uang yang sudah lu punya sebelum pakai SakuKos)"):
        st.caption("Isi sekali saja kalau sudah punya dana darurat atau tabungan. Ini hanya mencatat saldo awal, "
                   "bukan setoran, jadi dana pengeluaran harian tidak berkurang.")
        k = tampilan.prefix("dn_awal", user, st.session_state.get("dn_ver", 0))
        d = st.number_input("Saldo awal dana darurat (Rp)", min_value=0, step=50_000, value=int(awal_d), key=k + "_d")
        t = st.number_input("Saldo awal tabungan (Rp)", min_value=0, step=50_000, value=int(awal_t), key=k + "_t")
        if st.button("Simpan saldo awal", key="dn_simpan_awal"):
            try:
                storage.simpan_saldo_awal(user, d, t)
            except ValueError as e:
                st.error(str(e))
            else:
                tampilan.set_flash("success", "Saldo awal tersimpan.")
                st.rerun()


def tampil(user: str, profil: pd.DataFrame, log: pd.DataFrame, pos: pd.DataFrame) -> None:
    p = profil[profil["user_id"] == user].iloc[0]
    lu = log[log["user_id"] == user]
    anggaran = storage.anggaran_efektif(user)
    peny = storage.penyesuaian_dana_variabel(user)
    r = hitung.ringkasan(p, lu, anggaran, peny)
    sal = storage.saldo(user)
    umum = storage.tabungan_umum(user)
    di_tujuan = storage.total_di_tujuan(user)
    tujuan = storage.load_tujuan(user)
    k = _k(user)
    sal_bisa = {"darurat": sal["darurat"], "tabungan": umum}   # tabungan yang bisa ditarik = tabungan umum

    st.title("Dana")
    st.caption(f"Pengguna **{storage.label_pengguna(user)}**. Dana darurat dan tabungan dipisah dari dana pengeluaran harian.")

    m = st.columns(3)
    m[0].metric("Dana darurat", rp(sal["darurat"]))
    m[1].metric("Tabungan", rp(sal["tabungan"]))
    m[2].metric("Sisa dana pengeluaran harian", rp(r["sisa_dana"]))
    if di_tujuan > 0:
        st.caption(f"Dari tabungan, {rp(di_tujuan)} ada di tujuan tabungan dan {rp(umum)} adalah tabungan umum. "
                   "Yang bisa ditarik di sini hanya tabungan umum; uang tujuan diambil lewat menu Tujuan Tabungan.")
    tampilan.tampilkan_status(r)
    if storage.cloud_aktif():
        _saldo_awal(user, sal)

    # ---- saran kalau alarm
    kurang = r["kekurangan"] if r["status"] == "alarm" and (r["kekurangan"] or 0) > 0 else 0
    if kurang > 0:
        s = hitung.saran_tutup_kekurangan(kurang, sal["darurat"], umum)
        if s["darurat"] > 0:
            st.info(f"Saran: tarik **{rp(s['darurat'])}** dari dana darurat untuk menutup kekurangan "
                    f"(sekitar {rp(kurang)}). Tabungan dipakai terakhir.")
            st.button("Isi form tarik sesuai saran", key="dn_saran",
                      on_click=buka_menu_dana, args=(user, "darurat", s["darurat"]))
        elif s["tabungan"] > 0:
            st.info(f"Dana darurat kosong. Kekurangan sekitar {rp(kurang)} bisa ditutup dari tabungan "
                    f"sebesar {rp(s['tabungan'])}, dengan alasan.")
            st.button("Isi form tarik sesuai saran", key="dn_saran",
                      on_click=buka_menu_dana, args=(user, "tabungan", s["tabungan"]))
        else:
            st.warning(f"Kekurangan sekitar {rp(kurang)} dan saldo darurat serta tabungan umum kosong. "
                       "Pertimbangkan mengurangi pengeluaran"
                       f"{', atau ambil sebagian dana dari tujuan tabungan (menu Tujuan Tabungan)' if di_tujuan > 0 else ''}.")

    kiri, kanan = st.columns(2, gap="large")

    # ---- tarik
    with kiri:
        with st.container(border=True):
            st.subheader("Tarik dana")
            st.caption("Uang pindah ke dana pengeluaran harian. Penarikan bukan pengeluaran, jadi perkiraan EWMA tidak berubah.")
            akun = st.selectbox("Tarik dari", AKUN, format_func=NAMA_AKUN.get, key=k + "tarik_akun")
            st.caption(f"Saldo {NAMA_AKUN[akun].lower()}: {rp(sal_bisa[akun])}"
                       + (" (tabungan umum)" if akun == "tabungan" and di_tujuan > 0 else ""))
            jumlah = st.number_input("Jumlah (Rp)", min_value=0, step=10_000, key=k + "tarik_jumlah")
            alasan = st.selectbox("Alasan" + (" (wajib untuk tabungan)" if akun == "tabungan" else " (opsional)"),
                                  ALASAN, key=k + "tarik_alasan")
            catatan = st.text_input("Catatan (opsional)", key=k + "tarik_catatan")
            salah = cek_tarik(akun, jumlah, sal_bisa[akun], alasan, catatan) if jumlah else None
            if salah:
                st.error(salah)
            elif jumlah:
                r2 = hitung.ringkasan(p, lu, anggaran, peny + jumlah)
                st.caption(f"Setelah ditarik: sisa dana {rp(r2['sisa_dana'])}, "
                           f"kelonggaran {rp(r2['kelonggaran'])}, status {hitung.LABEL_STATUS.get(r2['status'], r2['status'])}.")
            st.button("Tarik dana", type="primary", key="dn_tarik_btn",
                      disabled=not jumlah or salah is not None,
                      on_click=_lakukan_tarik, args=(user, akun, jumlah, alasan, catatan))

    # ---- setor
    with kanan:
        with st.container(border=True):
            st.subheader("Setor dana")
            st.caption("Uang keluar dari dana pengeluaran harian ke dana darurat atau tabungan.")
            akun_s = st.selectbox("Setor ke", AKUN, format_func=NAMA_AKUN.get, key=k + "setor_akun")
            st.caption(f"Sisa dana pengeluaran harian: {rp(r['sisa_dana'])}")
            ke = OTOMATIS
            if akun_s == "tabungan" and len(tujuan):
                pilihan = [OTOMATIS, UMUM] + tujuan["tujuan_id"].tolist()
                nama_t = dict(zip(tujuan["tujuan_id"], tujuan["nama"]))
                ke = st.selectbox("Masuk ke", pilihan, key=k + "setor_ke",
                                  format_func=lambda x: {OTOMATIS: "Bagi otomatis sesuai persen tujuan",
                                                         UMUM: "Tabungan umum"}.get(x, f"Tujuan: {nama_t.get(x, x)}"))
            jumlah_s = st.number_input("Jumlah (Rp)", min_value=0, step=10_000, key=k + "setor_jumlah")
            catatan_s = st.text_input("Catatan (opsional)", key=k + "setor_catatan")
            salah_s = cek_setor(jumlah_s, r["sisa_dana"]) if jumlah_s else None
            if salah_s:
                st.error(salah_s)
            elif jumlah_s:
                r3 = hitung.ringkasan(p, lu, anggaran, peny - jumlah_s)
                st.caption(f"Setelah disetor: sisa dana {rp(r3['sisa_dana'])}, "
                           f"kelonggaran {rp(r3['kelonggaran'])}, status {hitung.LABEL_STATUS.get(r3['status'], r3['status'])}.")
            st.button("Setor dana", type="primary", key="dn_setor_btn",
                      disabled=not jumlah_s or salah_s is not None,
                      on_click=_lakukan_setor, args=(user, akun_s, jumlah_s, catatan_s, ke))

    # ---- riwayat
    st.subheader("Riwayat")
    rw = storage.load_riwayat_dana(user)
    if rw.empty:
        st.info("Belum ada riwayat setor atau tarik.")
        return
    tabel = pd.DataFrame({
        "Waktu": rw["waktu"],
        "Jenis": rw["jenis"].map({"setor": "Setor", "tarik": "Tarik", "keluar": "Dipakai (keluar)"}),
        "Akun": rw["akun"].map(NAMA_AKUN),
        "Jumlah": rw["jumlah"].map(rp),
        "Alasan": rw["alasan"].fillna(""),
        "Catatan": rw["catatan"].fillna(""),
    })
    tampilan.tampilkan_tabel(tabel)
