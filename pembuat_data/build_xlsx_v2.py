import sys
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

# pemakaian: python build_xlsx_v2.py [folder_csv] [file_keluaran.xlsx]
FOLDER = sys.argv[1] if len(sys.argv) > 1 else "."
OUT = sys.argv[2] if len(sys.argv) > 2 else "Data_Simulasi_Proyek_Akhir_v2.xlsx"
FONT = "Arial"
NAVY, LIGHT, GREY = "1F3864", "D9E2F3", "F2F2F2"
thin = Side(style="thin", color="BFBFBF")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)

def f(bold=False, size=10, color="000000", italic=False):
    return Font(name=FONT, bold=bold, size=size, color=color, italic=italic)

prof = pd.read_csv(f"{FOLDER}/profil_pengguna.csv", parse_dates=["tanggal_mulai"])
log = pd.read_csv(f"{FOLDER}/pengeluaran_harian.csv", parse_dates=["tanggal"])
pos = pd.read_csv(f"{FOLDER}/pos_fleksibel.csv")
hrg = pd.read_csv(f"{FOLDER}/harga_default.csv")

wb = Workbook()
ws0 = wb.active
ws0.title = "Keterangan"

# ------------------------------------------------------------------ data sheets
RUPIAH_COLS = {
    "uang_saku_bulanan", "kos_nominal", "listrik_nominal", "laundry_nominal", "harga_makan_default",
    "transport_nominal", "internet_nominal", "harga_per_bungkus", "batas_rokok_harian",
    "makan", "jajan", "tugas_fotokopi", "hiburan", "rokok", "lainnya", "total_harian", "biaya", "harga_default",
    "belanja_masak_mingguan",
}

def data_sheet(name, df, table_name, widths=None):
    ws = wb.create_sheet(name)
    ws.sheet_view.showGridLines = False
    for j, col in enumerate(df.columns, 1):
        c = ws.cell(row=1, column=j, value=col)
        c.font = f(True, 10, "FFFFFF")
        c.fill = PatternFill("solid", fgColor=NAVY)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER
    for i, row in enumerate(df.itertuples(index=False), 2):
        for j, (col, v) in enumerate(zip(df.columns, row), 1):
            if hasattr(v, "to_pydatetime"):
                v = v.to_pydatetime()
            elif hasattr(v, "item"):
                v = v.item()
            c = ws.cell(row=i, column=j, value=v)
            c.font = f()
            c.border = BORDER
            if col in RUPIAH_COLS:
                c.number_format = "#,##0"
                c.alignment = Alignment(horizontal="right")
            elif col in ("tanggal", "tanggal_mulai"):
                c.number_format = "yyyy-mm-dd"
                c.alignment = Alignment(horizontal="center")
            elif isinstance(v, (int, float)):
                c.alignment = Alignment(horizontal="center")
    last = f"{get_column_letter(len(df.columns))}{len(df) + 1}"
    t = Table(displayName=table_name, ref=f"A1:{last}")
    t.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
    ws.add_table(t)
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "B2" if "user_id" in df.columns or "pos_id" in df.columns else "A2"
    for j, col in enumerate(df.columns, 1):
        w = max(len(str(col)), *(len(str(x)) for x in df[col].head(200))) + 3
        ws.column_dimensions[get_column_letter(j)].width = min(max(w, 11), 28)
    ws.sheet_properties.tabColor = "2E75B6"
    return ws

data_sheet("Profil Pengguna", prof, "tblProfil")
data_sheet("Pengeluaran Harian", log, "tblLog")
data_sheet("Pos Fleksibel", pos, "tblPos")
data_sheet("Harga Default", hrg, "tblHarga")

# ------------------------------------------------------------------ Hitung Per Hari (semua rumus)
from datetime import date as _date, datetime as _dt
HARI_INI = _date(2026, 11, 10)
wh = wb.create_sheet("Hitung Per Hari")
wh.sheet_view.showGridLines = False
wh.sheet_properties.tabColor = "548235"
wh["A1"] = "HITUNG PER HARI DAN PEMOTONGAN UANG SAKU"
wh["A1"].font = f(True, 14, NAVY)
wh["A2"] = ("Semua kolom dihitung otomatis dengan rumus dari sheet Profil Pengguna. Pengeluaran tetap per hari = nominal / N hari. "
            "Belanja bahan masak (per minggu / 7 hari) ikut dipotong bagi pengguna yang memasak. "
            "Makan (bagi yang membeli), jajan, dan rokok tidak ikut dipotong karena dihitung lewat log harian (EWMA).")
