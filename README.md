# SakuKos

Prototipe web pengatur uang saku mahasiswa kos (Python + Streamlit).
Proyek akhir mata kuliah Intelligent System.

## Cara menjalankan

1. Pastikan Python 3.10 ke atas (`python --version`).
2. Install library (sekali saja), lewat terminal di folder `Saku_Kos`:

   ```
   pip install streamlit pandas openpyxl
   ```

3. Letakkan file data di folder `data/` (nama file harus persis sama):
   - `Data_Simulasi_Proyek_Akhir_v2.xlsx` (versi 2, ada di paket ini)
   - `Data_Simulasi_Proyek_Akhir.xlsx` (versi 1, data laporan kemajuan)
4. Jalankan:

   ```
   streamlit run app.py
   ```

   Browser akan terbuka otomatis. Kalau tidak, buka alamat yang tertulis di terminal (biasanya http://localhost:8501).

## Tampilan (Paket 7)

Tema indigo dengan font Inter (dimuat dari Google Fonts, kalau tidak ada internet dipakai font sistem). Semua gaya ada di
`tampilan.py` (CSS, dan komponen `hero`, `kpi`, `stepper`, `bar`) serta `.streamlit/config.toml`. Logika perhitungan tidak berubah.
Menu sidebar dikelompokkan (Utama, Analisis, Dana, Akun). Tata letak menyesuaikan laptop, tablet, dan HP.
Gaya memakai struktur HTML internal Streamlit, jadi dites dengan Streamlit 1.68; pakai `pip install -U streamlit` kalau tampilan sidebar aneh.

## Pos fleksibel pilihan dan tujuan tabungan (Paket 6)

**Pos fleksibel (menu Alokasi, langkah 3).** Greedy tetap dipakai, tetapi hasilnya menjadi *rekomendasi*: pos hasil greedy
tercentang di awal, lalu pengguna boleh menambah/menghapus centang, atau menambah pos sendiri (nama, biaya per periode,
prioritas 1-10). Tidak ada pos dicentang juga boleh: dana pos fleksibel tetap di dana pengeluaran harian.
Setelah **Simpan pilihan pos**, total biaya pos dianggap per periode (30 hari) dan ditambahkan ke anggaran fleksibel
per hari (biaya ÷ 30), sehingga kelonggaran, batas harian, dan status ikut menyesuaikan.

**Tujuan tabungan (menu Tujuan Tabungan).** Tiap tujuan punya nama, target (0 = tanpa target), dan persen.
- Total persen semua tujuan aktif maksimal 100%. Setoran tabungan dibagi otomatis menurut persen, sisanya tabungan umum.
  Jumlah hasil bagi selalu persis sama dengan setoran.
- Setor dari menu Dana atau Alokasi bisa: bagi otomatis, ke tabungan umum, atau langsung ke satu tujuan.
- Tabungan umum = total tabungan - saldo semua tujuan. Tarik tabungan di menu Dana hanya dari tabungan umum.
- **Ambil/cairkan dana tujuan** boleh berapa saja (tidak perlu menunggu target), alasan wajib:
  *dipakai langsung* (uang keluar dari aplikasi, dana harian tidak berubah) atau *pindah ke dana harian* (seperti tarik).
  Kalau seluruh saldo diambil, tujuan boleh ditandai selesai (persennya dilepas).
- **Hapus tujuan**: saldo kembali ke tabungan umum, tidak ada uang yang keluar.
- Estimasi tercapai = sisa target ÷ rata-rata setoran yang masuk ke tujuan (dalam periode 30 hari).

Berkas perubahan baru (versi 2 berawalan `v2_`): `pos_pilihan.csv`, `tujuan_tabungan.csv`, `riwayat_tujuan.csv`.
Riwayat dana mendapat jenis baru `keluar` (uang dipakai di luar aplikasi).

## Memilih versi data

| Versi | File | Isi |
|---|---|---|
| 1 | `Data_Simulasi_Proyek_Akhir.xlsx` | data laporan kemajuan (makan masak dicatat harian) |
| 2 | `Data_Simulasi_Proyek_Akhir_v2.xlsx` | belanja bahan masak dipotong di awal, ada kolom jajan |

Tanpa pengaturan, aplikasi memakai **versi 2** bila file-nya ada, kalau tidak memakai versi 1.
Untuk memilih sendiri, isi variabel `SAKUKOS_VERSI` sebelum menjalankan:

```
Windows (Command Prompt):   set SAKUKOS_VERSI=1
                            streamlit run app.py
Windows (PowerShell):       $env:SAKUKOS_VERSI=1
                            streamlit run app.py
Mac/Linux:                  SAKUKOS_VERSI=1 streamlit run app.py
```

Versi yang aktif tertulis di sidebar ("Data: versi ..."). Perubahan tiap versi disimpan terpisah
(versi 2 memakai berkas berawalan `v2_`, misalnya `v2_log_baru.csv`), dan tombol **Reset data demo**
hanya menghapus perubahan versi yang sedang aktif.

## Cara mengetes hitungan

```
python tes_hitung.py
```

Hasil yang diharapkan: semua baris `[OK]` dan di akhir `SEMUA TES LULUS (65 tes)`.
Tes memakai salinan data di folder sementara, jadi folder `data/` kamu tidak tersentuh.
Tes data versi 1 dan versi 2 dijalankan berurutan (versi 2 dilewati bila file-nya tidak ada).

## Struktur folder

```
Saku_Kos/
├── app.py              tampilan dan navigasi
├── hitung.py           logika perhitungan
├── storage.py          baca dan simpan data
├── tes_hitung.py       tes otomatis
├── pembuat_data/       pembuat data versi 2 (buat_data_v2.py, build_xlsx_v2.py)
├── requirements.txt
├── .streamlit/
│   └── config.toml     tema warna biru tua
└── data/
    ├── Data_Simulasi_Proyek_Akhir.xlsx       data versi 1 (tidak pernah diubah)
    └── Data_Simulasi_Proyek_Akhir_v2.xlsx    data versi 2 (tidak pernah diubah)
```

File berikut dibuat otomatis di `data/` saat aplikasi dipakai (lapisan perubahan):

| File | Isi |
|---|---|
| `pengguna_baru.csv` | (versi 2: `v2_pengguna_baru.csv`, dan seterusnya) pengguna yang didaftarkan lewat aplikasi |
| `perubahan_profil.csv` | profil yang diubah (pengguna lama maupun baru) |
| `log_baru.csv` | catatan pengeluaran harian baru |
| `anggaran_fleksibel.csv` | anggaran mingguan fotokopi dan hiburan |
| `riwayat_dana.csv` | setor, tarik, dan keluar (dipakai) dana darurat atau tabungan |
| `pos_pilihan.csv` | pos fleksibel yang dicentang/disimpan pengguna (termasuk pos sendiri) |
| `tujuan_tabungan.csv` | daftar tujuan tabungan (nama, target, persen, status) |
| `riwayat_tujuan.csv` | uang masuk/diambil per tujuan |
| `saldo_awal_demo.csv` | saldo awal demo (sekitar 20 pengguna contoh), tidak ikut dihapus saat reset |

Saat aplikasi jalan: data asli dibaca, lalu ditimpa perubahan di atas (yang terbaru menang).
Tombol **Reset data demo** di sidebar menghapus lapisan perubahan sehingga data kembali ke kondisi awal.
Kalau aplikasi dipindah ke komputer lain, ikut pindahkan isi folder `data/`.

Baca data lewat **nama sheet** (bukan nomor urut), karena urutan sheet di Excel bisa berubah.

## Aturan perhitungan

1. **Normalisasi per hari:** pengeluaran tetap (kos, listrik, laundry, transport, internet) = nominal ÷ N hari.
   Hanya pilihan "bayar sendiri" (atau "cuci sendiri" untuk laundry) yang dipotong. 1 periode = 30 hari.
   Pengguna yang **memasak** mengisi belanja bahan per minggu, dan itu ikut dipotong (belanja ÷ 7 per hari).
2. **Potong dulu:** uang saku − (total tetap per hari × 30) = dana pengeluaran harian.
3. **Sisa dana** = dana pengeluaran harian − pengeluaran yang sudah tercatat (± riwayat dana).
4. **EWMA** dihitung dari pengeluaran pokok (makan, jajan, dan lainnya): `EWMA = 0,4 × hari ini + 0,6 × EWMA kemarin`.
   Pengguna yang memasak tidak mencatat makan harian (sudah dipotong di awal), hanya jajan atau makan di luar.
   Jajan opsional per hari, diisi di menu Catat Harian.
5. **Pos fleksibel** (fotokopi, hiburan, rokok) memakai anggaran yang bisa diatur, boleh 0.
   Nilai awal: fotokopi Rp40.000 per minggu, hiburan Rp100.000 per minggu, rokok mengikuti `batas_rokok_harian`.
6. **Kelonggaran** = sisa dana − sisa hari × (EWMA pokok + anggaran fleksibel per hari).
   - Negatif: **peringatan**, uang diperkirakan habis sebelum periode berakhir.
   - Positif tipis (kurang dari 10% kebutuhan): **waspada**.
   - Positif: **aman**, dan bisa dialokasikan.
7. Kurang dari 5 hari catatan: **data belum cukup**, hanya batas harian yang ditampilkan.

## Status pengerjaan

| Paket | Isi | Status |
|---|---|---|
| 1 | Pondasi data dan logika, tema, kerangka, Beranda, tes | Selesai |
| 2 | Profil, Catat Harian, Prediksi (grafik, alarm) | Selesai |
| 3 | Alokasi (anggaran fleksibel, slider, greedy) | Selesai |
| 4 | Dana (tarik plus alasan, setor, riwayat), daftar pengguna baru | Selesai |
| 5 | Makan masak (belanja bahan per minggu), jajan, data versi 2, pilihan versi data | Selesai |
| 7 | Redesign tampilan (tema indigo, Beranda baru, responsif laptop/tablet/HP) | Selesai |
| 6 | Pos fleksibel pilihan sendiri (greedy sebagai rekomendasi), tujuan tabungan, ambil/cairkan dana tujuan | Selesai |


## Paket 8 - Database Supabase: skema, login, dan tes koneksi

Isi baru:
- `supabase/skema.sql`: 7 tabel (profil, anggaran_fleksibel, log_harian, riwayat_dana, pos_pilihan, tujuan, riwayat_tujuan) dengan Row Level Security: akun hanya bisa melihat/mengubah barisnya sendiri; pengunjung tanpa login tidak punya akses.
- `supa.py`: klien Supabase (daftar, masuk, keluar, baca/tulis) tanpa Streamlit. Hanya memakai kunci publik; kunci rahasia ditolak.
- `halaman/akun.py`: halaman "Akun saya" (Masuk / Daftar / tes koneksi). Muncul lewat pilihan **Mode** di sidebar, hanya kalau Supabase sudah diatur.
- `.streamlit/secrets.toml.contoh`: contoh pengaturan. Salin jadi `.streamlit/secrets.toml` (file ini tidak ikut ZIP / GitHub).

Tanpa `secrets.toml` aplikasi berjalan persis seperti sebelumnya (mode demo saja). Tes: `python tes_hitung.py` -> 65 tes (tes Supabase memakai server tiruan, tanpa internet).
Paket 9 (berikutnya): fitur harian (catat, prediksi, dana, tujuan) memakai database untuk akun pribadi.


## Paket 9 - Semua fitur untuk akun pribadi (database Supabase)

Pilih **Mode -> Akun saya**, masuk, lalu semua menu (Beranda, Catat Harian, Prediksi, Alokasi, Dana, Tujuan Tabungan, Profil, Akun) memakai database, bukan file CSV.
- `storage.py`: lapisan cloud. Fungsi yang sama dipakai di mode demo dan akun pribadi; hanya pintu baca/tulis yang dialihkan (`set_cloud` / `clear_cloud`, disimpan per-thread supaya sesi pengguna tidak tercampur).
- `supabase/skema.sql` diperbarui (ID tujuan jadi teks T001..., pos pilihan boleh baris penanda kosong). Jalankan ulang di SQL Editor; aman di atas skema Paket 8.
- Akun baru diarahkan ke menu Profil dulu. Saldo awal (uang yang sudah dimiliki) diisi di menu Dana. Waktu riwayat ditampilkan dalam WIB.
- Mode demo tidak berubah. Tes memakai server Supabase tiruan (tanpa internet), termasuk tes bahwa hasil hitung akun pribadi sama persis dengan mode lokal.


## Paket 10 - Demo per pengunjung (untuk hosting)

Setiap sesi browser mendapat folder perubahan demo sendiri (folder sementara, dibersihkan otomatis setelah 12 jam). Pengunjung tidak melihat atau mereset data demo satu sama lain; file Excel asli dibaca bersama dan tidak pernah berubah.
- Catatan di mode demo hilang saat halaman di-refresh atau tab ditutup (disengaja). Data yang tersimpan terus ada di **Akun saya**.
- Untuk memakai demo yang tersimpan permanen di laptop sendiri: `set SAKUKOS_DEMO_PER_SESI=0` (Windows) sebelum `streamlit run app.py`.
