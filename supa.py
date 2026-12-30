"""
Koneksi ke Supabase (login + database) memakai REST biasa lewat `requests`.

File ini TIDAK memakai Streamlit supaya mudah diuji. Hanya kunci PUBLIK (publishable/anon)
yang dipakai; keamanan data dijaga oleh Row Level Security di database (supabase/skema.sql).
Kunci rahasia (secret / service_role) tidak pernah dipakai di sini.
"""
from __future__ import annotations

import os
import time

import requests

TIMEOUT = 15  # detik


class SupaError(Exception):
    """Galat dengan pesan berbahasa Indonesia yang boleh langsung ditampilkan ke pengguna."""


def konfigurasi(secrets=None) -> dict | None:
    """Ambil url + key dari secrets Streamlit ([supabase] url/key) atau variabel lingkungan.
    Mengembalikan None kalau belum diatur (aplikasi lalu berjalan hanya dengan mode demo)."""
    url = key = ""
    try:
        if secrets is not None and "supabase" in secrets:
            url = str(secrets["supabase"].get("url", "")).strip()
            key = str(secrets["supabase"].get("key", "")).strip()
    except Exception:   # tidak ada file secrets sama sekali
        pass
    url = url or os.environ.get("SUPABASE_URL", "").strip()
    key = key or os.environ.get("SUPABASE_KEY", "").strip()
    if not url or not key:
        return None
    if key.startswith("sb_secret_") or _peran_jwt(key) == "service_role":
        raise SupaError("Kunci yang dipasang adalah kunci RAHASIA. Pakai kunci publik "
                        "(Publishable key 'sb_publishable_...' atau 'anon') saja.")
    return {"url": url.rstrip("/"), "key": key}


def _peran_jwt(token: str) -> str:
    """Baca klaim 'role' dari kunci berbentuk JWT (tanpa verifikasi). Kosong kalau bukan JWT."""
    import base64, json
    try:
        isi = token.split(".")[1]
        isi += "=" * (-len(isi) % 4)
        return json.loads(base64.urlsafe_b64decode(isi)).get("role", "")
    except Exception:
        return ""


def _pesan_galat(resp) -> str:
    try:
        d = resp.json()
    except Exception:
        d = {}
    teks = " ".join(str(d.get(k, "")) for k in ("msg", "message", "error_description", "error", "error_code")).lower()
    if "invalid login" in teks or "invalid_credentials" in teks:
        return "Email atau password salah."
    if "already registered" in teks or "user_already_exists" in teks:
        return "Email ini sudah terdaftar. Silakan masuk."
    if "email not confirmed" in teks or "email_not_confirmed" in teks:
        return "Email belum dikonfirmasi. Buka inbox email lu dan klik link konfirmasi dulu."
    if "weak_password" in teks or "at least 6" in teks or "password should be" in teks:
        return "Password terlalu lemah (minimal 6 karakter)."
    if "invalid" in teks and "email" in teks or "validate email" in teks:
        return "Format email tidak valid."
    if resp.status_code == 429 or "rate limit" in teks:
        return "Terlalu banyak percobaan. Tunggu beberapa menit lalu coba lagi."
    if resp.status_code in (401, 403) and ("jwt" in teks or "permission" in teks or "row-level" in teks or not teks.strip()):
        return "Akses ditolak oleh database. Cek apakah skema.sql sudah dijalankan dan kunci yang dipasang benar."
    if resp.status_code == 404 or "relation" in teks and "does not exist" in teks or "could not find the table" in teks:
        return "Tabel belum ada di database. Jalankan supabase/skema.sql di SQL Editor dulu."
    return f"Server menjawab galat {resp.status_code}: {(teks.strip() or 'tanpa keterangan')[:200]}"


