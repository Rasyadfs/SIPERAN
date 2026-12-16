"""Halaman Registrasi SIPERAN — pendaftaran akun mandiri (role selalu 'user')."""

from __future__ import annotations

import streamlit as st

from src.auth import (
    get_user_store,
    login,
    validate_email,
    validate_password,
    validate_username,
)
from src.audit import AuditLogger
from src.pages.login_page import LOGIN_CSS
from src.ui_common import render_sidebar_brand


def render_register_page(audit: AuditLogger | None = None) -> None:
    """Render formulir pendaftaran akun baru."""
    st.markdown(LOGIN_CSS, unsafe_allow_html=True)

    with st.sidebar:
        render_sidebar_brand()
        st.caption("Daftar akun SIPERAN secara mandiri.")

    logo_svg = (
        '<svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/>'
        '<circle cx="12" cy="10" r="3.2" fill="#FFFFFF" stroke="#FFFFFF"/></svg>'
    )

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown(
            f'<div class="login-card">'
            f'<div class="login-logo">{logo_svg}</div>'
            f'<h1>SIPERAN</h1>'
            f'<div class="login-sub">Sistem Pemetaan Pengangguran</div>'
            f'<h1 style="font-size:1.15rem;margin-top:1.1rem">Buat Akun Baru</h1>'
            f'<div class="login-sub" style="margin-bottom:1.2rem">'
            f'Daftar gratis — akun baru otomatis menjadi <strong>Pengguna</strong></div>',
            unsafe_allow_html=True,
        )

        full_name = st.text_input(
            "Nama Lengkap",
            placeholder="Masukkan nama lengkap Anda",
            key="reg_fullname",
            autocomplete="name",
        )
        username = st.text_input(
            "Username",
            placeholder="cth: budi.santoso",
            key="reg_username",
            autocomplete="username",
        )
        email = st.text_input(
            "Email",
            placeholder="nama@email.com",
            key="reg_email",
            autocomplete="email",
        )
        show_pw = bool(st.session_state.get("reg_show_pw", False))
        pw_type = "default" if show_pw else "password"
        password = st.text_input(
            "Password",
            type=pw_type,
            placeholder="Min. 8 karakter, huruf & angka",
            key="reg_password",
            autocomplete="new-password",
        )
        confirm = st.text_input(
            "Konfirmasi Password",
            type=pw_type,
            placeholder="Ulangi password",
            key="reg_confirm",
            autocomplete="new-password",
        )
        st.checkbox("Tampilkan password", key="reg_show_pw")

        submitted = st.button("Daftar Akun", type="primary", key="reg_submit", use_container_width=True)

        if submitted:
            errors: list[str] = []
            if not (full_name or "").strip():
                errors.append("Nama lengkap wajib diisi.")
            if err := validate_username(username or ""):
                errors.append(err)
            if err := validate_email(email or ""):
                errors.append(err)
            if err := validate_password(password or ""):
                errors.append(err)
            if password != confirm:
                errors.append("Konfirmasi password tidak sama.")

            store = get_user_store()
            if not errors:
                # Cek duplikasi lebih awal untuk pesan yang jelas
                if store.get_user_by_username((username or "").strip()) is not None:
                    errors.append(f"Username '{username.strip()}' sudah digunakan.")
                if store.get_user_by_email((email or "").strip()) is not None:
                    errors.append(f"Email '{email.strip()}' sudah terdaftar.")

            if errors:
                for e in errors:
                    st.error(e)
            else:
                ok, msg = store.register_user(
                    full_name=full_name, username=username, email=email, password=password
                )
                if audit is not None:
                    audit.record(
                        jenis_kejadian="REGISTRASI",
                        ringkasan=(
                            f"Registrasi {'berhasil' if ok else 'gagal'} untuk "
                            f"username '{(username or '').strip()}'"
                        ),
                        aktor=(username or "").strip() or "Anonymous",
                    )
                if ok:
                    st.success(msg)
                    # Langsung login dengan akun baru
                    user = store.authenticate(username.strip(), password)
                    if user is not None:
                        login(user)
                        st.session_state["auth_view"] = "login"
                        st.rerun()
                else:
                    st.error(msg)

        if st.button("Sudah punya akun? Masuk", key="reg_go_login", use_container_width=True):
            st.session_state["auth_view"] = "login"
            st.rerun()

        st.markdown(
            '<div class="login-hint">Role akun baru selalu <strong>Pengguna</strong>. '
            'Hak admin hanya diberikan oleh Administrator.</div>'
            '</div>',
            unsafe_allow_html=True,
        )
