"""Halaman Manajemen Akun SIPERAN — khusus Administrator.

Menampilkan seluruh akun terdaftar dengan pencarian, filter, detail akun,
serta aktivasi/nonaktivasi akun. Role dicek di backend via ``require_admin``.
"""

from __future__ import annotations

import html as html_lib

import streamlit as st

from src.auth import ROLE_LABELS, current_user, get_user_store, require_admin
from src.ui_common import AppContext, render_section_header

_DETAIL_KEY = "acct_detail_id"
_CONFIRM_KEY = "acct_confirm_id"


def _role_badge(role: str) -> str:
    color = "#B45309" if role == "admin" else "#2879B9"
    label = ROLE_LABELS.get(role, role)
    return (
        f'<span style="display:inline-block;padding:0.12rem 0.6rem;border-radius:999px;'
        f'font-size:0.74rem;font-weight:700;color:#fff;background:{color}">{label}</span>'
    )


def _status_badge(aktif: bool) -> str:
    if aktif:
        return (
            '<span style="display:inline-block;padding:0.12rem 0.6rem;border-radius:999px;'
            'font-size:0.74rem;font-weight:700;color:#fff;background:#16A34A">Aktif</span>'
        )
    return (
        '<span style="display:inline-block;padding:0.12rem 0.6rem;border-radius:999px;'
        'font-size:0.74rem;font-weight:700;color:#fff;background:#DC2626">Nonaktif</span>'
    )


def _audit(ctx: AppContext, ringkasan: str, aktor: str) -> None:
    try:
        ctx.audit.record(jenis_kejadian="ADMIN_AKUN", ringkasan=ringkasan, aktor=aktor)
    except Exception:
        pass


def _render_detail(user: dict) -> None:
    st.markdown(
        '<div style="border:1px solid #D7E4F0;border-radius:14px;padding:1rem 1.2rem;'
        'background:#F7FAFD;margin-bottom:1rem">'
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.6rem">'
        '<strong style="color:#153B65;font-size:1.02rem">Detail Akun</strong>'
        '</div>'
        f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:0.5rem 1.2rem;font-size:0.88rem;color:#19334F">'
        f'<div><b>Nama Lengkap:</b> {html_lib.escape(user["display_name"])}</div>'
        f'<div><b>Username:</b> {html_lib.escape(user["username"])}</div>'
        f'<div><b>Email:</b> {html_lib.escape(user.get("email") or "-")}</div>'
        f'<div><b>Role:</b> {ROLE_LABELS.get(user["role"], user["role"])}</div>'
        f'<div><b>Status:</b> {"Aktif" if user["aktif"] else "Nonaktif"}</div>'
        f'<div><b>Tanggal Pendaftaran:</b> {html_lib.escape(user["created_at"])}</div>'
        f'<div><b>Terakhir Login:</b> {html_lib.escape(user.get("last_login") or "Belum pernah")}</div>'
        f'<div><b>Password:</b> <span style="color:#647B93">•••••••• (tidak ditampilkan)</span></div>'
        f"</div></div>",
        unsafe_allow_html=True,
    )


