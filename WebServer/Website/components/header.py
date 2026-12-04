from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from WebServer.Website.i18n import tr
from WebServer.Website.core.models import ClientUser


def render_header(
    user: ClientUser,
    *,
    active: str,
    mode: str,
    on_refresh: Callable,
    on_logout: Callable,
) -> Callable:
    with ui.header().classes("app-header"):
        @ui.refreshable
        def content() -> None:
            with ui.row().classes("brand-block items-center gap-3"):
                with ui.element("div").classes("brand-mark"):
                    ui.icon("calendar_month", size="22px")
                with ui.column().classes("gap-0"):
                    ui.label("Smart Calendar").classes("brand-name")
                    ui.label("FIT · HCMUS").classes("brand-kicker")

            with ui.row().classes("header-nav items-center gap-2"):
                ui.link(tr("Calendar"), "/calendar").classes(
                    f"nav-link {'active' if active == 'calendar' else ''}"
                )
                ui.link(tr("Settings"), "/settings").classes(
                    f"nav-link {'active' if active == 'settings' else ''}"
                )
                if mode == "mock":
                    ui.badge(tr("MOCK")).props("outline").classes("mock-badge")
                ui.button(
                    tr("Refresh tasks"),
                    icon="sync",
                    on_click=on_refresh,
                ).props(
                    f'flat no-caps aria-label="{tr("Refresh tasks")}"'
                ).classes("sync-button")
                with ui.button(icon="person").props(f'round flat aria-label="{tr("Account menu")}"').classes("account-button"):
                    with ui.menu().classes("account-menu"):
                        ui.label(user.username).classes("account-name")
                        ui.separator()
                        ui.menu_item(tr("Calendar"), on_click=lambda: ui.navigate.to("/calendar"))
                        ui.menu_item(tr("Settings"), on_click=lambda: ui.navigate.to("/settings"))
                        ui.separator()
                        ui.menu_item(tr("Log out"), on_click=on_logout)

        content()
    return content.refresh
