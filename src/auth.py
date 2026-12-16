"""Autentikasi & otorisasi SIPERAN — Role-Based Access Control (admin/user).

Penyimpanan akun pada database SQLite ``data/users.db``. Password disimpan
menggunakan PBKDF2-HMAC-SHA256 dengan salt acak per pengguna — tidak ada
password dalam bentuk teks biasa.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

WIB = timezone(timedelta(hours=7))

ROLES = ("admin", "user")
ROLE_LABELS = {"admin": "Administrator", "user": "Pengguna"}

# Persistent login: token acak disimpan hash-nya di DB; cookie httpOnly-equivalent
# di-set via JS (SameSite=Lax). Masa berlaku sesi 7 hari (sliding renewal).
SESSION_TTL_DAYS = 7
AUTH_COOKIE_NAME = "siperan_auth"

_PBKDF2_ITERATIONS = 200_000
_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.@-]{3,50}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _default_db_path() -> Path:
    return Path(__file__).resolve().parent.parent / "data" / "users.db"


def hash_password(password: str) -> str:
    """Hash password dengan PBKDF2-HMAC-SHA256 + salt acak."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), _PBKDF2_ITERATIONS
    )
    return f"pbkdf2${_PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Verifikasi password terhadap hash tersimpan (constant-time)."""
    try:
        scheme, iter_s, salt, hex_hash = stored.split("$")
        if scheme != "pbkdf2":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt),
            int(iter_s),
        )
        return hmac.compare_digest(dk.hex(), hex_hash)
    except (ValueError, AttributeError):
        return False


def validate_username(username: str) -> str | None:
    """Return pesan error atau None bila username valid."""
    if not username or not username.strip():
        return "Username tidak boleh kosong."
    if not _USERNAME_RE.match(username.strip()):
        return "Username 3-50 karakter: huruf, angka, titik, garis bawah, @, atau -."
    return None


def validate_password(password: str) -> str | None:
    if not password:
        return "Password tidak boleh kosong."
    if len(password) < 8:
        return "Password minimal 8 karakter."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password harus mengandung minimal satu huruf dan satu angka."
    return None


def validate_email(email: str) -> str | None:
    """Return pesan error atau None bila email valid."""
    if not email or not email.strip():
        return "Email tidak boleh kosong."
    if len(email) > 120 or not _EMAIL_RE.match(email.strip()):
        return "Format email tidak valid (cth: nama@email.com)."
    return None


