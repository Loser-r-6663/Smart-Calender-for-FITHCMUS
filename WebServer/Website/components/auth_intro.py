from collections.abc import Callable

from nicegui import events, ui

from client.i18n import LANGUAGES, current_language, set_document_language, set_language, tr


def render_auth_intro() -> None:
    """Shared left-hand introduction for sign-in and sign-up pages."""
    with ui.element("section").classes("login-intro"):
        with ui.element("div").classes("login-brand"):
            ui.icon("calendar_month", size="28px")
            ui.label("Smart Calendar")
        with ui.column().classes("login-features gap-4"):
            for icon, title, copy, kind in (
                (
                    "school",
                    tr("Class timetable"),
                    tr("Recurring Portal classes at a glance."),
                    "class",
                ),
                (
                    "assignment",
                    tr("Upcoming work"),
                    tr("Moodle deadlines beside your schedule."),
                    "assignment",
                ),
                (
                    "event",
                    tr("Training-point opportunities"),
                    tr("Find campus events and see the points you can earn."),
                    "event",
                ),
            ):
                with ui.row().classes(
                    f"feature-row feature-{kind} items-start gap-3"
                ):
                    ui.icon(icon, size="20px")
                    with ui.column().classes("gap-0"):
                        ui.label(title).classes("feature-title")
                        ui.label(copy).classes("feature-copy")


def render_auth_language_toggle(on_change: Callable[[], None]) -> None:
    """Switch the language in place on an authentication page."""
    def change_language(event: events.ValueChangeEventArguments) -> None:
        set_language(event.value)
        set_document_language()
        toggle.props(f'aria-label="{tr("Language")}"')
        on_change()

    with ui.row().classes("w-full justify-end"):
        toggle = ui.toggle(
            LANGUAGES, value=current_language(), on_change=change_language
        ).props(f'no-caps dense unelevated color=positive aria-label="{tr("Language")}"')