wh["A2"].font = f(False, 9, "595959", italic=True)
wh["A3"] = "Hari per periode (asumsi)"
wh["A3"].font = f(True)
wh["D3"] = 30
wh["D3"].font = Font(name=FONT, size=10, bold=True, color="0000FF")
wh["D3"].fill = PatternFill("solid", fgColor="FFFF00")
wh["D3"].alignment = Alignment(horizontal="center")
wh["D3"].border = BORDER
wh["E3"] = "Asumsi: 1 bulan = 30 hari, sama dengan pembagi normalisasi pada program. Ubah di sini bila perlu."
wh["E3"].font = f(False, 9, "595959", italic=True)
wh["A4"] = "Hari per minggu (belanja masak)"
wh["A4"].font = f(True)
wh["D4"] = 7
wh["D4"].font = Font(name=FONT, size=10, bold=True, color="0000FF")
wh["D4"].fill = PatternFill("solid", fgColor="FFFF00")
wh["D4"].alignment = Alignment(horizontal="center")
wh["D4"].border = BORDER
wh["E4"] = "Belanja bahan dicatat per minggu, jadi per hari = belanja / 7."
wh["E4"].font = f(False, 9, "595959", italic=True)

H_HEAD = ["user_id", "tanggal_mulai", "Hari tercatat di log", "Uang saku awal (Rp)",
          "Kos per hari (Rp)", "Listrik per hari (Rp)", "Laundry per hari (Rp)", "Transport per hari (Rp)",
          "Internet per hari (Rp)", "Belanja masak per hari (Rp)", "Total tetap per hari (Rp)", "Total tetap per periode (Rp)",
          "Sisa uang saku setelah dipotong (Rp)", "Batas pengeluaran per hari (Rp)"]
HR0 = 5                      # baris header
HF = HR0 + 1                 # baris data pertama
HL = HR0 + len(prof)         # baris data terakhir
for j, t in enumerate(H_HEAD, 1):
    c = wh.cell(row=HR0, column=j, value=t)
    c.font = f(True, 10, "FFFFFF"); c.fill = PatternFill("solid", fgColor=NAVY)
    c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True); c.border = BORDER
wh.row_dimensions[HR0].height = 46
PP = "'Profil Pengguna'!"
for k in range(len(prof)):
    i = HF + k          # baris di sheet ini
    r_ = 2 + k          # baris yang sama di Profil Pengguna
    fm = [
        f"={PP}A{r_}", f"={PP}C{r_}", f"=COUNTIF('Pengeluaran Harian'!$A:$A,A{i})", f"={PP}B{r_}",
        f"={PP}E{r_}/$D$3",
        f"=IFERROR({PP}G{r_}/{PP}H{r_},0)", f"=IFERROR({PP}J{r_}/{PP}K{r_},0)",
        f"=IFERROR({PP}P{r_}/{PP}Q{r_},0)", f"=IFERROR({PP}S{r_}/{PP}T{r_},0)",
        f'=IF({PP}M{r_}="masak",IFERROR({PP}Y{r_}/$D$4,0),0)',
        f"=SUM(E{i}:J{i})", f"=K{i}*$D$3", f"=D{i}-L{i}", f"=M{i}/$D$3",
    ]
    for j, v in enumerate(fm, 1):
        c = wh.cell(row=i, column=j, value=v)
        c.font = f(bold=(j == 14)); c.border = BORDER
        if j == 2:
            c.number_format = "yyyy-mm-dd"; c.alignment = Alignment(horizontal="center")
        elif j in (1, 3):
            c.alignment = Alignment(horizontal="center")
        else:
            c.number_format = "#,##0"; c.alignment = Alignment(horizontal="right")
        if j in (13, 14):
            c.fill = PatternFill("solid", fgColor="E2EFDA")
tH = Table(displayName="tblHitung", ref=f"A{HR0}:N{HL}")
tH.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
wh.add_table(tH)
# ringkasan di bawah tabel
for n, (lab, fn) in enumerate([("Rata-rata", "AVERAGE"), ("Minimum", "MIN"), ("Maksimum", "MAX")]):
    rr = HL + 2 + n
    wh.cell(row=rr, column=1, value=lab).font = f(True)
    for j in range(4, 15):
        col = get_column_letter(j)
        c = wh.cell(row=rr, column=j, value=f"={fn}({col}{HF}:{col}{HL})")
        c.font = f(True); c.number_format = "#,##0"; c.alignment = Alignment(horizontal="right")
    for j in range(1, 15):
        wh.cell(row=rr, column=j).fill = PatternFill("solid", fgColor=GREY)
        wh.cell(row=rr, column=j).border = BORDER
