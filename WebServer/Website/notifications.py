from __future__ import annotations

import logging

from nicegui import Client, ui

from WebServer.Website.i18n import tr


logger = logging.getLogger(__name__)


def log_feedback(
    event: str,
    *,
    ok: bool,
    shown: bool = False,
    detail: str | Exception | None = None,
) -> None:
    logger.log(
        logging.INFO if ok else logging.WARNING,
        "notification event=%s outcome=%s visibility=%s detail=%r",
        event,
        "success" if ok else "failure",
        "shown" if shown else "suppressed",
        detail,
    )


def notify(
    client: Client,
    event: str,
    *,
    ok: bool = True,
    message: str | None = None,
    detail: str | Exception | None = None,
) -> None:
    shown = False
    if message is not None:
        try:
            # The control that initiated the action may have been replaced by a refresh.
            with client:
                ui.notify(
                    message,
                    type="positive" if ok else "negative",
                    position="bottom-right",
                )
        except RuntimeError:
            pass
        else:
            shown = True
    log_feedback(
        event, ok=ok, shown=shown, detail=detail if detail is not None else message
    )


def show_inline_hint(
    label: ui.label,
    event: str,
    message: str,
    *,
    ok: bool = False,
    detail: str | Exception | None = None,
) -> None:
    label.text = tr(message)
    label.visible = True
    log_feedback(event, ok=ok, shown=True, detail=detail if detail is not None else message)
