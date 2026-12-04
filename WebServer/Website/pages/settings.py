from __future__ import annotations

from datetime import datetime

from nicegui import app, ui

from WebServer.Website.components.header import render_header
from WebServer.Website.config import AppConfig
from WebServer.Website.core.backend import ClientBackend, SessionExpiredError
from WebServer.Website.core.models import ClientUser
from WebServer.Website.core.source_preferences import SOURCE_GROUPS
from WebServer.Website.i18n import (
    LANGUAGES,
    clear_auth_session,
    current_language,
    format_date,
    set_document_language,
    set_language,
    tr,
)
from WebServer.Website.theme import apply_theme


def register_settings_page(backend: ClientBackend, config: AppConfig) -> None:
    @ui.page("/settings", language=None)
    async def settings_page() -> None:
        apply_theme()
        set_document_language(initial=True)
        stored_user = app.storage.user.get("user")
        if not stored_user:
            ui.navigate.to("/login")
            return

        user = ClientUser(**stored_user)

        async def restore_backend_auth() -> bool:
            restored = await backend.restore_auth_session(
                user,
                app.storage.user.get("auth_session"),
            )
            auth_session = backend.export_auth_session(user)
            if auth_session:
                app.storage.user["auth_session"] = auth_session
            return restored

        if not await restore_backend_auth():
            clear_auth_session()
            ui.navigate.to("/login")
            return
        status = await backend.get_connection_status(user)
        disabled_sources = await backend.get_disabled_sources(user)

        last_refreshed = status.last_sync

        def last_updated_text() -> str:
            if last_refreshed is None:
                return tr("Not refreshed in this session")
            return tr(
                "Last refreshed {date}",
                date=format_date(last_refreshed.astimezone(), "%d %b %Y, %H:%M", "%d/%m/%Y, %H:%M"),
            )

        def logout() -> None:
            backend.logout(user)
            clear_auth_session()
            ui.navigate.to("/login")

        async def refresh_tasks() -> None:
            nonlocal last_refreshed
            if not await restore_backend_auth():
                clear_auth_session()
                ui.navigate.to("/login")
                return
            try:
                await backend.load_tasks(user)
            except SessionExpiredError:
                clear_auth_session()
                ui.navigate.to("/login")
                return
            last_refreshed = datetime.now().astimezone()
            try:
                last_updated_label.set_text(last_updated_text())
                ui.notify(
                    tr("Tasks refreshed from the database."),
                    type="positive",
                    position="bottom-right",
                )
            except RuntimeError:
                pass

        refresh_header = render_header(
            user,
            active="settings",
            mode=config.mode,
            on_refresh=refresh_tasks,
            on_logout=logout,
        )

        last_updated_label: ui.label

        async def change_language(event) -> None:
            set_language(event.value)
            set_document_language()
            refresh_header()
            await settings_content.refresh()

        @ui.refreshable
        def settings_content() -> None:
            nonlocal status, last_updated_label
            ui.page_title(tr("Settings · Smart Calendar"))
            with ui.dialog() as password_dialog, ui.card().classes("credential-dialog"):
                ui.label(tr("Change password")).classes("form-title credential-title")
                ui.label(
                    tr("You will be signed out after your password is changed.")
                ).classes("connection-copy credential-note")
                current_password = ui.input(tr("Current password"), password=True).props(
                    "outlined password-toggle autocomplete=current-password"
                ).classes("w-full")
                new_password = ui.input(tr("New password"), password=True).props(
                    "outlined password-toggle autocomplete=new-password"
                ).classes("w-full")
                confirm_password = ui.input(tr("Confirm new password"), password=True).props(
                    "outlined password-toggle autocomplete=new-password"
                ).classes("w-full")
                password_message = ui.label().classes("login-error")
                password_message.visible = False

                async def submit_password_change() -> None:
                    password_message.visible = False
                    if not current_password.value:
                        password_message.text = tr("Enter your current password.")
                        password_message.visible = True
                        return
                    if len(new_password.value or "") < 8:
                        password_message.text = (
                            tr("New password must contain at least 8 characters.")
                        )
                        password_message.visible = True
                        return
                    if new_password.value != confirm_password.value:
                        password_message.text = tr("New passwords do not match.")
                        password_message.visible = True
                        return

                    save_password_button.props(add="loading disable")
                    try:
                        result = await backend.change_password(
                            user,
                            current_password.value,
                            new_password.value,
                        )
                        if not result.ok:
                            password_message.text = tr(result.message)
                            password_message.visible = True
                            return
                        current_password.value = ""
                        new_password.value = ""
                        confirm_password.value = ""
                        password_dialog.close()
                        logout()
                    finally:
                        save_password_button.props(remove="loading disable")

                with ui.row().classes("justify-end w-full gap-2"):
                    ui.button(tr("Cancel"), on_click=password_dialog.close).props(
                        "flat no-caps"
                    )
                    save_password_button = ui.button(
                        tr("Change password"), on_click=submit_password_change
                    ).props("unelevated no-caps color=positive")
                confirm_password.on("keydown.enter", submit_password_change)

            with ui.dialog() as portal_dialog, ui.card().classes("credential-dialog"):
                ui.label(tr("Connect Student Portal")).classes("form-title credential-title")
                portal_message = ui.label().classes("login-error")
                portal_message.visible = False
                portal_username = ui.input(tr("Student ID")).props(
                    "outlined autocomplete=username"
                ).classes("w-full")
                portal_password = ui.input(tr("Portal password"), password=True).props(
                    "outlined password-toggle autocomplete=current-password"
                ).classes("w-full")

                async def save_portal_credentials() -> None:
                    nonlocal status
                    portal_message.visible = False
                    save_portal_button.props(add="loading disable")
                    try:
                        result = await backend.save_portal_credentials(
                            user,
                            portal_username.value or "",
                            portal_password.value or "",
                        )
                        if not result.ok:
                            portal_message.text = tr(result.message)
                            portal_message.visible = True
                            return
                        status = await backend.get_connection_status(user)
                        portal_password.value = ""
                        if config.mode != "live":
                            portal_dialog.close()
                        connection_cards.refresh()
                        ui.notify(
                            tr(result.message), type="positive", position="bottom-right"
                        )
                    finally:
                        save_portal_button.props(remove="loading disable")

                save_portal_button = ui.button(
                    tr("Save credentials"), on_click=save_portal_credentials
                ).props("unelevated no-caps color=positive").classes("w-full")

                if config.mode == "live":
                    ui.label(
                        tr("The extension sends Portal cookies to this app over HTTPS. "
                        "They are stored encrypted and let the server access your Portal "
                        "account until they expire. Disconnecting deletes the saved copy "
                        "but does not sign you out of Portal.")
                    ).classes("connection-copy credential-note")
                    ui.label(
                        tr("You can also save your Portal ID and password encrypted in "
                        "your account database. Session pairing through the extension "
                        "remains available.")
                    ).classes("connection-copy credential-note")
                    ui.link(
                        tr("Download the Chrome/Edge extension"),
                        "/downloads/session-extension.zip",
                    ).classes("source-link")
                    ui.link(
                        tr("Open Student Portal"),
                        "https://portal.ctdb.hcmus.edu.vn/sinh-vien/ket-qua-dkhp",
                        new_tab=True,
                    ).classes("source-link")
                    portal_pairing_code = ui.input(
                        tr("One-time pairing code (expires in 15 minutes)")
                    ).props("outlined readonly autocomplete=off").classes("w-full")

                    async def connect_portal_extension() -> None:
                        portal_message.visible = False
                        portal_pairing_button.props(add="loading disable")
                        try:
                            portal_pairing_code.value = (
                                await backend.create_session_pairing_code(user)
                            )
                            portal_message.text = (
                                tr("Open and sign in to Portal and Moodle, then enter this "
                                "code in the extension. Refresh Settings after a successful "
                                "transfer.")
                            )
                            portal_message.visible = True
                        except (RuntimeError, ValueError):
                            portal_message.text = (
                                tr("Could not create a pairing code. Sign in again and retry.")
                            )
                            portal_message.visible = True
                        finally:
                            portal_pairing_button.props(remove="loading disable")

                    async def disconnect_portal() -> None:
                        nonlocal status
                        portal_message.visible = False
                        disconnect_portal_button.props(add="loading disable")
                        try:
                            result = await backend.disconnect_portal(user)
                            if not result.ok:
                                portal_message.text = tr(result.message)
                                portal_message.visible = True
                                return
                            status = await backend.get_connection_status(user)
                            portal_pairing_code.value = ""
                            portal_dialog.close()
                            connection_cards.refresh()
                            ui.notify(
                                tr(result.message), type="positive", position="bottom-right"
                            )
                        finally:
                            disconnect_portal_button.props(remove="loading disable")

                    with ui.row().classes("justify-end w-full gap-2"):
                        ui.button(tr("Cancel"), on_click=portal_dialog.close).props(
                            "flat no-caps"
                        )
                        disconnect_portal_button = ui.button(
                            tr("Disconnect Portal"),
                            on_click=disconnect_portal,
                        ).props("flat no-caps")
                        disconnect_portal_button.visible = status.portal_configured
                        portal_pairing_button = ui.button(
                            tr("Generate pairing code"),
                            on_click=connect_portal_extension,
                        ).props("unelevated no-caps color=positive")
                else:
                    ui.label(
                        tr("Portal connection is simulated in demo mode.")
                    ).classes("connection-copy credential-note")

                    with ui.row().classes("justify-end w-full gap-2"):
                        ui.button(tr("Cancel"), on_click=portal_dialog.close).props(
                            "flat no-caps"
                        )

            with ui.dialog() as moodle_dialog, ui.card().classes("credential-dialog"):
                ui.label(tr("Connect Moodle")).classes("form-title credential-title")
                ui.label(
                    (
                        tr("The extension transfers Portal and Moodle session cookies over "
                        "HTTPS. The server stores them encrypted and can access each "
                        "account until its session expires. Disconnecting deletes the "
                        "saved copy; it does not sign you out of either service. Never "
                        "share the code.")
                        if config.mode == "live"
                        else tr("Moodle connection is simulated in demo mode.")
                    )
                ).classes("connection-copy credential-note")
                if config.mode == "live":
                    ui.link(
                        tr("Download the Chrome/Edge extension"),
                        "/downloads/session-extension.zip",
                    ).classes("source-link")
                    ui.link(
                        tr("Open Student Portal"),
                        "https://portal.ctdb.hcmus.edu.vn/sinh-vien/ket-qua-dkhp",
                        new_tab=True,
                    ).classes("source-link")
                    ui.link(
                        tr("Open Moodle"),
                        "https://courses.ctda.hcmus.edu.vn/my/",
                        new_tab=True,
                    ).classes("source-link")
                moodle_pairing_code = None
                if config.mode == "live":
                    ui.label(
                        tr("Sign in to Portal and Moodle in this browser, then enter this "
                        "code in the extension. It can transfer either or both sessions. "
                        "Refresh Settings after a successful transfer.")
                    ).classes("connection-copy")
                    moodle_pairing_code = ui.input(
                        tr("One-time pairing code (expires in 15 minutes)")
                    ).props("outlined readonly autocomplete=off").classes("w-full")
                moodle_message = ui.label().classes("login-error")
                moodle_message.visible = False

                async def connect_moodle_extension() -> None:
                    nonlocal status
                    moodle_message.visible = False
                    pairing_button.props(add="loading disable")
                    try:
                        if config.mode == "live":
                            moodle_pairing_code.value = (
                                await backend.create_session_pairing_code(user)
                            )
                            moodle_message.text = (
                                tr("Enter this code in the extension within 15 minutes.")
                            )
                            moodle_message.visible = True
                        else:
                            result = await backend.connect_moodle(user)
                            if not result.ok:
                                moodle_message.text = tr(result.message)
                                moodle_message.visible = True
                                return
                            status = await backend.get_connection_status(user)
                            connection_cards.refresh()
                            ui.notify(tr(result.message), type="positive", position="bottom-right")
                    except (RuntimeError, ValueError):
                        moodle_message.text = tr("Could not create a pairing code. Sign in again and retry.")
                        moodle_message.visible = True
                    finally:
                        pairing_button.props(remove="loading disable")

                async def disconnect_moodle() -> None:
                    nonlocal status
                    moodle_message.visible = False
                    disconnect_moodle_button.props(add="loading disable")
                    try:
                        result = await backend.disconnect_moodle(user)
                        if not result.ok:
                            moodle_message.text = tr(result.message)
                            moodle_message.visible = True
                            return
                        status = await backend.get_connection_status(user)
                        if moodle_pairing_code is not None:
                            moodle_pairing_code.value = ""
                        moodle_dialog.close()
                        connection_cards.refresh()
                        ui.notify(tr(result.message), type="positive", position="bottom-right")
                    finally:
                        disconnect_moodle_button.props(remove="loading disable")

                with ui.row().classes("justify-end w-full gap-2"):
                    ui.button(tr("Cancel"), on_click=moodle_dialog.close).props(
                        "flat no-caps"
                    )
                    disconnect_moodle_button = ui.button(
                        tr("Disconnect"),
                        on_click=disconnect_moodle,
                    ).props("flat no-caps")
                    disconnect_moodle_button.visible = status.moodle_configured
                    pairing_button = ui.button(
                        tr("Generate pairing code")
                        if config.mode == "live"
                        else tr("Simulate connection"),
                        on_click=connect_moodle_extension,
                    ).props("unelevated no-caps color=positive")

            @ui.refreshable
            def connection_cards() -> None:
                with ui.column().classes("connection-list gap-3 w-full"):
                    for icon, name, connected, configured, copy, action in (
                        (
                            "account_balance",
                            "Student Portal",
                            status.portal,
                            status.portal_configured,
                            tr("Class timetable and registered courses"),
                            portal_dialog.open,
                        ),
                        (
                            "school",
                            "Moodle",
                            status.moodle,
                            status.moodle_configured,
                            tr("Assignments and course deadlines from your Moodle account"),
                            moodle_dialog.open,
                        ),
                    ):
                        if connected:
                            status_text, status_class = tr("Connected"), "status-connected"
                        elif configured:
                            status_text, status_class = (
                                tr("Connection saved")
                                if config.mode == "live"
                                else tr("Credentials saved"),
                                "status-configured",
                            )
                        else:
                            status_text, status_class = tr("Not configured"), "status-neutral"

                        with ui.element("article").classes("connection-card"):
                            with ui.element("div").classes("connection-icon"):
                                ui.icon(icon, size="22px")
                            with ui.column().classes("gap-0 flex-grow"):
                                ui.label(tr(name)).classes("connection-name")
                                ui.label(copy).classes("connection-copy")
                            with ui.row().classes("connection-controls items-center gap-2"):
                                ui.badge(status_text).classes(status_class)
                                ui.button(
                                    (
                                        tr("Update Portal session")
                                        if (
                                            config.mode == "live"
                                            and name == "Student Portal"
                                            and configured
                                        )
                                        else tr("Update credentials")
                                        if name == "Student Portal" and configured
                                        else tr("Update Moodle session")
                                        if name == "Moodle" and configured
                                        else tr("Connect")
                                    ),
                                    on_click=action,
                                ).props("outline no-caps").classes("connection-action")

            with ui.element("main").classes("settings-main"):
                ui.label(tr("Settings")).classes("page-title")
                ui.label(tr("Account and connected university services.")).classes(
                    "settings-subtitle"
                )

                with ui.element("section").classes("settings-section"):
                    with ui.element("article").classes("data-card gap-3 wrap"):
                        ui.label(tr("Language")).classes("connection-name")
                        ui.toggle(
                            LANGUAGES,
                            value=current_language(),
                            on_change=change_language,
                        ).props(f'no-caps unelevated color=positive aria-label="{tr("Language")}"')

                with ui.element("section").classes("settings-section"):
                    ui.label(tr("Calendar account")).classes("settings-section-title")
                    with ui.element("article").classes("account-card"):
                        with ui.element("div").classes("connection-icon"):
                            ui.icon("person", size="22px")
                        with ui.column().classes("gap-0 flex-grow"):
                            ui.label(user.username).classes("connection-name")
                            ui.label(
                                tr("Supabase account email")
                                if config.mode == "live"
                                else tr("Smart Calendar username")
                            ).classes("connection-copy")
                        ui.button(
                            tr("Change password"), on_click=password_dialog.open
                        ).props("outline no-caps").classes("connection-action")

                with ui.element("section").classes("settings-section"):
                    ui.label(tr("Connected accounts")).classes("settings-section-title")
                    connection_cards()

                with ui.element("section").classes("settings-section"):
                    with ui.row().classes(
                        "source-section-heading items-end justify-between w-full"
                    ):
                        with ui.column().classes("gap-0"):
                            ui.label(tr("Information sources")).classes(
                                "settings-section-title source-title"
                            )
                            ui.label(
                                tr("Choose which crawler sources appear in your calendar.")
                            ).classes("connection-copy")
                        with ui.row().classes("source-actions gap-1"):
                            ui.button(
                                tr("Enable all"),
                                on_click=lambda: toggle_all_sources(True),
                            ).props("flat no-caps").classes("source-action")
                            ui.button(
                                tr("Disable all"),
                                on_click=lambda: toggle_all_sources(False),
                            ).props("flat no-caps").classes("source-action")

                    async def update_source(source_name: str, enabled: bool) -> None:
                        try:
                            await backend.set_source_enabled(user, source_name, enabled)
                        except Exception:
                            ui.notify(
                                tr("Could not save this source preference."),
                                type="negative",
                                position="bottom-right",
                            )
                            source_list.refresh()
                            return
                        if enabled:
                            disabled_sources.discard(source_name)
                        else:
                            disabled_sources.add(source_name)

                    def backend_source_status(source_name: str) -> tuple[str, str] | None:
                        connected = {
                            "Portal": status.portal,
                            "Moodle": status.moodle,
                        }.get(source_name)
                        if connected is None:
                            return None
                        return (
                            (tr("Connected"), "source-status-connected")
                            if connected
                            else (tr("Needs attention"), "source-status-warning")
                        )

                    async def toggle_all_sources(enabled: bool) -> None:
                        try:
                            await backend.set_all_sources_enabled(user, enabled)
                        except Exception:
                            ui.notify(
                                tr("Could not save source preferences."),
                                type="negative",
                                position="bottom-right",
                            )
                            return
                        disabled_sources.clear()
                        if not enabled:
                            disabled_sources.update(
                                source.name
                                for _, sources in SOURCE_GROUPS
                                for source in sources
                            )
                        source_list.refresh()

                    @ui.refreshable
                    def source_list() -> None:
                        with ui.element("div").classes("source-groups"):
                            for group_name, sources in SOURCE_GROUPS:
                                with ui.element("div").classes("source-group"):
                                    ui.label(tr(group_name)).classes("source-group-title")
                                    for source in sources:
                                        with ui.element("article").classes("source-row"):
                                            with ui.column().classes("gap-0 flex-grow"):
                                                with ui.row().classes(
                                                    "source-name-row items-center gap-1"
                                                ):
                                                    ui.link(
                                                        source.name,
                                                        source.url,
                                                        new_tab=True,
                                                    ).classes("source-name source-site-link")
                                                    ui.icon(
                                                        "open_in_new", size="14px"
                                                    ).classes("source-link-icon")
                                                ui.label(tr(source.detail)).classes("source-detail")
                                            source_health = backend_source_status(source.name)
                                            if source_health:
                                                ui.label(source_health[0]).classes(
                                                    f"source-status {source_health[1]}"
                                                )
                                            ui.switch(
                                                value=source.name not in disabled_sources,
                                                on_change=lambda event, name=source.name: update_source(
                                                    name, bool(event.value)
                                                ),
                                            ).props("color=positive")

                    source_list()

                with ui.element("section").classes("settings-section"):
                    ui.label(tr("Data")).classes("settings-section-title")
                    with ui.element("article").classes("data-card"):
                        with ui.column().classes("gap-0"):
                            ui.label(tr("Calendar data")).classes("connection-name")
                            last_updated_label = ui.label(last_updated_text()).classes(
                                "last-updated"
                            )

        settings_content()