for j, w in enumerate([10, 14, 12, 16, 14, 14, 14, 15, 14, 16, 16, 17, 20, 18], 1):
    wh.column_dimensions[get_column_letter(j)].width = w
wh.freeze_panes = f"B{HF}"

# ------------------------------------------------------------------ Kamus Kolom
kamus = [
    # sheet, kolom, tipe, satuan, penjelasan
    ("Profil Pengguna", "user_id", "Teks", "-", "ID pengguna simulasi (U001-U075)."),
    ("Profil Pengguna", "uang_saku_bulanan", "Angka", "Rp / 30 hari", "Uang saku per periode. Rentang mengikuti skenario kos/listrik (lihat sheet Keterangan)."),
    ("Profil Pengguna", "tanggal_mulai", "Tanggal", "yyyy-mm-dd", "Awal periode uang saku. Ada 5 kelompok: 0, 7, 14, 21, dan 29 hari sebelum 10 Nov 2026 (sama dengan versi 1)."),
    ("Profil Pengguna", "kos_status", "Pilihan", "-", "bayar_sendiri atau dibayarin_ortu."),
    ("Profil Pengguna", "kos_nominal", "Angka", "Rp / bulan (30 hari)", "Biaya kos. 0 jika dibayarin ortu."),
    ("Profil Pengguna", "listrik_status", "Pilihan", "-", "termasuk_kos, dibayarin_ortu, atau bayar_sendiri."),
    ("Profil Pengguna", "listrik_nominal", "Angka", "Rp / siklus", "Biaya listrik per siklus. 0 jika tidak bayar sendiri."),
    ("Profil Pengguna", "listrik_frekuensi_hari", "Angka", "hari", "N = jumlah hari satu siklus bayar listrik (7 = mingguan)."),
    ("Profil Pengguna", "laundry_status", "Pilihan", "-", "termasuk_kos, dibayarin_ortu, bayar_sendiri, atau cuci_sendiri."),
    ("Profil Pengguna", "laundry_nominal", "Angka", "Rp / siklus", "Biaya laundry (bayar_sendiri) atau deterjen (cuci_sendiri). 0 untuk pilihan lain."),
    ("Profil Pengguna", "laundry_frekuensi_hari", "Angka", "hari", "N siklus laundry (4 = tiap 4 hari; 30 = bulanan untuk deterjen)."),
    ("Profil Pengguna", "makan_per_hari", "Angka", "kali", "Frekuensi makan per hari: 2 atau 3."),
    ("Profil Pengguna", "makan_mode", "Pilihan", "-", "beli atau masak."),
    ("Profil Pengguna", "harga_makan_default", "Angka", "Rp / kali makan", "Beli: Rp10.000-30.000 per kali. Masak: belanja_masak_mingguan / 7 hari / jumlah makan per hari (hanya keterangan, belanja bahan yang dipotong)."),
    ("Profil Pengguna", "transport_tipe", "Pilihan", "-", "umum atau pribadi."),
    ("Profil Pengguna", "transport_nominal", "Angka", "Rp / siklus", "Umum Rp10.000; pribadi (bensin) Rp30.000."),
    ("Profil Pengguna", "transport_frekuensi_hari", "Angka", "hari", "N siklus transport (umum = 1, pribadi = 4)."),
    ("Profil Pengguna", "wifi_kosan", "Pilihan", "-", "ya jika kos menyediakan wifi, tidak jika tidak ada."),
    ("Profil Pengguna", "internet_nominal", "Angka", "Rp / siklus", "Biaya paket internet. 0 jika tidak membeli paket (cukup wifi kos)."),
    ("Profil Pengguna", "internet_frekuensi_hari", "Angka", "hari", "N siklus paket: 1 (harian), 7 (mingguan), 30 (bulanan)."),
    ("Profil Pengguna", "merokok", "Pilihan", "-", "ya atau tidak."),
    ("Profil Pengguna", "batang_per_hari", "Angka", "batang", "Rokok per hari (5-12). 0 jika tidak merokok."),
    ("Profil Pengguna", "harga_per_bungkus", "Angka", "Rp / bungkus", "Harga bungkus isi 12 batang (Rp15.000-35.000). 0 jika tidak merokok."),
    ("Profil Pengguna", "batas_rokok_harian", "Angka", "Rp / hari", "Batas rokok harian = 8 batang x (harga bungkus / 12)."),
    ("Profil Pengguna", "belanja_masak_mingguan", "Angka", "Rp / minggu", "VERSI 2. Belanja bahan bagi yang memasak (Rp200.000-250.000 per minggu). 0 bagi yang membeli makan. Dipotong di awal: per hari = belanja / 7."),
    ("Pengeluaran Harian", "user_id", "Teks", "-", "Merujuk ke user_id pada sheet Profil Pengguna."),
    ("Pengeluaran Harian", "tanggal", "Tanggal", "yyyy-mm-dd", "Tanggal pencatatan. Semua pengguna berakhir di 2026-11-10."),
    ("Pengeluaran Harian", "makan", "Angka", "Rp", "Total makan hari itu bagi yang membeli (bervariasi sekitar +/-20% dari harga default). Bagi yang memasak selalu 0, karena belanja bahan sudah dipotong di awal."),
    ("Pengeluaran Harian", "jajan", "Angka", "Rp", "VERSI 2. Jajan atau makan di luar, opsional per hari (Rp5.000-20.000). Frekuensinya berbeda tiap pengguna, ada yang tidak pernah jajan."),
    ("Pengeluaran Harian", "tugas_fotokopi", "Angka", "Rp", "Fotokopi/tugas. Muncul sekitar 1x per minggu pada hari acak, selain itu Rp0."),
    ("Pengeluaran Harian", "hiburan", "Angka", "Rp", "Hiburan Rp50.000-150.000 sekitar 1x per minggu, lebih sering di akhir pekan."),
    ("Pengeluaran Harian", "rokok", "Angka", "Rp", "Rokok harian (0 bagi non-perokok)."),
    ("Pengeluaran Harian", "lainnya", "Angka", "Rp", "Pengeluaran kecil lain, muncul sekitar 30% hari."),
    ("Pengeluaran Harian", "total_harian", "Angka", "Rp", "Jumlah kolom makan sampai lainnya. Makan, jajan, dan lainnya dipakai sebagai input EWMA."),
    ("Pos Fleksibel", "pos_id", "Teks", "-", "ID pilihan pos (P01-P12)."),
    ("Pos Fleksibel", "nama_pos", "Teks", "-", "Nama pilihan pengeluaran fleksibel."),
    ("Pos Fleksibel", "kategori", "Pilihan", "-", "hiburan atau tugas."),
    ("Pos Fleksibel", "biaya", "Angka", "Rp", "Biaya pilihan tersebut."),
    ("Pos Fleksibel", "prioritas", "Angka", "skala 1-10", "Makin tinggi makin penting. Density greedy = prioritas / biaya."),
    ("Harga Default", "item_id", "Teks", "-", "ID item (H01-H08)."),
    ("Harga Default", "item", "Teks", "-", "Nama item patokan harga."),
    ("Harga Default", "harga_default", "Angka", "Rp", "Harga patokan awal pada form (bisa diubah pengguna)."),
    ("Hitung Per Hari", "user_id", "Teks", "-", "Diambil dari sheet Profil Pengguna (rumus)."),
    ("Hitung Per Hari", "tanggal_mulai", "Tanggal", "yyyy-mm-dd", "Diambil dari Profil Pengguna. Menentukan kelompok pengguna."),
    ("Hitung Per Hari", "Hari tercatat di log", "Angka", "hari", "Jumlah baris pengguna tersebut di sheet Pengeluaran Harian (COUNTIF)."),
    ("Hitung Per Hari", "Uang saku awal (Rp)", "Angka", "Rp", "Uang saku per periode, dari Profil Pengguna."),
    ("Hitung Per Hari", "Kos per hari (Rp)", "Angka", "Rp / hari", "kos_nominal / hari per periode (30). Rp0 bila dibayarin ortu."),
    ("Hitung Per Hari", "Listrik per hari (Rp)", "Angka", "Rp / hari", "listrik_nominal / listrik_frekuensi_hari."),
    ("Hitung Per Hari", "Laundry per hari (Rp)", "Angka", "Rp / hari", "laundry_nominal / laundry_frekuensi_hari."),
    ("Hitung Per Hari", "Transport per hari (Rp)", "Angka", "Rp / hari", "transport_nominal / transport_frekuensi_hari."),
    ("Hitung Per Hari", "Internet per hari (Rp)", "Angka", "Rp / hari", "internet_nominal / internet_frekuensi_hari. Rp0 jika hanya memakai wifi kos."),
    ("Hitung Per Hari", "Belanja masak per hari (Rp)", "Angka", "Rp / hari", "VERSI 2. belanja_masak_mingguan / 7, hanya bagi yang memasak. Rp0 bagi yang membeli makan."),
    ("Hitung Per Hari", "Total tetap per hari (Rp)", "Angka", "Rp / hari", "Jumlah kos, listrik, laundry, transport, internet, dan belanja masak per hari. Makan (beli), jajan, dan rokok tidak termasuk."),
    ("Hitung Per Hari", "Total tetap per periode (Rp)", "Angka", "Rp", "Total tetap per hari x hari per periode (30). Dana ini dikunci di awal."),
    ("Hitung Per Hari", "Sisa uang saku setelah dipotong (Rp)", "Angka", "Rp", "Uang saku awal dikurangi total tetap per periode. Menjadi dana pengeluaran variabel."),
    ("Hitung Per Hari", "Batas pengeluaran per hari (Rp)", "Angka", "Rp / hari", "Sisa uang saku dibagi hari per periode. Dibandingkan dengan prediksi EWMA."),
]
wk = wb.create_sheet("Kamus Kolom")
wk.sheet_view.showGridLines = False
heads = ["Sheet", "Kolom", "Tipe", "Satuan", "Penjelasan"]
for j, h in enumerate(heads, 1):
    c = wk.cell(row=1, column=j, value=h)
    c.font = f(True, 10, "FFFFFF"); c.fill = PatternFill("solid", fgColor=NAVY)
    c.alignment = Alignment(horizontal="center", vertical="center"); c.border = BORDER
