-- =====================================================================
-- SakuKos - skema database Supabase (Paket 8)
-- Cara pakai: Supabase > SQL Editor > New query > tempel seluruh isi file ini > Run.
-- Aman dijalankan ulang, juga di atas skema Paket 8 (otomatis diperbarui; datanya tetap).
-- Prinsip keamanan: setiap tabel dikunci dengan Row Level Security (RLS);
-- pengguna yang login HANYA bisa melihat dan mengubah baris miliknya sendiri.
-- =====================================================================

-- 1) PROFIL (satu baris per akun) ------------------------------------
create table if not exists public.profil (
  user_id                  uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  uang_saku_bulanan        numeric not null default 0 check (uang_saku_bulanan >= 0),
  tanggal_mulai            date    not null default current_date,
  kos_status               text    not null default 'dibayarin_ortu',
  kos_nominal              numeric not null default 0 check (kos_nominal >= 0),
  listrik_status           text    not null default 'termasuk_kos',
  listrik_nominal          numeric not null default 0 check (listrik_nominal >= 0),
  listrik_frekuensi_hari   integer not null default 7  check (listrik_frekuensi_hari > 0),
  laundry_status           text    not null default 'termasuk_kos',
  laundry_nominal          numeric not null default 0 check (laundry_nominal >= 0),
  laundry_frekuensi_hari   integer not null default 4  check (laundry_frekuensi_hari > 0),
  makan_per_hari           integer not null default 3  check (makan_per_hari >= 0),
  makan_mode               text    not null default 'beli',
  harga_makan_default      numeric not null default 15000 check (harga_makan_default >= 0),
  transport_tipe           text    not null default 'umum',
  transport_nominal        numeric not null default 10000 check (transport_nominal >= 0),
  transport_frekuensi_hari integer not null default 1  check (transport_frekuensi_hari > 0),
  wifi_kosan               text    not null default 'ya',
  internet_nominal         numeric not null default 0 check (internet_nominal >= 0),
  internet_frekuensi_hari  integer not null default 30 check (internet_frekuensi_hari > 0),
  merokok                  text    not null default 'tidak',
  batang_per_hari          integer not null default 0 check (batang_per_hari >= 0),
  harga_per_bungkus        numeric not null default 0 check (harga_per_bungkus >= 0),
  batas_rokok_harian       numeric not null default 0 check (batas_rokok_harian >= 0),
  belanja_masak_mingguan   numeric not null default 0 check (belanja_masak_mingguan >= 0),
  saldo_darurat_awal       numeric not null default 0 check (saldo_darurat_awal >= 0),
  saldo_tabungan_awal      numeric not null default 0 check (saldo_tabungan_awal >= 0),
  dibuat                   timestamptz not null default now()
);

-- 2) ANGGARAN FLEKSIBEL (fotokopi & hiburan per minggu) --------------
create table if not exists public.anggaran_fleksibel (
  user_id           uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  fotokopi_mingguan numeric not null default 40000  check (fotokopi_mingguan >= 0),
  hiburan_mingguan  numeric not null default 100000 check (hiburan_mingguan >= 0)
);

-- 3) LOG HARIAN (satu baris per akun per tanggal) --------------------
create table if not exists public.log_harian (
  user_id        uuid not null default auth.uid() references auth.users(id) on delete cascade,
  tanggal        date not null,
  makan          numeric not null default 0 check (makan >= 0),
  jajan          numeric not null default 0 check (jajan >= 0),
  tugas_fotokopi numeric not null default 0 check (tugas_fotokopi >= 0),
  hiburan        numeric not null default 0 check (hiburan >= 0),
  rokok          numeric not null default 0 check (rokok >= 0),
  lainnya        numeric not null default 0 check (lainnya >= 0),
  total_harian   numeric generated always as (makan + jajan + tugas_fotokopi + hiburan + rokok + lainnya) stored,
  primary key (user_id, tanggal)
);

-- 4) RIWAYAT DANA (setor / tarik / keluar) ---------------------------
create table if not exists public.riwayat_dana (
  id      bigint generated always as identity primary key,
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  waktu   timestamptz not null default now(),
  jenis   text not null check (jenis in ('setor','tarik','keluar')),
  akun    text not null check (akun in ('darurat','tabungan','harian')),
  jumlah  numeric not null check (jumlah > 0),
  alasan  text not null default '',
  catatan text not null default ''
);