def render_accounts_page(ctx: AppContext) -> None:
    admin = require_admin(current_user())
    store = get_user_store()

    render_section_header(
        "Manajemen Akun",
        "Kelola seluruh akun Administrator & Pengguna SIPERAN.",
        badge="Admin Only",
    )

    # ---------- Panel detail akun ----------
    detail_id = st.session_state.get(_DETAIL_KEY)
    if detail_id is not None:
        detail_user = store.get_user_by_id(int(detail_id))
        if detail_user is None:
            st.session_state.pop(_DETAIL_KEY, None)
        else:
            _render_detail(detail_user)
            if st.button("Tutup Detail", key="acct_close_detail"):
                st.session_state.pop(_DETAIL_KEY, None)
                st.rerun()

    # ---------- Pencarian, filter, pengurutan ----------
    f1, f2, f3, f4 = st.columns([2, 1, 1, 1])
    with f1:
        query = st.text_input(
            "Cari nama, username, atau email",
            placeholder="Ketik untuk mencari...",
            key="acct_search",
        ).strip().lower()
    with f2:
        role_filter = st.selectbox(
            "Role", options=["Semua", "admin", "user"], key="acct_role_filter"
        )
    with f3:
        status_filter = st.selectbox(
            "Status", options=["Semua", "Aktif", "Nonaktif"], key="acct_status_filter"
        )
    with f4:
        sort_order = st.selectbox(
            "Urutkan", options=["Pendaftaran terbaru", "Pendaftaran terlama"],
            key="acct_sort",
        )

    users = store.list_users_full()
    if query:
        users = [
            u for u in users
            if query in u["display_name"].lower()
            or query in u["username"].lower()
            or (u.get("email") and query in u["email"].lower())
        ]
    if role_filter != "Semua":
        users = [u for u in users if u["role"] == role_filter]
    if status_filter != "Semua":
        want_aktif = status_filter == "Aktif"
        users = [u for u in users if u["aktif"] == want_aktif]
    users.sort(key=lambda u: u["created_at"], reverse=(sort_order == "Pendaftaran terbaru"))

    st.caption(f"Menampilkan {len(users)} dari {len(store.list_users_full())} akun.")

    if not users:
        st.info("Tidak ada akun yang cocok dengan filter.")
        return

    # ---------- Daftar akun ----------
    confirm_id = st.session_state.get(_CONFIRM_KEY)
    for idx, u in enumerate(users, start=1):
        uid = u["id"]
        is_self = uid == admin["id"]
        st.markdown(
            f'<div style="border:1px solid #D7E4F0;border-radius:12px;padding:0.7rem 0.9rem;'
            f'margin-bottom:0.55rem;background:#FFFFFF">'
            f'<div style="display:flex;align-items:center;gap:0.8rem;flex-wrap:wrap">'
            f'<span style="min-width:2rem;height:2rem;border-radius:10px;background:#EAF2FA;'
            f'color:#2879B9;font-weight:700;display:inline-flex;align-items:center;'
            f'justify-content:center">{idx}</span>'
            f'<div style="flex:1;min-width:220px">'
            f'<div style="font-weight:700;color:#153B65">{html_lib.escape(u["display_name"])}'
            + (" <span style='font-size:0.72rem;color:#B45309'>(Anda)</span>" if is_self else "")
            + f'</div>'
            f'<div style="font-size:0.8rem;color:#647B93">'
            f'@{html_lib.escape(u["username"])} &bull; {html_lib.escape(u.get("email") or "-")} '
            f'&bull; daftar {html_lib.escape(u["created_at"])} &bull; '
            f'terakhir login {html_lib.escape(u.get("last_login") or "belum pernah")}</div>'
            f'</div>'
            f'<div>{_role_badge(u["role"])} {_status_badge(u["aktif"])}</div>'
            f'</div></div>',
            unsafe_allow_html=True,
        )

        c_detail, c_action = st.columns([1, 1])
        with c_detail:
            if st.button("Detail", key=f"acct_detail_{uid}", use_container_width=True):
                st.session_state[_DETAIL_KEY] = uid
                st.rerun()
        with c_action:
            if u["aktif"]:
                if confirm_id == uid:
                    st.warning(f"Nonaktifkan akun '{u['username']}'? Akun tidak dapat login dan sesi aktifnya dicabut.")
                    cc1, cc2 = st.columns(2)
                    with cc1:
                        if st.button("Ya, Nonaktifkan", key=f"acct_confirm_yes_{uid}", type="primary", use_container_width=True):
                            if is_self:
                                st.error("Anda tidak dapat menonaktifkan akun sendiri.")
                            else:
                                ok, msg = store.set_user_active(uid, False)
                                (st.success if ok else st.error)(msg)
                                if ok:
                                    _audit(ctx, f"Menonaktifkan akun '{u['username']}'", admin["username"])
                                    st.session_state.pop(_CONFIRM_KEY, None)
                                    st.rerun()
                    with cc2:
                        if st.button("Batal", key=f"acct_confirm_no_{uid}", use_container_width=True):
                            st.session_state.pop(_CONFIRM_KEY, None)
                            st.rerun()
                else:
                    if st.button("Nonaktifkan", key=f"acct_deact_{uid}", use_container_width=True):
                        st.session_state[_CONFIRM_KEY] = uid
                        st.rerun()
            else:
                if st.button("Aktifkan Kembali", key=f"acct_act_{uid}", use_container_width=True):
                    ok, msg = store.set_user_active(uid, True)
                    (st.success if ok else st.error)(msg)
                    if ok:
                        _audit(ctx, f"Mengaktifkan kembali akun '{u['username']}'", admin["username"])
                        st.rerun()
        st.markdown("<div style='height:0.4rem'></div>", unsafe_allow_html=True)