for i, r in enumerate(kamus, 2):
    for j, v in enumerate(r, 1):
        c = wk.cell(row=i, column=j, value=v)
        c.font = f(); c.border = BORDER
        c.alignment = Alignment(vertical="top", wrap_text=(j == 5))
        if i % 2 == 1:
            c.fill = PatternFill("solid", fgColor=GREY)
for col, w in zip("ABCDE", [20, 26, 10, 20, 85]):
    wk.column_dimensions[col].width = w
wk.freeze_panes = "A2"
wk.row_dimensions[1].height = 24
wk.sheet_properties.tabColor = "7F7F7F"

# ------------------------------------------------------------------ Keterangan
ws = ws0
ws.sheet_view.showGridLines = False
ws.sheet_properties.tabColor = NAVY
for col, w in zip("ABCDEF", [3, 34, 22, 16, 16, 62]):
    ws.column_dimensions[col].width = w

def section(r, text):
    for c in range(2, 7):
        ws.cell(row=r, column=c).fill = PatternFill("solid", fgColor=NAVY)
    ws.cell(row=r, column=2, value=text).font = f(True, 11, "FFFFFF")
    ws.row_dimensions[r].height = 20

def table_header(r, labels):
    for j, t in enumerate(labels, 2):
        c = ws.cell(row=r, column=j, value=t)
        c.font = f(True); c.fill = PatternFill("solid", fgColor=LIGHT)
        c.border = BORDER; c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

