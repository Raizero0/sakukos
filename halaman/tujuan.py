"""
Halaman Tujuan Tabungan.

Tabungan bisa dibagi ke beberapa tujuan (misal Laptop, Liburan), masing-masing dengan target (boleh kosong)
dan persen. Setoran tabungan dibagi otomatis menurut persen; sisanya masuk tabungan umum.

Aturan:
  - Total persen semua tujuan aktif tidak boleh lebih dari 100%.
  - Uang di tujuan bisa diambil berapa saja, kapan saja (tidak perlu menunggu target), lewat menu ini.
      * dipakai langsung   : uang keluar dari aplikasi (tidak mengubah dana harian)
      * pindah ke dana harian: sama seperti tarik
  - Hapus tujuan: saldo kembali ke tabungan umum (tidak ada uang yang keluar).
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

import hitung
import storage
import tampilan
from tampilan import rp

KE = {"keluar": "Dipakai langsung (uang keluar dari aplikasi)", "harian": "Pindah ke dana pengeluaran harian"}


def _k(user: str) -> str:
    return tampilan.prefix("tj", user, st.session_state.get("tj_ver", 0))


def _jalankan(fungsi, sukses: str) -> None:
    """Jalankan aksi penyimpanan; tampilkan pesan sukses atau galat, lalu kosongkan form."""
    try:
        fungsi()
    except ValueError as e:
        tampilan.set_flash("error", str(e))
        return
    tampilan.set_flash("success", sukses)
    tampilan.naik("tj_ver")


def _buat(user: str, nama: str, target: float, persen: float) -> None:
    _jalankan(lambda: storage.buat_tujuan(user, nama, target, persen), f"Tujuan '{nama.strip()}' dibuat.")


def _ubah(tid: str, nama: str, target: float, persen: float) -> None:
    _jalankan(lambda: storage.ubah_tujuan(tid, nama, target, persen),
              "Tujuan diubah. Persen baru berlaku untuk setoran berikutnya.")


def _alokasi(user: str, tid: str, jumlah: float) -> None:
    _jalankan(lambda: storage.alokasikan_ke_tujuan(user, tid, jumlah), f"{rp(jumlah)} dipindahkan dari tabungan umum ke tujuan.")


def _ambil(user: str, tid: str, jumlah: float, ke: str, alasan: str, selesai: bool) -> None:
    _jalankan(lambda: storage.ambil_dari_tujuan(user, tid, jumlah, ke, alasan, selesai),
              f"Berhasil mengambil {rp(jumlah)} dari tujuan"
              f"{' dan menandainya selesai' if selesai else ''}. "
              + ("Dana pengeluaran harian bertambah sebesar itu." if ke == "harian" else
                 "Uang dianggap dipakai di luar aplikasi, jadi dana harian tidak berubah."))


def _hapus(tid: str) -> None:
    def aksi():
        st.session_state["_tj_hapus_nilai"] = storage.hapus_tujuan(tid)
    _jalankan(aksi, "Tujuan dihapus. Saldonya kembali ke tabungan umum.")


def _estimasi_teks(t, riw: pd.DataFrame) -> str:
    if t["target"] <= 0:
        return "Tanpa target."
    masuk = riw.loc[riw["jenis"] == "masuk", "jumlah"].tolist()
    n = hitung.estimasi_periode(t["target"] - t["saldo"], masuk)
    if n == 0:
        return "Target sudah tercapai."
    if n is None:
        return "Perkiraan belum bisa dihitung (belum ada setoran masuk)."
    rata = sum(masuk) / len(masuk)
    if n > 24:
        return (f"Dengan setoran rata-rata {rp(rata)} per periode, target baru tercapai lebih dari 2 tahun lagi. "
                "Naikkan persen atau setoran supaya lebih cepat.")
    return f"Perkiraan tercapai sekitar {n} periode (±{n * hitung.HARI_PERIODE} hari) lagi, kalau tiap periode masuk {rp(rata)} (rata-rata setoran)."


def tampil(user: str, profil: pd.DataFrame, log: pd.DataFrame, pos: pd.DataFrame) -> None:
    k = _k(user)
    sal = storage.saldo(user)
    umum = storage.tabungan_umum(user)
    aktif = storage.load_tujuan(user)
    total_persen = float(aktif["persen"].sum()) if len(aktif) else 0.0

    st.title("Tujuan Tabungan")
    st.caption(f"Pengguna **{storage.label_pengguna(user)}**. Bagi tabungan ke tujuan seperti laptop atau liburan. "
               "Setoran tabungan dibagi otomatis menurut persen tiap tujuan.")
    m = st.columns(3)
    m[0].metric("Total tabungan", rp(sal["tabungan"]))
    m[1].metric("Di tujuan tabungan", rp(storage.total_di_tujuan(user)))
    m[2].metric("Tabungan umum", rp(umum))
    st.caption(f"Total persen tujuan: {total_persen:g}% (sisa {100 - total_persen:g}% masuk tabungan umum).")

    # ---- daftar tujuan
    if aktif.empty:
        st.info("Belum ada tujuan tabungan. Buat satu di bagian bawah.")
    for _, t in aktif.iterrows():
        tid = t["tujuan_id"]
        riw = storage.load_riwayat_tujuan(user, tid)
        with st.container(border=True):
            st.subheader(t["nama"])
            if t["target"] > 0:
                st.progress(min(t["saldo"] / t["target"], 1.0),
                            text=f"{rp(t['saldo'])} dari {rp(t['target'])} ({min(t['saldo'] / t['target'], 1.0) * 100:.0f}%)")
            else:
                st.write(f"Saldo: **{rp(t['saldo'])}** (tanpa target)")
            st.caption(f"Persen setoran: {t['persen']:g}%. " + _estimasi_teks(t, riw))

            with st.expander("Tambah dana dari tabungan umum"):
                maks = int(max(umum, 0))
                j = st.number_input("Jumlah (Rp)", min_value=0, max_value=max(maks, 0), step=10_000, key=f"{k}{tid}_alok")
                st.button("Pindahkan", key=f"tj_alok_{tid}", disabled=not j, on_click=_alokasi, args=(user, tid, j))

            with st.expander("Ambil / cairkan dana"):
                st.caption("Boleh berapa saja asal tidak melebihi saldo tujuan, tanpa menunggu target tercapai. "
                           "Sebaiknya pakai tabungan umum dan dana darurat dulu; tujuan dipakai paling akhir.")
                jumlah = st.number_input("Jumlah (Rp)", min_value=0, max_value=int(t["saldo"]), step=10_000,
                                         key=f"{k}{tid}_ambil")
                ke = st.radio("Uangnya", list(KE), format_func=KE.get, key=f"{k}{tid}_ke")
                alasan = st.text_input("Alasan (wajib)", key=f"{k}{tid}_alasan")
                selesai = False
                if jumlah and abs(jumlah - t["saldo"]) < 1e-6:
                    selesai = st.checkbox("Tandai tujuan ini selesai (sudah terbeli)", key=f"{k}{tid}_selesai")
                if jumlah:
                    sisa = t["saldo"] - jumlah
                    teks = f"Setelah diambil, saldo {t['nama']} menjadi {rp(sisa)}."
                    if t["target"] > 0 and not selesai:
                        n_sesudah = hitung.estimasi_periode(t["target"] - sisa, riw.loc[riw["jenis"] == "masuk", "jumlah"].tolist())
                        n_sebelum = hitung.estimasi_periode(t["target"] - t["saldo"], riw.loc[riw["jenis"] == "masuk", "jumlah"].tolist())
                        if n_sesudah is not None and n_sebelum is not None and n_sesudah > n_sebelum:
                            teks += f" Perkiraan tercapai mundur dari {n_sebelum} jadi {n_sesudah} periode."
                    (st.warning if sisa <= 0 and not selesai else st.caption)(teks)
                st.button("Ambil dana", key=f"tj_ambil_{tid}", type="primary",
                          disabled=not jumlah or not alasan.strip(),
                          on_click=_ambil, args=(user, tid, jumlah, ke, alasan, selesai))

            with st.expander("Ubah tujuan"):
                n2 = st.text_input("Nama", value=t["nama"], key=f"{k}{tid}_nama")
                g2 = st.number_input("Target (Rp, 0 = tanpa target)", min_value=0, value=int(t["target"]), step=100_000,
                                     key=f"{k}{tid}_target")
                maks_persen = int(100 - (total_persen - t["persen"]))
                p2 = st.number_input("Persen setoran (%)", min_value=0, max_value=maks_persen, value=int(t["persen"]),
                                     step=5, key=f"{k}{tid}_persen")
                st.button("Simpan perubahan", key=f"tj_ubah_{tid}", on_click=_ubah, args=(tid, n2, g2, p2))

            with st.expander("Hapus tujuan"):
                st.caption(f"Saldo {rp(t['saldo'])} akan kembali ke tabungan umum. Tidak ada uang yang keluar. "
                           "Untuk tujuan yang sudah terbeli, pakai Ambil / cairkan dana lalu tandai selesai.")
                yakin = st.checkbox("Saya yakin ingin menghapus tujuan ini", key=f"{k}{tid}_yakin")
                st.button("Hapus tujuan", key=f"tj_hapus_{tid}", disabled=not yakin, on_click=_hapus, args=(tid,))

    # ---- tujuan baru
    with st.container(border=True):
        st.subheader("Tambah tujuan")
        c1, c2, c3 = st.columns(3)
        nama = c1.text_input("Nama tujuan (misal Laptop)", key=k + "baru_nama")
        target = c2.number_input("Target (Rp, 0 = tanpa target)", min_value=0, step=100_000, key=k + "baru_target")
        sisa_persen = int(100 - total_persen)
        persen = c3.number_input("Persen setoran (%)", min_value=0, max_value=max(sisa_persen, 0), step=5, key=k + "baru_persen")
        st.button("Tambah tujuan", type="primary", key="tj_buat", disabled=not nama.strip(),
                  on_click=_buat, args=(user, nama, target, persen))

    # ---- tujuan selesai
    selesai_df = storage.load_tujuan(user, status=("dicairkan",))
    if len(selesai_df):
        st.subheader("Tujuan selesai")
        tampilan.tampilkan_tabel(pd.DataFrame({"Tujuan": selesai_df["nama"], "Target": selesai_df["target"].map(rp)}))

    # ---- riwayat
    semua = storage.load_riwayat_tujuan(user)
    st.subheader("Riwayat tujuan")
    if semua.empty:
        st.info("Belum ada riwayat.")
        return
    nama_t = dict(zip(storage.load_tujuan(user, ("aktif", "dicairkan", "dihapus"))["tujuan_id"],
                      storage.load_tujuan(user, ("aktif", "dicairkan", "dihapus"))["nama"]))
    tampilan.tampilkan_tabel(pd.DataFrame({
        "Waktu": semua["waktu"], "Tujuan": semua["tujuan_id"].map(nama_t).fillna(semua["tujuan_id"]),
        "Jenis": semua["jenis"].map({"masuk": "Masuk", "keluar": "Diambil", "hapus": "Dihapus (kembali ke umum)"}),
        "Jumlah": semua["jumlah"].map(rp), "Catatan": semua["catatan"].fillna(""),
    }))
