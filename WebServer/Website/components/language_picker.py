from collections.abc import Callable

from nicegui import events, ui

from WebServer.Website.i18n import LANGUAGES, current_language, set_document_language, set_language, tr


def render_language_picker(on_change: Callable[[], None]) -> None:
    def change_language(event: events.ValueChangeEventArguments) -> None:
        set_language(event.value)
        set_document_language()
        picker.props(f'aria-label="{tr("Language")}"')
        on_change()

    picker = ui.select(
        LANGUAGES, value=current_language(), on_change=change_language
    ).classes("language-picker").props(
        f'outlined dense options-dense behavior=menu color=primary aria-label="{tr("Language")}"'
    )
    with picker.add_slot("prepend"):
        ui.icon("language")
    picker.add_slot("option", """
        <q-item v-bind="props.itemProps">
            <q-item-section>{{ props.opt.label }}</q-item-section>
            <q-item-section v-if="props.selected" side>
                <q-icon name="check" color="primary" />
            </q-item-section>
        </q-item>
    """)