def cell(r, c, v, bold=False, align=None, fmt=None, wrap=False, border=True):
    x = ws.cell(row=r, column=c, value=v)
    x.font = f(bold)
    if border: x.border = BORDER
    x.alignment = Alignment(horizontal=align, vertical="top", wrap_text=wrap)
    if fmt: x.number_format = fmt
    return x

ws["B1"] = "DATA SIMULASI PROYEK AKHIR (VERSI 2)"
ws["B1"].font = f(True, 16, NAVY)
ws["B2"] = "Sistem Pengatur Uang Saku Mahasiswa Kos dengan Alokasi Budget Harian dan Peringatan Estimasi Uang Habis"
ws["B2"].font = f(False, 10, "595959", italic=True)

r = 4
section(r, "A. IDENTITAS"); r += 1
for k, v in [("Nama", "Railene Akbillah Ramadhan Haryanto"), ("NPM", "4524210081"),
             ("Mata Kuliah", "Intelligent System - B"), ("Dosen Pengampu", "Febri Maspiyanti, S.Kom., M.Kom"),
             ("Program Studi", "Teknik Informatika, Universitas Pancasila"),
             ("Konsentrasi", "Logical thinking dan pembuatan program (pemrograman)"),
             ("Bahasa Pemrograman", "Python (prototipe web dengan Streamlit)"),
             ("Keperluan", "Pengumpulan data untuk membangun model dan prototipe web")]:
    cell(r, 2, k, True)
    ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=6)
    cell(r, 3, v)
    for c in range(4, 7): ws.cell(row=r, column=c).border = BORDER
    r += 1