-- 5) POS PILIHAN (pos fleksibel yang disimpan) -----------------------
create table if not exists public.pos_pilihan (
  user_id   uuid not null default auth.uid() references auth.users(id) on delete cascade,
  pos_id    text not null,
  nama_pos  text not null,
  kategori  text not null default '',
  biaya     numeric not null check (biaya >= 0),            -- 0 hanya untuk baris penanda '__kosong__'
  prioritas integer not null check (prioritas between 0 and 10),
  primary key (user_id, pos_id)
);
-- pembaruan untuk skema Paket 8 (batas lama: biaya > 0, prioritas 1-10)
alter table public.pos_pilihan drop constraint if exists pos_pilihan_biaya_check;
alter table public.pos_pilihan drop constraint if exists pos_pilihan_prioritas_check;
alter table public.pos_pilihan add constraint pos_pilihan_biaya_check check (biaya >= 0);
alter table public.pos_pilihan add constraint pos_pilihan_prioritas_check check (prioritas between 0 and 10);

-- 6) TUJUAN TABUNGAN (ID berbentuk teks T001, T002, ... per akun) ---
-- Skema Paket 8 memakai ID uuid. Kalau masih begitu, kedua tabel (masih kosong) dibuat ulang.
do $$
begin
  if exists (select 1 from information_schema.columns
             where table_schema = 'public' and table_name = 'tujuan'
               and column_name = 'tujuan_id' and data_type = 'uuid') then
    drop table public.riwayat_tujuan;
    drop table public.tujuan;
  end if;
end $$;

create table if not exists public.tujuan (
  tujuan_id text not null,
  user_id   uuid not null default auth.uid() references auth.users(id) on delete cascade,
  nama      text not null,
  target    numeric not null default 0 check (target >= 0),      -- 0 = tanpa target
  persen    numeric not null default 0 check (persen between 0 and 100),
  status    text not null default 'aktif' check (status in ('aktif','dicairkan','dihapus')),
  dibuat    timestamptz not null default now(),
  primary key (user_id, tujuan_id)
);

create table if not exists public.riwayat_tujuan (
  id        bigint generated always as identity primary key,
  user_id   uuid not null default auth.uid() references auth.users(id) on delete cascade,
  tujuan_id text not null,
  waktu     timestamptz not null default now(),
  jenis     text not null check (jenis in ('masuk','keluar','hapus')),
  jumlah    numeric not null check (jumlah >= 0),
  catatan   text not null default '',
  foreign key (user_id, tujuan_id) references public.tujuan (user_id, tujuan_id) on delete cascade
);

-- 7) KUNCI SEMUA TABEL DENGAN RLS ------------------------------------
-- Satu kebijakan per tabel: baris hanya terlihat/bisa diubah kalau user_id = akun yang login.
do $$
declare t text;
begin
  foreach t in array array['profil','anggaran_fleksibel','log_harian','riwayat_dana',
                           'pos_pilihan','tujuan','riwayat_tujuan']
  loop
    execute format('alter table public.%I enable row level security', t);
    execute format('drop policy if exists pemilik on public.%I', t);
    execute format(
      'create policy pemilik on public.%I for all to authenticated '
      'using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id)', t);
  end loop;
end $$;

-- 8) IZIN AKSES API --------------------------------------------------
-- Hanya akun yang sudah login ("authenticated") yang boleh memakai tabel via API.
-- Pengunjung tanpa login ("anon") tidak diberi izin sama sekali.
grant usage on schema public to authenticated;
grant select, insert, update, delete on
  public.profil, public.anggaran_fleksibel, public.log_harian, public.riwayat_dana,
  public.pos_pilihan, public.tujuan, public.riwayat_tujuan
  to authenticated;
grant usage, select on all sequences in schema public to authenticated;
revoke all on
  public.profil, public.anggaran_fleksibel, public.log_harian, public.riwayat_dana,
  public.pos_pilihan, public.tujuan, public.riwayat_tujuan
  from anon;
