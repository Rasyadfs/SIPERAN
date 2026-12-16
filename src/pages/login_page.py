"""Halaman Login SIPERAN — autentikasi admin & user."""

from __future__ import annotations

import streamlit as st

from src.auth import (
    ROLE_LABELS,
    get_user_store,
    login,
    logout,
    validate_password,
    validate_username,
)
from src.audit import AuditLogger
from src.ui_common import render_sidebar_brand

LOGIN_CSS = """
<style>
.login-wrap {
    display: flex;
    justify-content: center;
    padding: 2.5rem 1rem 3rem;
}
.login-card {
    width: 100%;
    max-width: 420px;
    background: #FFFFFF;
    border: 1px solid #D7E4F0;
    border-radius: 18px;
    box-shadow: 0 14px 40px rgba(21, 59, 101, 0.10);
    padding: 2rem 2rem 1.6rem;
}
.login-card .login-logo {
    width: 58px; height: 58px;
    border-radius: 16px;
    background: linear-gradient(135deg, #153B65 0%, #2879B9 100%);
    display: flex; align-items: center; justify-content: center;
    margin: 0 auto 0.9rem;
    box-shadow: 0 8px 20px rgba(40, 121, 185, 0.30);
}
.login-card h1 {
    text-align: center;
    font-size: 1.45rem;
    color: #153B65;
    margin: 0 0 0.25rem;
    font-family: 'Plus Jakarta Sans', Inter, 'Segoe UI', sans-serif;
}
.login-card .login-sub {
    text-align: center;
    color: #647B93;
    font-size: 0.86rem;
    margin-bottom: 1.4rem;
}
.login-card .stButton > button {
    width: 100%;
    border-radius: 12px;
    font-weight: 600;
    background: linear-gradient(90deg, #2879B9 0%, #3E92CE 100%);
    border: none;
    color: #FFFFFF;
    padding: 0.55rem 1rem;
}
.login-card .stButton > button:hover {
    background: linear-gradient(90deg, #1D5488 0%, #2879B9 100%);
    color: #FFFFFF;
    border: none;
}
.login-hint {
    text-align: center;
    font-size: 0.78rem;
    color: #647B93;
    margin-top: 0.9rem;
}
</style>
"""


def render_login_page(audit: AuditLogger | None = None) -> None:
    """Render halaman login. Panggil hanya saat pengguna belum terautentikasi."""
    st.markdown(LOGIN_CSS, unsafe_allow_html=True)

    with st.sidebar:
        render_sidebar_brand()
        st.caption("Masuk untuk mengakses dashboard SIPERAN.")

    # Logo & judul kartu login
    logo_svg = (
        '<svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/>'
        '<circle cx="12" cy="10" r="3.2" fill="#FFFFFF" stroke="#FFFFFF"/></svg>'
    )
    # Kartu login: div HTML dibuka di sini dan ditutup setelah tombol Masuk,
    # sehingga seluruh input berada di dalam kartu yang sama.
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown(
            f'<div class="login-card">'
            f'<div class="login-logo">{logo_svg}</div>'
            f'<h1>SIPERAN</h1>'
            f'<div class="login-sub">Sistem Pemetaan Pengangguran</div>'
            f'<h1 style="font-size:1.15rem;margin-top:1.1rem">Masuk ke Akun</h1>'
            f'<div class="login-sub" style="margin-bottom:1.2rem">Username/email dan password akun SIPERAN Anda</div>',
            unsafe_allow_html=True,
        )

        username = st.text_input(
            "Username atau Email",
            placeholder="Masukkan username",
            key="login_username",
            autocomplete="username",
        )
        show_pw = bool(st.session_state.get("login_show_pw", False))
        password = st.text_input(
            "Password",
            type="default" if show_pw else "password",
            placeholder="Masukkan password",
            key="login_password",
            autocomplete="current-password",
        )
        st.checkbox("Tampilkan password", key="login_show_pw")

        submitted = st.button("Masuk", type="primary", key="login_submit", use_container_width=True)

        if submitted:
            uname = (username or "").strip()
            if err := validate_username(uname):
                st.warning(err)
            elif err := validate_password(password or ""):
                st.warning(err)
            else:
                store = get_user_store()
                user = store.authenticate(uname, password or "")
                if user is not None:
                    login(user)
                    if audit is not None:
                        audit.record(
                            jenis_kejadian="LOGIN",
                            ringkasan=f"Login berhasil sebagai '{user['username']}' (role={user['role']})",
                            aktor=user["username"],
                        )
                    st.success(f"Selamat datang, {user['display_name']}!")
                    st.rerun()
                else:
                    if audit is not None:
                        audit.record(
                            jenis_kejadian="LOGIN_GAGAL",
                            ringkasan=f"Percobaan login gagal untuk username '{uname}'",
                            aktor="Anonymous",
                        )
                    st.error("Username atau password salah, atau akun nonaktif.")

        if st.button("Belum punya akun? Daftar Sekarang", key="login_go_register", use_container_width=True):
            st.session_state["auth_view"] = "register"
            st.rerun()

        st.markdown(
            '<div class="login-hint">Akun baru otomatis menjadi Pengguna. '
            'Hak admin hanya diberikan oleh Administrator.</div></div>',
            unsafe_allow_html=True,
        )


def render_account_menu(user: dict) -> None:
    """Menu akun di sidebar: info pengguna, ganti password, logout."""
    role_label = ROLE_LABELS.get(user.get("role", ""), user.get("role", ""))
    badge_color = "#B45309" if user.get("role") == "admin" else "#2879B9"
    st.markdown(
        f'<div style="margin-top:0.75rem;padding:0.7rem 0.85rem;border-radius:16px;'
        f'background:#FFFFFF;border:1px solid #D7E4F0;box-shadow:0 4px 14px rgba(21,59,101,0.06)">'
        f'<div style="font-weight:700;color:#17365D;font-size:0.9rem">'
        f'{user.get("display_name", user.get("username"))}</div>'
        f'<div style="font-size:0.78rem;color:#64748B">@{user.get("username")}</div>'
        f'<span style="display:inline-block;margin-top:0.35rem;padding:0.1rem 0.55rem;'
        f'border-radius:999px;font-size:0.72rem;font-weight:600;color:#fff;background:{badge_color}">'
        f'{role_label}</span></div>',
        unsafe_allow_html=True,
    )

    with st.expander("Ganti Password", expanded=False):
        show_chpw = bool(st.session_state.get(f"chpw_show_{user['id']}", False))
        pw_type = "default" if show_chpw else "password"
        new_pw = st.text_input(
            "Password baru",
            type=pw_type,
            key=f"chpw_{user['id']}",
            autocomplete="new-password",
        )
        confirm_pw = st.text_input(
            "Ulangi password baru",
            type=pw_type,
            key=f"chpw2_{user['id']}",
            autocomplete="new-password",
        )
        st.checkbox("Tampilkan password", key=f"chpw_show_{user['id']}")
        if st.button("Simpan Password", key=f"chpw_btn_{user['id']}", type="primary", use_container_width=True):
            if err := validate_password(new_pw or ""):
                st.warning(err)
            elif new_pw != confirm_pw:
                st.warning("Konfirmasi password tidak sama.")
            else:
                ok, msg = get_user_store().change_password(
                    user["id"], new_pw, keep_token=st.session_state.get("auth_token")
                )
                (st.success if ok else st.error)(msg)

    if st.button("Keluar", key="btn_logout", use_container_width=True):
        logout()
        st.rerun()