r += 1
section(r, "B. DAFTAR SHEET"); r += 1
table_header(r, ["Sheet", "Jumlah baris data", "Jumlah kolom", "Fungsi dalam program", ""])
ws.merge_cells(start_row=r, start_column=5, end_row=r, end_column=6); r += 1
sheets = [
    ("Profil Pengguna", "tblProfil", 25, "Pengaturan tiap pengguna (dropdown kos/listrik/laundry, makan, transport, internet, rokok). Dasar rule-based dan normalisasi per hari."),
    ("Pengeluaran Harian", "tblLog", 9, "Log pengeluaran variabel per hari (makan, jajan, tugas, hiburan, rokok, lainnya). Dijumlahkan per tanggal lalu dipakai untuk prediksi EWMA."),
    ("Pos Fleksibel", "tblPos", 5, "Pilihan pengeluaran hiburan dan tugas beserta biaya dan prioritas. Dipakai untuk greedy (prioritas / biaya)."),
    ("Harga Default", "tblHarga", 3, "Harga patokan awal pada form yang bisa diubah pengguna."),
    ("Hitung Per Hari", "tblHitung", 14, "Pengeluaran tetap per hari tiap pos, pemotongan dari uang saku, sisa uang, dan batas pengeluaran per hari (semua rumus)."),
    ("Kamus Kolom", None, 5, "Penjelasan setiap kolom: tipe, satuan, dan artinya."),
]
for name, tbl, ncol, fungsi in sheets:
    c = cell(r, 2, name, True)
    c.hyperlink = f"#'{name}'!A1"; c.font = Font(name=FONT, size=10, bold=True, color="0563C1", underline="single")
    if name == "Hitung Per Hari":
        cell(r, 3, f"=COUNTA('{name}'!A{HF}:A{HL})", align="center", fmt="#,##0")
    else:
        cell(r, 3, f"=COUNTA('{name}'!A:A)-1", align="center", fmt="#,##0")
    cell(r, 4, ncol, align="center")
    ws.merge_cells(start_row=r, start_column=5, end_row=r, end_column=6)
    cell(r, 5, fungsi, wrap=True)
    ws.cell(row=r, column=6).border = BORDER
    ws.row_dimensions[r].height = 42
    r += 1

r += 1
section(r, "C. CARA DATA DIBUAT"); r += 1
notes = [
    "Seluruh data adalah DATA SIMULASI (sintetis), dibangkitkan dengan program Python dari rentang dan persentase yang ditentukan sendiri berdasarkan kebiasaan pengeluaran mahasiswa kos. Bukan data pribadi asli.",
    "Jumlah pengguna 75 orang, dibagi 5 kelompok x 15 orang menurut awal periode: hari ini (10 Nov 2026), 1 minggu, 2 minggu, 3 minggu, dan sekitar 1 bulan sebelumnya. Seluruh log berakhir 10 Nov 2026.",
    "Pengeluaran tetap (kos, listrik, laundry, transport, internet) tidak dicatat di log, tetapi dihitung per hari dari profil dengan rumus nominal / N hari. Log hanya berisi pengeluaran variabel.",
    "Pembagi satu bulan adalah 30 hari. Perilaku pengeluaran dibagi tiga tipe: hemat (sekitar 0,8x), normal (1,0x), dan boros (sekitar 1,3-1,4x). Tipe ini hanya dipakai saat membangkitkan data dan tidak ada di file.",
    "Pembangkitan memakai seed acak 42 sehingga hasilnya dapat diulang persis.",
    "VERSI 2 dibuat dari versi 1 (Data_Simulasi_Proyek_Akhir.xlsx) dengan tiga perubahan: (1) pengguna yang memasak diberi kolom belanja_masak_mingguan, dan belanja bahan itu dipotong di awal seperti pengeluaran tetap (belanja / 7 hari); (2) kolom makan pada log pengguna yang memasak dikosongkan agar tidak terhitung dua kali; (3) kolom jajan ditambahkan di log (opsional per hari, dibangkitkan dengan seed 2026 terpisah). Profil lain, kelompok, dan log selain itu sama dengan versi 1.",
    "Kelompok \"hari ini\" hanya memiliki 1 hari catatan sebagai kasus pengguna baru: data belum cukup untuk EWMA, sehingga program hanya menampilkan batas harian dari alokasi dan keterangan \"data belum cukup\".",
    "Alur alokasi: uang saku lebih dulu dipotong seluruh pengeluaran tetap (lihat sheet Hitung Per Hari), sisanya menjadi dana pengeluaran variabel yang dibagi 30 hari menjadi batas pengeluaran per hari. EWMA dihitung terpisah dari log harian, lalu dibandingkan dengan batas tersebut untuk memunculkan peringatan.",
]
for n in notes:
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=6)
    x = ws.cell(row=r, column=2, value="•  " + n)
    x.font = f(); x.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[r].height = 44
    r += 1