class UserStore:
    """CRUD akun pengguna pada SQLite."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path else _default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
        self.ensure_default_admin()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    display_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('admin', 'user')),
                    aktif INTEGER NOT NULL DEFAULT 1,
                    email TEXT,
                    created_at TEXT NOT NULL,
                    last_login TEXT
                )
                """
            )
            # Migrasi: tambah kolom email untuk database lama
            cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
            if "email" not in cols:
                conn.execute("ALTER TABLE users ADD COLUMN email TEXT")
            conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email "
                "ON users(email) WHERE email IS NOT NULL AND email != ''"
            )
            # Tabel sesi autentikasi persisten (token disimpan sebagai hash)
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS auth_sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    revoked INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            conn.commit()

    # ---------- seed & autentikasi ----------

    def ensure_default_admin(self) -> None:
        """Buat akun admin bawaan bila tabel masih kosong.

        Password default dapat dioverride via env ``SIPERAN_ADMIN_PASSWORD``.
        """
        import os

        with self._connect() as conn:
            cur = conn.execute("SELECT COUNT(*) AS n FROM users")
            if int(cur.fetchone()["n"]) > 0:
                return
        password = os.environ.get("SIPERAN_ADMIN_PASSWORD", "admin123")
        now = datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO users (username, display_name, password_hash, role, aktif, created_at)
                VALUES (?, ?, ?, 'admin', 1, ?)
                """,
                ("admin", "Administrator", hash_password(password), now),
            )
            conn.commit()

    def authenticate(self, username: str, password: str) -> dict[str, Any] | None:
        """Autentikasi server-side. Menerima username atau email. Return dict user atau None."""
        uname = (username or "").strip()
        with self._connect() as conn:
            cur = conn.execute(
                "SELECT * FROM users WHERE username = ? OR email = ?",
                (uname, uname.lower()),
            )
            row = cur.fetchone()
        if row is None or not verify_password(password or "", row["password_hash"]):
            return None
        if not int(row["aktif"]):
            return None
        now = datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
        with self._connect() as conn:
            conn.execute(
                "UPDATE users SET last_login = ? WHERE id = ?", (now, row["id"])
            )
            conn.commit()
        return self._row_to_dict(row)

    # ---------- query ----------

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": int(row["id"]),
            "username": str(row["username"]),
            "display_name": str(row["display_name"]),
            "role": str(row["role"]),
            "aktif": bool(int(row["aktif"])),
            "email": str(row["email"]) if row["email"] else None,
            "created_at": str(row["created_at"]),
            "last_login": str(row["last_login"]) if row["last_login"] else None,
        }

    def get_user_by_id(self, user_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            cur = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
            row = cur.fetchone()
        return self._row_to_dict(row) if row else None

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            cur = conn.execute(
                "SELECT * FROM users WHERE username = ?", ((username or "").strip(),)
            )
            row = cur.fetchone()
        return self._row_to_dict(row) if row else None

    def list_users(self) -> pd.DataFrame:
        with self._connect() as conn:
            return pd.read_sql_query(
                """
                SELECT
                    id AS "ID",
                    username AS "Username",
                    display_name AS "Nama Tampilan",
                    COALESCE(email, '-') AS "Email",
                    role AS "Role",
                    CASE WHEN aktif = 1 THEN 'Aktif' ELSE 'Nonaktif' END AS "Status",
                    created_at AS "Dibuat Pada",
                    COALESCE(last_login, '-') AS "Login Terakhir"
                FROM users
                ORDER BY role DESC, username ASC
                """,
                conn,
            )

    def list_users_full(self) -> list[dict[str, Any]]:
        """Seluruh akun lengkap (tanpa password_hash) untuk halaman Manajemen Akun."""
        with self._connect() as conn:
            cur = conn.execute("SELECT * FROM users ORDER BY created_at DESC, id DESC")
            return [self._row_to_dict(r) for r in cur.fetchall()]

    def count_users(self) -> dict[str, int]:
        with self._connect() as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
            aktif = int(
                conn.execute("SELECT COUNT(*) FROM users WHERE aktif = 1").fetchone()[0]
            )
            admin = int(
                conn.execute(
                    "SELECT COUNT(*) FROM users WHERE role = 'admin'"
                ).fetchone()[0]
            )
        return {"total": total, "aktif": aktif, "nonaktif": total - aktif, "admin": admin}

    # ---------- mutasi ----------

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        em = (email or "").strip().lower()
        if not em:
            return None
        with self._connect() as conn:
            cur = conn.execute(
                "SELECT * FROM users WHERE LOWER(email) = ?", (em,)
            )
            row = cur.fetchone()
        return self._row_to_dict(row) if row else None

    def create_user(
        self,
        username: str,
        display_name: str,
        password: str,
        role: str = "user",
        email: str | None = None,
    ) -> tuple[bool, str]:
        username = (username or "").strip()
        display_name = (display_name or username).strip()
        err = validate_username(username) or validate_password(password)
        if err:
            return False, err
        if role not in ROLES:
            return False, "Role tidak valid."
        email_clean = (email or "").strip().lower() or None
        if email_clean is not None:
            err = validate_email(email_clean)
            if err:
                return False, err
        if self.get_user_by_username(username) is not None:
            return False, f"Username '{username}' sudah digunakan."
        if email_clean is not None and self.get_user_by_email(email_clean) is not None:
            return False, f"Email '{email_clean}' sudah terdaftar."
        now = datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO users (username, display_name, password_hash, role, aktif, email, created_at)
                VALUES (?, ?, ?, ?, 1, ?, ?)
                """,
                (username, display_name, hash_password(password), role, email_clean, now),
            )
            conn.commit()
        return True, "Akun berhasil dibuat."

    def register_user(
        self,
        full_name: str,
        username: str,
        email: str,
        password: str,
    ) -> tuple[bool, str]:
        """Registrasi mandiri — role SELALU 'user', tidak bisa memilih admin."""
        full_name = (full_name or "").strip()
        if not full_name:
            return False, "Nama lengkap tidak boleh kosong."
        if len(full_name) > 100:
            return False, "Nama lengkap maksimal 100 karakter."
        err = validate_email(email)
        if err:
            return False, err
        ok, msg = self.create_user(
            username=username,
            display_name=full_name,
            password=password,
            role="user",
            email=email,
        )
        if ok:
            msg = "Pendaftaran berhasil! Silakan login dengan akun Anda."
        return ok, msg

    def update_user(
        self,
        user_id: int,
        display_name: str | None = None,
        role: str | None = None,
    ) -> tuple[bool, str]:
        user = self.get_user_by_id(user_id)
        if user is None:
            return False, "Pengguna tidak ditemukan."
        if role is not None and role not in ROLES:
            return False, "Role tidak valid."
        # Lindungi admin aktif terakhir agar sistem tidak kehilangan akses admin
        if (
            user["role"] == "admin"
            and role == "user"
            and user["aktif"]
            and self._count_active_admins() <= 1
        ):
            return False, "Tidak dapat mengubah role admin aktif terakhir."
        sets: list[str] = []
        params: list[Any] = []
        if display_name is not None:
            sets.append("display_name = ?")
            params.append(display_name.strip() or user["username"])
        if role is not None:
            sets.append("role = ?")
            params.append(role)
        if not sets:
            return False, "Tidak ada perubahan."
        params.append(user_id)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE users SET {', '.join(sets)} WHERE id = ?", params
            )
            conn.commit()
        return True, "Data pengguna diperbarui."

    # ---------- sesi autentikasi persisten ----------

    @staticmethod
    def _token_hash(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @staticmethod
    def _now() -> datetime:
        return datetime.now(WIB)

    def create_session(self, user_id: int) -> str:
        """Buat token sesi baru; kembalikan token mentah (hash disimpan di DB)."""
        token = secrets.token_urlsafe(32)
        now = self._now()
        exp = now + timedelta(days=SESSION_TTL_DAYS)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO auth_sessions (token_hash, user_id, created_at, expires_at, revoked)
                VALUES (?, ?, ?, ?, 0)
                """,
                (
                    self._token_hash(token),
                    user_id,
                    now.isoformat(),
                    exp.isoformat(),
                ),
            )
            conn.commit()
        return token

    def validate_session(self, token: str) -> dict[str, Any] | None:
        """Validasi token sesi: belum kedaluwarsa, belum dicabut, user masih aktif.

        Sliding renewal: setiap validasi memperpanjang expires_at.
        Return dict user atau None.
        """
        if not isinstance(token, str) or not token:
            return None
        th = self._token_hash(token)
        now = self._now()
        with self._connect() as conn:
            cur = conn.execute(
                "SELECT * FROM auth_sessions WHERE token_hash = ?", (th,)
            )
            row = cur.fetchone()
            if row is None or int(row["revoked"]):
                return None
            try:
                exp = datetime.fromisoformat(str(row["expires_at"]))
            except ValueError:
                return None
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=WIB)
            if exp <= now:
                return None
            # Perpanjang masa berlaku (sliding session)
            new_exp = now + timedelta(days=SESSION_TTL_DAYS)
            conn.execute(
                "UPDATE auth_sessions SET expires_at = ? WHERE token_hash = ?",
                (new_exp.isoformat(), th),
            )
            conn.commit()
        user = self.get_user_by_id(int(row["user_id"]))
        if user is None or not user["aktif"]:
            self.revoke_session(token)
            return None
        return user

    def revoke_session(self, token: str) -> None:
        if not isinstance(token, str) or not token:
            return
        with self._connect() as conn:
            conn.execute(
                "UPDATE auth_sessions SET revoked = 1 WHERE token_hash = ?",
                (self._token_hash(token),),
            )
            conn.commit()

    def revoke_user_sessions(self, user_id: int, except_token: str | None = None) -> None:
        """Cabut seluruh sesi user (kecuali token tertentu bila diberikan)."""
        keep = (
            self._token_hash(except_token)
            if isinstance(except_token, str) and except_token
            else None
        )
        with self._connect() as conn:
            if keep:
                conn.execute(
                    "UPDATE auth_sessions SET revoked = 1 WHERE user_id = ? AND token_hash != ?",
                    (user_id, keep),
                )
            else:
                conn.execute(
                    "UPDATE auth_sessions SET revoked = 1 WHERE user_id = ?", (user_id,)
                )
            conn.commit()

    def _count_active_admins(self) -> int:
        with self._connect() as conn:
            return int(
                conn.execute(
                    "SELECT COUNT(*) FROM users WHERE role = 'admin' AND aktif = 1"
                ).fetchone()[0]
            )

    def set_user_active(self, user_id: int, aktif: bool) -> tuple[bool, str]:
        user = self.get_user_by_id(user_id)
        if user is None:
            return False, "Pengguna tidak ditemukan."
        if user["role"] == "admin" and not aktif and self._count_active_admins() <= 1:
            return False, "Tidak dapat menonaktifkan admin aktif terakhir."
        with self._connect() as conn:
            conn.execute(
                "UPDATE users SET aktif = ? WHERE id = ?", (1 if aktif else 0, user_id)
            )
            conn.commit()
        if not aktif:
            # Pencabutan seluruh sesi saat akun dinonaktifkan
            self.revoke_user_sessions(user_id)
        return True, "Status akun diperbarui."

    def change_password(
        self, user_id: int, new_password: str, keep_token: str | None = None
    ) -> tuple[bool, str]:
        err = validate_password(new_password)
        if err:
            return False, err
        if self.get_user_by_id(user_id) is None:
            return False, "Pengguna tidak ditemukan."
        with self._connect() as conn:
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (hash_password(new_password), user_id),
            )
            conn.commit()
        # Pencabutan sesi lama (sesi saat ini tetap berlaku bila keep_token diberikan)
        self.revoke_user_sessions(user_id, except_token=keep_token)
        return True, "Password berhasil diperbarui."


@st.cache_resource
def get_user_store() -> UserStore:
    """Instance singleton UserStore (SQLite)."""
    return UserStore()


# ---------- session & guard ----------


def _read_auth_cookie() -> str | None:
    try:
        val = st.context.cookies.get(AUTH_COOKIE_NAME)
        return val if isinstance(val, str) else None
    except Exception:
        return None


def _render_cookie_js(set_token: str | None) -> None:
    """Render JS pengatur/penghapus cookie sesi (SameSite=Lax, 7 hari).

    Catatan: Streamlit 1.65 tidak menyediakan API set-cookie server-side,
    jadi cookie ditulis via document.cookie dari iframe same-origin.
    Cookie tidak memakai flag Secure karena aplikasi berjalan via HTTP
    (localhost); token sendiri acak 256-bit dan hanya hash-nya disimpan di DB.
    """
    if set_token:
        max_age = SESSION_TTL_DAYS * 24 * 3600
        js = (
            f"document.cookie='{AUTH_COOKIE_NAME}={set_token}; path=/; "
            f"max-age={max_age}; SameSite=Lax';"
        )
    else:
        js = f"document.cookie='{AUTH_COOKIE_NAME}=; path=/; max-age=0; SameSite=Lax';"
    components.html(f"<script>{js}</script>", height=0)


def sync_auth_cookie(user: dict[str, Any] | None) -> None:
    """Pastikan cookie sesi tersinkron (dipanggil sekali per sesi browser)."""
    if user is None:
        if st.session_state.pop("_clear_cookie_pending", False):
            _render_cookie_js(None)
        return
    if not st.session_state.get("_cookie_synced"):
        token = st.session_state.get("auth_token")
        if token:
            _render_cookie_js(token)
        st.session_state["_cookie_synced"] = True


def current_user() -> dict[str, Any] | None:
    """User yang sedang login.

    Prioritas: session_state + validasi token sesi ke DB (mencakup cek
    kedaluwarsa & pencabutan). Fallback: cookie persisten untuk memulihkan
    sesi setelah browser di-refresh / dibuka kembali.
    """
    store = get_user_store()
    uid = st.session_state.get("auth_uid")
    token = st.session_state.get("auth_token")
    if uid is not None and token:
        user = store.validate_session(token)
        if user is not None and int(user["id"]) == int(uid):
            return user
        logout()
        return None
    # Pemulihan sesi dari cookie (setelah refresh / browser dibuka ulang)
    cookie_token = _read_auth_cookie()
    if cookie_token:
        user = store.validate_session(cookie_token)
        if user is not None:
            st.session_state["auth_uid"] = user["id"]
            st.session_state["auth_username"] = user["username"]
            st.session_state["auth_token"] = cookie_token
            st.session_state["auth_view"] = "login"
            return user
        _render_cookie_js(None)  # cookie basi → bersihkan
    return None


def is_admin(user: dict[str, Any] | None) -> bool:
    return bool(user) and user.get("role") == "admin"


def require_admin(user: dict[str, Any] | None) -> dict[str, Any]:
    """Guard backend: tolak akses non-admin (cek role di server, bukan UI)."""
    if not is_admin(user):
        st.error("Akses ditolak: halaman ini khusus Administrator.")
        st.stop()
    return user  # type: ignore[return-value]


def login(user: dict[str, Any]) -> None:
    """Buat sesi persisten baru (token di DB) + isi session_state."""
    store = get_user_store()
    token = store.create_session(user["id"])
    st.session_state["auth_uid"] = user["id"]
    st.session_state["auth_username"] = user["username"]
    st.session_state["auth_token"] = token
    st.session_state["auth_view"] = "login"
    st.session_state["_cookie_synced"] = False


def logout() -> None:
    token = st.session_state.get("auth_token")
    if token:
        try:
            get_user_store().revoke_session(token)
        except Exception:
            pass
    st.session_state["_clear_cookie_pending"] = True
    for key in ("auth_uid", "auth_username", "auth_token", "_cookie_synced"):
        st.session_state.pop(key, None)
