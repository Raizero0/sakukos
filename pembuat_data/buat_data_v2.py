"""
Membuat data simulasi VERSI 2 dari versi 1.

Pemakaian (dari folder Saku_Kos):
    python pembuat_data/buat_data_v2.py

Membaca  : data/Data_Simulasi_Proyek_Akhir.xlsx            (versi 1, tidak diubah)
Menulis  : data/Data_Simulasi_Proyek_Akhir_v2.xlsx         (versi 2)

Tiga perubahan dari versi 1 (selebihnya sama persis):
  1. Pengguna yang MEMASAK diberi kolom belanja_masak_mingguan. Belanja bahan ini dipotong di awal
     seperti pengeluaran tetap (belanja / 7 hari = Rp per hari).
  2. Kolom makan pada log pengguna yang memasak dikosongkan (0), supaya tidak terhitung dua kali.
  3. Kolom jajan ditambahkan di log. Jajan opsional per hari; tiap pengguna punya kebiasaan jajan berbeda
     (ada yang tidak pernah). Dibangkitkan dengan seed 2026 terpisah, jadi data versi 1 tidak terpengaruh.
"""
from __future__ import annotations

import random
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

AKAR = Path(__file__).resolve().parent.parent
V1 = AKAR / "data" / "Data_Simulasi_Proyek_Akhir.xlsx"
V2 = AKAR / "data" / "Data_Simulasi_Proyek_Akhir_v2.xlsx"
SEED_JAJAN = 2026
# kebiasaan jajan: peluang jajan per hari -> bobot (jumlah pengguna sekitar 20% / 30% / 30% / 20%)
KEBIASAAN = [(0.0, 0.20), (0.25, 0.30), (0.50, 0.30), (0.75, 0.20)]
JAJAN_MIN, JAJAN_MAKS = 5_000, 20_000


def bulatkan(x: float, langkah: int) -> int:
    return int(round(x / langkah) * langkah)


def main() -> None:
    if not V1.exists():
        sys.exit(f"File tidak ditemukan: {V1}")
    profil = pd.read_excel(V1, sheet_name="Profil Pengguna")
    log = pd.read_excel(V1, sheet_name="Pengeluaran Harian")
    pos = pd.read_excel(V1, sheet_name="Pos Fleksibel")
    harga = pd.read_excel(V1, sheet_name="Harga Default")

    # ---- 1. belanja bahan untuk pengguna masak
    masak = profil["makan_mode"] == "masak"
    belanja = (profil["harga_makan_default"] * profil["makan_per_hari"] * 7).apply(lambda v: bulatkan(v, 5_000))
    profil["belanja_masak_mingguan"] = belanja.where(masak, 0).astype(int)
    per_kali = (profil["belanja_masak_mingguan"] / 7 / profil["makan_per_hari"]).round().astype(int)
    profil["harga_makan_default"] = per_kali.where(masak, profil["harga_makan_default"]).astype(int)

    # ---- 2 dan 3. log: makan pengguna masak = 0, tambah jajan
    rng = random.Random(SEED_JAJAN)
    peluang = {}
    for uid in profil["user_id"]:                        # urutan tetap -> hasil dapat diulang
        peluang[uid] = rng.choices([k for k, _ in KEBIASAAN], weights=[w for _, w in KEBIASAAN])[0]
    jajan = []
    for uid in log["user_id"]:
        ada = rng.random() < peluang[uid]
        nominal = bulatkan(rng.uniform(JAJAN_MIN, JAJAN_MAKS), 500)
        jajan.append(nominal if ada else 0)
    log["jajan"] = jajan
    masak_ids = set(profil.loc[masak, "user_id"])
    log.loc[log["user_id"].isin(masak_ids), "makan"] = 0
    komponen = ["makan", "jajan", "tugas_fotokopi", "hiburan", "rokok", "lainnya"]
    log["total_harian"] = log[komponen].sum(axis=1)
    log = log[["user_id", "tanggal", *komponen, "total_harian"]]

    with tempfile.TemporaryDirectory() as tmp:
        profil.to_csv(f"{tmp}/profil_pengguna.csv", index=False)
        log.to_csv(f"{tmp}/pengeluaran_harian.csv", index=False)
        pos.to_csv(f"{tmp}/pos_fleksibel.csv", index=False)
        harga.to_csv(f"{tmp}/harga_default.csv", index=False)
        subprocess.run([sys.executable, str(Path(__file__).with_name("build_xlsx_v2.py")), tmp, str(V2)], check=True)

    print(f"Pengguna masak: {int(masak.sum())} dari {len(profil)}")
    print(f"Belanja bahan: Rp{profil.loc[masak, 'belanja_masak_mingguan'].min():,} - Rp{profil.loc[masak, 'belanja_masak_mingguan'].max():,} per minggu")
    print(f"Hari ada jajan: {(log['jajan'] > 0).mean():.1%} dari {len(log)} catatan; rata-rata Rp{log.loc[log['jajan'] > 0, 'jajan'].mean():,.0f}")
    print(f"Pengguna tanpa jajan sama sekali: {sum(1 for u in profil['user_id'] if log.loc[log['user_id'] == u, 'jajan'].sum() == 0)}")


if __name__ == "__main__":
    main()