r += 1
section(r, "D. KELOMPOK PENGGUNA DAN USER ID (dihitung dari sheet Profil Pengguna)"); r += 1
table_header(r, ["Kelompok", "tanggal_mulai", "Baris log / pengguna", "Jumlah pengguna", "Daftar user_id"]); r += 1
for tgl, g in sorted(prof.groupby("tanggal_mulai").user_id.apply(list).items(), reverse=True):
    sel = (HARI_INI - tgl.date()).days
    nama = {0: "Hari ini", 7: "1 minggu lalu", 14: "2 minggu lalu", 21: "3 minggu lalu"}.get(sel, "Sekitar 1 bulan lalu")
    cell(r, 2, nama, True)
    cell(r, 3, tgl.to_pydatetime(), align="center", fmt="yyyy-mm-dd")
    cell(r, 4, f"=MAX('Pengeluaran Harian'!$B:$B)-C{r}+1", align="center", fmt="0")
    cell(r, 5, f"=COUNTIF('Profil Pengguna'!$C:$C,C{r})", align="center", fmt="0")
    cell(r, 6, ", ".join(sorted(g)), wrap=True)
    ws.row_dimensions[r].height = 30
    r += 1
ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=6)
x = ws.cell(row=r, column=2, value="Pola cepat: ID berakhiran 1 atau 6 = hari ini; 2 atau 7 = 1 minggu lalu; 3 atau 8 = 2 minggu lalu; 4 atau 9 = 3 minggu lalu; 0 atau 5 = sekitar 1 bulan lalu.")
x.font = f(False, 9, "595959", italic=True); x.alignment = Alignment(wrap_text=True, vertical="top")
ws.row_dimensions[r].height = 28
r += 2

section(r, "E. KOMPOSISI PENGGUNA (dihitung dari sheet Profil Pengguna)"); r += 1
table_header(r, ["Skenario kos dan listrik", "Jumlah", "Persen", "Rentang uang saku (Rp)", "Keterangan"]); r += 1
skenario = [
    ("dibayarin_ortu", "termasuk_kos", "2.000.000 - 4.000.000", "Kos dibayarin, listrik termasuk kos"),
    ("bayar_sendiri", "termasuk_kos", "4.000.000 - 6.000.000", "Kos bayar sendiri, listrik termasuk kos"),
    ("dibayarin_ortu", "bayar_sendiri", "3.000.000 - 4.500.000", "Kos dibayarin, listrik bayar sendiri"),
    ("bayar_sendiri", "bayar_sendiri", "5.000.000 - 6.500.000", "Kos dan listrik bayar sendiri"),
    ("bayar_sendiri", "dibayarin_ortu", "4.500.000 - 6.000.000", "Kos bayar sendiri, listrik dibayarin ortu"),
]
r0 = r
for kos, lis, rng, ket in skenario:
    cell(r, 2, f"{kos} | {lis}")
    cell(r, 3, f"=COUNTIFS('Profil Pengguna'!$D:$D,\"{kos}\",'Profil Pengguna'!$F:$F,\"{lis}\")", align="center")
    cell(r, 4, f"=C{r}/$C${r0 + len(skenario)}", align="center", fmt="0%")
    cell(r, 5, rng, align="center")
    cell(r, 6, ket)
    r += 1
cell(r, 2, "Total", True)
cell(r, 3, f"=SUM(C{r0}:C{r - 1})", True, "center")
cell(r, 4, f"=SUM(D{r0}:D{r - 1})", True, "center", "0%")
cell(r, 5, ""); cell(r, 6, "")
for c in range(2, 7): ws.cell(row=r, column=c).fill = PatternFill("solid", fgColor=GREY)
r += 2

