from __future__ import annotations

from dataclasses import asdict

from nicegui import app, ui

from WebServer.Website.components.auth_intro import render_auth_intro
from WebServer.Website.components.language_picker import render_language_picker
from WebServer.Website.config import AppConfig
from WebServer.Website.core.backend import AuthenticationError, ClientBackend
from WebServer.Website.core.controller import ClientController
from WebServer.Website.core.models import ClientUser
from WebServer.Website.i18n import set_document_language, tr
from WebServer.Website.theme import apply_theme


def register_login_page(backend: ClientBackend, config: AppConfig) -> None:
    @ui.page("/", language=None)
    @ui.page("/login", language=None)
    async def login_page() -> None:
        apply_theme()
        set_document_language(initial=True)
        if app.storage.user.get("user"):
            ui.navigate.to("/calendar")
            return

        ui.page_title(tr("Sign in · Smart Calendar"))
        intro = ui.refreshable(render_auth_intro)

        def update_language() -> None:
            ui.page_title(tr("Sign in · Smart Calendar"))
            intro.refresh()
            title.set_text(tr("Welcome back"))
            subtitle.set_text(tr("Sign in to open your calendar."))
            username.set_label(tr(account_label))
            password.set_label(tr("Password"))
            login_button.set_text(tr("Sign in"))
            signup_prompt.set_text(tr("New here?"))
            signup_link.set_text(tr("Create account"))
            if config.mode == "mock":
                demo_title.set_text(tr("Demo account"))
            message.visible = False

        with ui.element("main").classes("login-page"):
            intro()

            with ui.element("section").classes("login-form-wrap"):
                with ui.element("div").classes("auth-language-corner"):
                    render_language_picker(update_language)
                with ui.card().classes("login-card"):
                    title = ui.label(tr("Welcome back")).classes("form-title")
                    subtitle = ui.label(tr("Sign in to open your calendar.")).classes("form-subtitle")
                    account_label = "Email" if config.mode == "live" else "Username"
                    username = ui.input(tr(account_label)).props(
                        "outlined autocomplete=username"
                    ).classes("w-full")
                    password = ui.input(tr("Password"), password=True).props(
                        "outlined password-toggle"
                    ).classes("w-full")
                    message = ui.label().classes("login-error")
                    message.visible = False

                    controller = ClientController(backend)

                    async def submit() -> None:
                        message.visible = False
                        if not username.value or not password.value:
                            message.text = tr(
                                "Enter your email and password."
                                if config.mode == "live"
                                else "Enter your username and password."
                            )
                            message.visible = True
                            return
                        login_button.props(add="loading disable")
                        try:
                            previous = app.storage.user.pop("user", None)
                            app.storage.user.pop("auth_session", None)
                            if previous:
                                backend.logout(ClientUser(**previous))
                            user = await controller.login(username.value, password.value)
                            auth_session = backend.export_auth_session(user)
                            app.storage.user["user"] = asdict(user)
                            if auth_session:
                                app.storage.user["auth_session"] = auth_session
                            ui.navigate.to("/calendar")
                        except AuthenticationError as exc:
                            message.text = tr(str(exc))
                            message.visible = True
                        except Exception:
                            message.text = tr("The calendar service is unavailable. Try again shortly.")
                            message.visible = True
                        finally:
                            login_button.props(remove="loading disable")

                    login_button = ui.button(tr("Sign in"), on_click=submit).props(
                        "unelevated no-caps"
                    ).classes("login-button w-full")
                    password.on("keydown.enter", submit)

                    with ui.row().classes("auth-switch items-center justify-center w-full"):
                        signup_prompt = ui.label(tr("New here?"))
                        signup_link = ui.link(tr("Create account"), "/signup").classes("auth-switch-link")

                    if config.mode == "mock":
                        with ui.element("div").classes("demo-note"):
                            demo_title = ui.label(tr("Demo account")).classes("demo-title")
                            ui.label("student / demo").classes("demo-credentials")
