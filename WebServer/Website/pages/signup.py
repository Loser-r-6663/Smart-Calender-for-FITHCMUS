from __future__ import annotations

from dataclasses import asdict

from nicegui import app, ui

from WebServer.Website.components.auth_intro import render_auth_intro
from WebServer.Website.components.language_picker import render_language_picker
from WebServer.Website.config import AppConfig
from WebServer.Website.core.backend import ClientBackend, RegistrationError
from WebServer.Website.core.models import ClientUser
from WebServer.Website.i18n import set_document_language, tr
from WebServer.Website.theme import apply_theme


def register_signup_page(backend: ClientBackend, config: AppConfig) -> None:
    @ui.page("/signup", language=None)
    async def signup_page() -> None:
        apply_theme()
        set_document_language(initial=True)
        if app.storage.user.get("user"):
            ui.navigate.to("/calendar")
            return

        ui.page_title(tr("Create account · Smart Calendar"))
        intro = ui.refreshable(render_auth_intro)

        def update_language() -> None:
            ui.page_title(tr("Create account · Smart Calendar"))
            intro.refresh()
            title.set_text(tr("Create account"))
            subtitle.set_text(tr("Set up your Smart Calendar login."))
            username.set_label(tr(account_label))
            password.set_label(tr("Password"))
            confirmation.set_label(tr("Confirm password"))
            signup_button.set_text(tr("Create account"))
            login_prompt.set_text(tr("Already registered?"))
            login_link.set_text(tr("Sign in"))
            message.visible = False

        with ui.element("main").classes("login-page"):
            intro()

            with ui.element("section").classes("login-form-wrap"):
                with ui.element("div").classes("auth-language-corner"):
                    render_language_picker(update_language)
                with ui.card().classes("login-card"):
                    title = ui.label(tr("Create account")).classes("form-title")
                    subtitle = ui.label(tr("Set up your Smart Calendar login.")).classes(
                        "form-subtitle"
                    )
                    account_label = "Email" if config.mode == "live" else "Username"
                    username = ui.input(tr(account_label)).props(
                        "outlined autocomplete=username"
                    ).classes("w-full")
                    password = ui.input(tr("Password"), password=True).props(
                        "outlined password-toggle autocomplete=new-password"
                    ).classes("w-full")
                    confirmation = ui.input(tr("Confirm password"), password=True).props(
                        "outlined password-toggle autocomplete=new-password"
                    ).classes("w-full")
                    message = ui.label().classes("login-error")
                    message.visible = False

                    async def submit() -> None:
                        message.visible = False
                        clean_username = (username.value or "").strip()
                        if config.mode == "live" and "@" not in clean_username:
                            message.text = tr("Enter a valid email address.")
                            message.visible = True
                            return
                        if len(clean_username) < 3:
                            message.text = tr("{field} must contain at least 3 characters.", field=tr(account_label))
                            message.visible = True
                            return
                        if len(password.value or "") < 8:
                            message.text = tr("Password must contain at least 8 characters.")
                            message.visible = True
                            return
                        if password.value != confirmation.value:
                            message.text = tr("Passwords do not match.")
                            message.visible = True
                            return

                        signup_button.props(add="loading disable")
                        try:
                            previous = app.storage.user.pop("user", None)
                            app.storage.user.pop("auth_session", None)
                            if previous:
                                backend.logout(ClientUser(**previous))
                            user = await backend.register(clean_username, password.value)
                            auth_session = backend.export_auth_session(user)
                            app.storage.user["user"] = asdict(user)
                            if auth_session:
                                app.storage.user["auth_session"] = auth_session
                            password.value = ""
                            confirmation.value = ""
                            ui.navigate.to("/settings")
                        except RegistrationError as exc:
                            message.text = tr(str(exc))
                            message.visible = True
                        except Exception:
                            message.text = (
                                tr("The account service is unavailable. Try again shortly.")
                            )
                            message.visible = True
                        finally:
                            signup_button.props(remove="loading disable")

                    signup_button = ui.button(
                        tr("Create account"), on_click=submit
                    ).props("unelevated no-caps").classes("login-button w-full")
                    confirmation.on("keydown.enter", submit)

                    with ui.row().classes(
                        "auth-switch items-center justify-center w-full"
                    ):
                        login_prompt = ui.label(tr("Already registered?"))
                        login_link = ui.link(tr("Sign in"), "/login").classes("auth-switch-link")