table_header(r, ["Atribut lain", "Pilihan", "Jumlah", "Persen", "Keterangan"]); r += 1
P = "'Profil Pengguna'!"
atribut = [
    ("Laundry", "bayar_sendiri", f'=COUNTIF({P}$I:$I,"bayar_sendiri")', "Rp35.000 tiap 4 hari"),
    ("Laundry", "termasuk_kos", f'=COUNTIF({P}$I:$I,"termasuk_kos")', ""),
    ("Laundry", "dibayarin_ortu", f'=COUNTIF({P}$I:$I,"dibayarin_ortu")', ""),
    ("Laundry", "cuci_sendiri", f'=COUNTIF({P}$I:$I,"cuci_sendiri")', "Deterjen Rp20.000-30.000 per bulan"),
    ("Makan per hari", "2 kali", f'=COUNTIF({P}$L:$L,2)', ""),
    ("Makan per hari", "3 kali", f'=COUNTIF({P}$L:$L,3)', ""),
    ("Cara makan", "beli", f'=COUNTIF({P}$M:$M,"beli")', "Rp10.000-30.000 per kali makan"),
    ("Cara makan", "masak", f'=COUNTIF({P}$M:$M,"masak")', "Belanja bahan Rp200.000-250.000 per minggu, dipotong di awal"),
    ("Transport", "umum", f'=COUNTIF({P}$O:$O,"umum")', "Rp10.000 per hari"),
    ("Transport", "pribadi", f'=COUNTIF({P}$O:$O,"pribadi")', "Rp30.000 tiap 4 hari"),
    ("Internet", "wifi kos tanpa paket", f'=COUNTIFS({P}$R:$R,"ya",{P}$S:$S,0)', "Cukup wifi kos"),
    ("Internet", "wifi kos dan beli paket", f'=COUNTIFS({P}$R:$R,"ya",{P}$S:$S,">0")', "Paket Rp5.000/hari, Rp30.000/minggu, atau Rp100.000/bulan"),
    ("Internet", "tanpa wifi (beli paket)", f'=COUNTIF({P}$R:$R,"tidak")', ""),
    ("Merokok", "perokok", f'=COUNTIF({P}$U:$U,"ya")', "5-12 batang per hari, bungkus Rp15.000-35.000 isi 12"),
    ("Merokok", "bukan perokok", f'=COUNTIF({P}$U:$U,"tidak")', ""),
]
ra = r
for a, pil, fm, ket in atribut:
    cell(r, 2, a); cell(r, 3, pil, align="center")
    cell(r, 4, fm, align="center")
    cell(r, 5, f"=D{r}/COUNTA({P}$A:$A)+0*0", align="center", fmt="0%")
    ws.cell(row=r, column=5).value = f"=D{r}/(COUNTA({P}$A:$A)-1)"
    cell(r, 6, ket)
    r += 1

r += 1
section(r, "F. RINGKASAN LOG PENGELUARAN HARIAN"); r += 1
L = "'Pengeluaran Harian'!"
ring = [
    ("Jumlah catatan (baris)", f"=COUNTA({L}$A:$A)-1", "#,##0"),
    ("Tanggal terakhir pencatatan", f"=MAX({L}$B:$B)", "yyyy-mm-dd"),
    ("Tanggal paling awal pencatatan", f"=MIN({L}$B:$B)", "yyyy-mm-dd"),
    ("Rata-rata total pengeluaran variabel per hari (Rp)", f"=AVERAGE({L}$I:$I)", "#,##0"),
    ("Pengeluaran harian tertinggi (Rp)", f"=MAX({L}$I:$I)", "#,##0"),
]
for k, fm, nf in ring:
    cell(r, 2, k, True)
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4)
    for c in (3, 4): ws.cell(row=r, column=c).border = BORDER
    cell(r, 5, fm, align="center", fmt=nf)
    r += 1

ws.cell(row=r + 1, column=2, value="Catatan: angka pada bagian D sampai F dihitung otomatis dengan rumus dari sheet data, sehingga selalu cocok dengan isi data.").font = f(False, 9, "7F7F7F", italic=True)
ws.freeze_panes = "A4"

# print setup
for s in wb.worksheets:
    s.page_setup.orientation = "landscape"
    s.page_setup.fitToWidth = 1
    s.page_setup.fitToHeight = 0
    s.sheet_properties.pageSetUpPr.fitToPage = True

wb.save(OUT)
print("saved", OUT)
