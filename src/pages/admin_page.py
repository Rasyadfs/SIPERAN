"""Halaman Administrasi SIPERAN — dashboard admin & kelola akun pengguna.

Diakses hanya oleh role ``admin``. Pengecekan role dilakukan di backend
melalui ``require_admin`` — bukan sekadar menyembunyikan menu di frontend.
"""

from __future__ import annotations

import streamlit as st

from src.auth import (
    ROLE_LABELS,
    ROLES,
    current_user,
    get_user_store,
    require_admin,
    validate_password,
)
from src.ui_common import (
    AppContext,
    render_section_header,
    render_stat_grid,
    render_styled_table,
)


def _audit(ctx: AppContext, ringkasan: str, aktor: str) -> None:
    try:
        ctx.audit.record(jenis_kejadian="ADMIN", ringkasan=ringkasan, aktor=aktor)
    except Exception:
        pass


def _goto_accounts_page() -> None:
    """Callback navigasi: dipanggil SEBELUM script rerun, aman untuk session_state."""
    st.session_state["nav_page"] = "Manajemen Akun"


def _goto_audit_page() -> None:
    st.session_state["nav_page"] = "Audit Log"


def render_admin_page(ctx: AppContext) -> None:
    user = require_admin(current_user())
    store = get_user_store()
    counts = store.count_users()

    tab_dash, tab_users, tab_audit = st.tabs(
        ["Dashboard Admin", "Kelola Pengguna", "Aktivitas Audit"]
    )

    # ---------------- Dashboard Admin ----------------
    with tab_dash:
        render_section_header(
            "Dashboard Administrator",
            "Statistik keseluruhan sistem SIPERAN dan manajemen akun.",
            badge="Role: Admin",
        )
        tpt_nas = float(ctx.bundle.nasional_2026.get(ctx.kolom_prov_tpt, 0.0))
        render_stat_grid(
            [
                {
                    "label": "Total Akun",
                    "value": str(counts["total"]),
                    "sub": f"{counts['aktif']} aktif · {counts['nonaktif']} nonaktif",
                    "accent": "#2879B9",
                    "icon_bg": "#EAF2FA",
                    "icon_color": "#2879B9",
                    "icon": "users",
                    "spark": "bars",
                    "spark_color": "#55A9DC",
                },
                {
                    "label": "Administrator",
                    "value": str(counts["admin"]),
                    "sub": "Akun dengan hak akses penuh",
                    "accent": "#153B65",
                    "icon_bg": "#EAF2FA",
                    "icon_color": "#153B65",
                    "icon": "shield",
                    "spark": "none",
                },
                {
                    "label": "Provinsi Terpetakan",
                    "value": str(len(ctx.df_prov)),
                    "sub": ctx.label_periode_prov,
                    "accent": "#1D5488",
                    "icon_bg": "#EAF2FA",
                    "icon_color": "#1D5488",
                    "icon": "globe",
                    "spark": "none",
                },
                {
                    "label": "Kab/Kota Terpetakan",
                    "value": str(len(ctx.df_kab)),
                    "sub": "Data BPS 2025",
                    "accent": "#2879B9",
                    "icon_bg": "#EAF2FA",
                    "icon_color": "#2879B9",
                    "icon": "map",
                    "spark": "none",
                },
                {
                    "label": "TPT Nasional",
                    "value": f"{tpt_nas:.2f}%",
                    "sub": "Acuan Resmi BPS",
                    "accent": "#55A9DC",
                    "icon_bg": "#EAF2FA",
                    "icon_color": "#1D5488",
                    "icon": "trending",
                    "spark": "line",
                    "spark_color": "#2879B9",
                },
                {
                    "label": "Total Audit Log",
                    "value": str(ctx.audit.count_events()),
                    "sub": "Catatan aktivitas sistem",
                    "accent": "#647B93",
                    "icon_bg": "#F1F5F9",
                    "icon_color": "#647B93",
                    "icon": "file",
                    "spark": "none",
                },
            ]
        )

        # CTA dari kartu TOTAL AKUN & TOTAL AUDIT LOG → halaman khusus
        st.markdown(
            '<div style="display:flex;align-items:center;gap:0.6rem;margin:0.4rem 0 0.9rem;flex-wrap:wrap">'
            '<span style="font-size:0.85rem;color:#647B93">Aksi cepat dashboard:</span></div>',
            unsafe_allow_html=True,
        )
        ca1, ca2 = st.columns(2)
        with ca1:
            st.button(
                "👥 Buka Manajemen Akun",
                key="admin_goto_accounts",
                type="primary",
                on_click=_goto_accounts_page,
                use_container_width=True,
            )
        with ca2:
            st.button(
                "📋 Buka Detail Audit Log",
                key="admin_goto_audit",
                on_click=_goto_audit_page,
                use_container_width=True,
            )

        st.markdown("#### Informasi Akun Saya")
        st.markdown(
            f"- **Username:** `{user['username']}`\n"
            f"- **Nama:** {user['display_name']}\n"
            f"- **Role:** {ROLE_LABELS.get(user['role'], user['role'])}\n"
            f"- **Login terakhir:** {user.get('last_login') or '-'}"
        )

    # ---------------- Kelola Pengguna ----------------
    with tab_users:
        render_section_header(
            "Manajemen Akun Pengguna",
            "Tambahkan, ubah, reset password, atau nonaktifkan akun user.",
            badge="Admin Only",
        )

        users_df = store.list_users()
        render_styled_table(users_df)

        st.markdown("#### Tambah Pengguna Baru")
        with st.form("form_add_user", clear_on_submit=True):
            c1, c2, c3, c4, c5 = st.columns([1.2, 1.2, 1.1, 1, 1.2])
            with c1:
                new_username = st.text_input("Username", placeholder="cth: budi.santoso")
            with c2:
                new_display = st.text_input("Nama Tampilan", placeholder="cth: Budi Santoso")
            with c3:
                new_email = st.text_input("Email (opsional)", placeholder="nama@email.com")
            with c4:
                new_role = st.selectbox("Role", options=list(ROLES), format_func=lambda r: ROLE_LABELS[r])
            with c5:
                new_password = st.text_input("Password", type="password", placeholder="Min. 8 karakter")
            submitted_add = st.form_submit_button("Buat Akun", type="primary")
        if submitted_add:
            ok, msg = store.create_user(
                new_username, new_display, new_password, new_role, email=new_email or None
            )
            (st.success if ok else st.error)(msg)
            if ok:
                _audit(ctx, f"Membuat akun '{new_username.strip()}' (role={new_role})", user["username"])
                st.rerun()

        st.markdown("#### Kelola Akun Terdaftar")
        all_users = store.list_users()
        user_ids = [int(i) for i in all_users["ID"].tolist()]
        if not user_ids:
            st.info("Belum ada akun terdaftar.")
        else:
            target_id = st.selectbox(
                "Pilih akun",
                options=user_ids,
                format_func=lambda i: f"{all_users.loc[all_users['ID'] == i, 'Username'].iloc[0]} "
                f"({all_users.loc[all_users['ID'] == i, 'Role'].iloc[0]})",
                key="admin_target_user",
            )
            target = store.get_user_by_id(target_id)
            is_self = target and target["id"] == user["id"]

            with st.form("form_edit_user"):
                e1, e2 = st.columns(2)
                with e1:
                    edit_name = st.text_input(
                        "Nama Tampilan", value=target["display_name"] if target else ""
                    )
                with e2:
                    edit_role = st.selectbox(
                        "Role",
                        options=list(ROLES),
                        index=list(ROLES).index(target["role"]) if target else 0,
                        format_func=lambda r: ROLE_LABELS[r],
                    )
                st.caption(
                    "Catatan: admin aktif terakhir tidak dapat diturunkan role-nya "
                    "atau dinonaktifkan."
                )
                c_save, c_reset, c_toggle = st.columns(3)
                with c_save:
                    save_clicked = st.form_submit_button("Simpan Perubahan", type="primary")
                with c_reset:
                    st.markdown("**Reset Password**")
                    reset_pw = st.text_input(
                        "Password baru", type="password", key="admin_reset_pw",
                        placeholder="Min. 8 karakter", label_visibility="collapsed",
                    )
                    reset_clicked = st.form_submit_button("Reset Password")
                with c_toggle:
                    st.markdown("**Status Akun**")
                    current_status = "Aktif" if (target and target["aktif"]) else "Nonaktif"
                    toggle_clicked = st.form_submit_button(
                        f"Nonaktifkan" if current_status == "Aktif" else "Aktifkan"
                    )

            if save_clicked and target:
                ok, msg = store.update_user(target_id, display_name=edit_name, role=edit_role)
                (st.success if ok else st.error)(msg)
                if ok:
                    _audit(
                        ctx,
                        f"Mengubah akun '{target['username']}': nama='{edit_name}', role={edit_role}",
                        user["username"],
                    )
                    st.rerun()
            if reset_clicked and target:
                err = validate_password(reset_pw or "")
                if err:
                    st.warning(err)
                else:
                    ok, msg = store.change_password(target_id, reset_pw)  # reset admin: semua sesi dicabut
                    (st.success if ok else st.error)(msg)
                    if ok:
                        _audit(ctx, f"Reset password akun '{target['username']}'", user["username"])
            if toggle_clicked and target:
                new_state = not target["aktif"]
                if is_self and not new_state:
                    st.warning("Anda tidak dapat menonaktifkan akun sendiri.")
                else:
                    ok, msg = store.set_user_active(target_id, new_state)
                    (st.success if ok else st.error)(msg)
                    if ok:
                        _audit(
                            ctx,
                            f"{'Mengaktifkan' if new_state else 'Menonaktifkan'} akun '{target['username']}'",
                            user["username"],
                        )
                        st.rerun()

    # ---------------- Aktivitas Audit ----------------
    with tab_audit:
        render_section_header(
            "Aktivitas Sistem",
            "Rekam jejak audit terbaru (login, klasterisasi, ekspor, administrasi).",
            badge="Audit Log",
        )
        audit_df = ctx.audit.fetch_recent(limit=100)
        if audit_df.empty:
            st.info("Belum ada catatan audit.")
        else:
            render_styled_table(audit_df)