class Klien:
    """Klien Supabase tipis. `http` boleh diganti objek lain (dipakai untuk pengujian)."""

    def __init__(self, url: str, key: str, http=None):
        self.url, self.key = url.rstrip("/"), key
        self.http = http or requests.Session()
        self.sesi: dict | None = None      # {access_token, refresh_token, expires_at, user_id, email}

    # ----- util -----
    def _header(self, auth: bool = True) -> dict:
        token = self.sesi["access_token"] if (auth and self.sesi) else self.key
        h = {"apikey": self.key, "Content-Type": "application/json"}
        # kunci baru (sb_publishable_...) bukan JWT: jangan dikirim sebagai Bearer
        if token != self.key or not self.key.startswith("sb_"):
            h["Authorization"] = f"Bearer {token}"
        return h

    def _kirim(self, metode: str, jalur: str, **kw):
        try:
            resp = self.http.request(metode, self.url + jalur, timeout=TIMEOUT, **kw)
        except requests.exceptions.RequestException:
            raise SupaError("Tidak bisa terhubung ke Supabase. Cek internet atau alamat Project URL.") from None
        if resp.status_code >= 400:
            raise SupaError(_pesan_galat(resp))
        return resp

    # ----- login -----
    def _simpan_sesi(self, d: dict) -> None:
        user = d.get("user") or {}
        self.sesi = {
            "access_token": d["access_token"],
            "refresh_token": d.get("refresh_token", ""),
            "expires_at": int(d.get("expires_at") or time.time() + int(d.get("expires_in", 3600))),
            "user_id": user.get("id", ""),
            "email": user.get("email", ""),
        }

    def daftar(self, email: str, password: str) -> str:
        """Buat akun. Mengembalikan 'masuk' (langsung login) atau 'konfirmasi' (perlu klik link email)."""
        email = email.strip()
        if not email or "@" not in email:
            raise SupaError("Format email tidak valid.")
        if len(password) < 6:
            raise SupaError("Password minimal 6 karakter.")
        d = self._kirim("POST", "/auth/v1/signup", headers=self._header(auth=False),
                        json={"email": email, "password": password}).json()
        if d.get("access_token"):
            self._simpan_sesi(d)
            return "masuk"
        user = d.get("user") or d
        if user.get("identities") == []:       # email sudah dipakai (Supabase menyamarkan galatnya)
            raise SupaError("Email ini sudah terdaftar. Silakan masuk.")
        return "konfirmasi"

    def masuk(self, email: str, password: str) -> None:
        d = self._kirim("POST", "/auth/v1/token", params={"grant_type": "password"},
                        headers=self._header(auth=False),
                        json={"email": email.strip(), "password": password}).json()
        self._simpan_sesi(d)

    def segarkan(self) -> None:
        if not self.sesi or not self.sesi.get("refresh_token"):
            raise SupaError("Sesi berakhir. Silakan masuk lagi.")
        d = self._kirim("POST", "/auth/v1/token", params={"grant_type": "refresh_token"},
                        headers=self._header(auth=False), json={"refresh_token": self.sesi["refresh_token"]}).json()
        self._simpan_sesi(d)

    def keluar(self) -> None:
        if self.sesi:
            try:
                self._kirim("POST", "/auth/v1/logout", headers=self._header())
            except SupaError:
                pass
        self.sesi = None

    def pastikan_sesi(self) -> None:
        """Perbarui token kalau hampir habis (< 60 detik)."""
        if not self.sesi:
            raise SupaError("Belum masuk.")
        if self.sesi["expires_at"] - time.time() < 60:
            self.segarkan()

    # ----- database (PostgREST) -----
    def pilih(self, tabel: str, **filter_eq) -> list[dict]:
        self.pastikan_sesi()
        params = {"select": "*", **{k: f"eq.{v}" for k, v in filter_eq.items()}}
        return self._kirim("GET", f"/rest/v1/{tabel}", headers=self._header(), params=params).json()

    def upsert(self, tabel: str, baris: dict | list, konflik: str) -> list[dict]:
        self.pastikan_sesi()
        h = {**self._header(), "Prefer": "resolution=merge-duplicates,return=representation"}
        return self._kirim("POST", f"/rest/v1/{tabel}", headers=h, params={"on_conflict": konflik}, json=baris).json()

    def sisip(self, tabel: str, baris: dict | list) -> list[dict]:
        self.pastikan_sesi()
        h = {**self._header(), "Prefer": "return=representation"}
        return self._kirim("POST", f"/rest/v1/{tabel}", headers=h, json=baris).json()

    def hapus(self, tabel: str, **filter_eq) -> None:
        self.pastikan_sesi()
        params = {k: f"eq.{v}" for k, v in filter_eq.items()}
        if not params:
            raise SupaError("Hapus tanpa filter tidak diizinkan.")
        self._kirim("DELETE", f"/rest/v1/{tabel}", headers=self._header(), params=params)
