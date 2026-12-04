from __future__ import annotations

from collections.abc import Callable
from urllib.parse import urlsplit
from WebServer.Website.components.filters import VN_TZ, WEEKDAYS

from nicegui import ui

from WebServer.Website.i18n import format_date, tr

from WebServer.Website.core.controller import ClientController


STATUS_LABELS = {
    "scheduled": ("Scheduled", "scheduled"),
    "rejected": ("Removed", "rejected"),
    "proposed": ("Unscheduled", "proposed"),
}


def render_task_panel(
    controller: ClientController,
    *,
    on_select_item: Callable[[str], None],
    on_edit_task: Callable[[str], None],
    on_remove_from_schedule: Callable[[str], None],
    on_restore_to_schedule: Callable[[str], None],
    on_delete_task: Callable[[str], None],
) -> None:
    selected_date = controller.state.selected_date
    if (
        controller.state.view == "schedule"
        and controller.state.schedule is not None
    ):
        items = [
            it
            for it in controller.state.schedule.scheduled_items
            if it.day == selected_date
        ]
    else:
        items = controller.items_for_date(selected_date)
    selected = controller.selected_item

    with ui.element("aside").classes("task-panel"):
        ui.label(
            tr("Scheduled on date")
            if controller.state.view == "schedule"
            else tr("Selected date")
        ).classes("eyebrow")
        ui.label(format_date(selected_date, "%A, %B {day}", "{weekday}, %d/%m")).classes("selected-date")
        ui.label(tr("{count} item" if len(items) == 1 else "{count} items", count=len(items))).classes(
            "selected-count"
        )

        with ui.column().classes("selected-list gap-2 w-full"):
            if not items:
                with ui.column().classes("empty-day items-center gap-2 w-full"):
                    ui.icon("event_available", size="32px")
                    ui.label(tr("No items on this date")).classes("empty-title")
            for item in items:
                with ui.element("button").classes(
                    " ".join(
                        (
                            "selected-item",
                            f"selected-kind-{item.kind}",
                            "active" if selected and selected.id == item.id else "",
                        )
                    )
                ).on("click", lambda chosen=item: on_select_item(chosen.id)):
                    ui.element("span").classes(f"item-dot kind-{item.kind}")
                    with ui.column().classes("gap-0 items-start min-w-0"):
                        ui.label(item.title).classes("selected-item-title")
                        ui.label(item.time_label).classes("selected-item-meta")

        if selected:
            ui.separator().classes("panel-separator")
            status_text, status_cls = STATUS_LABELS.get(
                selected.status, ("Unscheduled", "proposed")
            )
            with ui.column().classes(
                f"task-detail detail-kind-{selected.kind} gap-3 w-full"
            ) as detail_container:
                scope = selected.scope
                record = controller.state.search_snapshot.get_task((scope, selected.task_id)) if scope else None
                if record is not None:
                    detail_container.classes(remove="task-detail")
                    ui.label(tr(status_text)).classes(f"status-chip {status_cls}")
                    render_record_details(record, occurrence=selected)
                else:
                    with ui.row().classes("items-center justify-between w-full wrap gap-1"):
                        with ui.row().classes("items-center gap-1"):
                            ui.label(tr("Notice" if selected.kind == "announcement" else selected.kind.title())).classes(
                                f"type-badge solid-kind-{selected.kind}"
                            )
                            ui.label(tr(status_text)).classes(f"status-chip {status_cls}")
                            if selected.flexible:
                                ui.label(tr("Flexible")).classes("status-chip proposed")
                        if selected.points is not None and selected.points > 0:
                            pts_text = tr("+{count} pts", count=selected.points)
                            if selected.training_point_category:
                                pts_text += f" · {selected.training_point_category}"
                            ui.label(pts_text).classes("points-label")

                    ui.label(selected.title).classes("detail-title")

                    if selected.schedule_reason:
                        ui.label(selected.schedule_reason).classes(
                            "reason-pill warning"
                            if selected.status != "rejected"
                            else "reason-pill neutral"
                        )

                    if selected.description:
                        ui.label(selected.description).classes("detail-description")

                    deadline_str = (
                        format_date(selected.deadline, "%d %b %Y, %H:%M", "%d/%m/%Y, %H:%M")
                        if selected.deadline
                        else None
                    )
                    est_str = (
                        tr("{hours:g}h estimated", hours=selected.estimated_hours)
                        if selected.estimated_hours
                        else None
                    )
                    for icon, value in (
                        ("schedule", selected.time_label),
                        ("flag", f'{tr("Deadline")}: {deadline_str}' if deadline_str else None),
                        ("hourglass_bottom", est_str),
                        ("school", selected.course),
                        ("location_on", selected.location),
                        ("storage", selected.source),
                    ):
                        if value:
                            with ui.row().classes("detail-row items-start gap-2"):
                                ui.icon(icon, size="18px")
                                ui.label(value)

                    if selected.source_url:
                        ui.link(
                            tr("Open official source"),
                            selected.source_url,
                            new_tab=True,
                        ).classes("source-link")

                with ui.column().classes("w-full gap-2 mt-1"):
                    with ui.row().classes("gap-2 wrap w-full"):
                        ui.button(
                            tr("Edit / Complete info"),
                            icon="edit",
                            on_click=lambda tid=selected.task_id: on_edit_task(tid),
                        ).props("outline dense no-caps")
                        if selected.status == "rejected":
                            ui.button(
                                tr("Restore to schedule"),
                                icon="restore",
                                on_click=lambda tid=selected.task_id: on_restore_to_schedule(
                                    tid
                                ),
                            ).props("outline dense no-caps color=positive")
                        else:
                            ui.button(
                                tr("Remove from schedule"),
                                icon="visibility_off",
                                on_click=lambda tid=selected.task_id: on_remove_from_schedule(
                                    tid
                                ),
                            ).props("outline dense no-caps")
                    ui.button(
                        tr("Delete task"),
                        icon="delete_outline",
                        on_click=lambda tid=selected.task_id: on_delete_task(tid),
                    ).props("flat dense no-caps color=negative").classes("self-start")


def scheduled_time(value) -> str:
    if value.date is not None:
        day = format_date(value.date, "%d %b %Y", "%d/%m/%Y")
    elif value.day is not None:
        day = tr("Every {day}", day=tr(WEEKDAYS[value.day]))
    else:
        day = tr("Date not provided")
    return day + (value.time.strftime(", %H:%M") if value.time is not None else "")


def _vietnam_time(value) -> str:
    shown = format_date(value.astimezone(VN_TZ), "%d %b %Y, %H:%M", "%d/%m/%Y, %H:%M")
    return f'{shown} ({tr("Vietnam")})'


def render_record_details(record, *, occurrence=None) -> None:
    with ui.column().classes(f"task-detail detail-kind-{record.type} gap-3 w-full"):
        with ui.row().classes("items-center justify-between w-full"):
            ui.label(tr("Notice" if record.type == "announcement" else record.type.title())).classes(
                f"type-badge solid-kind-{record.type}")
            ui.label(tr(record.scope.title())).classes("detail-scope")
        ui.label(record.title).classes("detail-title")
        ui.label(tr("{count} training points", count=record.training_points) if record.training_points is not None
                 else tr("Training points not provided")).classes("points-label")
        if record.description:
            ui.label(record.description).classes("detail-description")
        for label, value in ((tr("Course"), record.course), (tr("Publisher"), record.publisher)):
            if value:
                ui.label(f"{label}: {value}").classes("detail-row")
        for label, value in ((tr("Deadline"), record.deadline),
                             (tr("Registration opens"), record.registration_start),
                             (tr("Registration closes"), record.registration_end)):
            if value is not None:
                ui.label(f"{label}: {_vietnam_time(value)}").classes("detail-row")
        for label, field in ((tr("Scheduled start"), "start_time"), (tr("Scheduled end"), "end_time")):
            value = getattr(record, field)
            instant = getattr(occurrence, "start" if field == "start_time" else "end", None)
            if instant is not None:
                text = _vietnam_time(instant)
            elif value is not None:
                text = scheduled_time(value)
            else:
                continue
            ui.label(f"{label}: {text}").classes("detail-row")
        if record.deadline is None and not any(
            value is not None and value.date is not None for value in (record.start_time, record.end_time)
        ) and occurrence is None:
            ui.label(tr("Date not provided")).classes("detail-row")
        if occurrence is not None and occurrence.location:
            ui.label(f'{tr("Location")}: {occurrence.location}').classes("detail-row")
        try:
            source = urlsplit(record.source_url or "")
        except ValueError:
            return
        if source.scheme in {"http", "https"} and source.netloc:
            ui.link(tr("Open official source"), record.source_url, new_tab=True).classes("source-link")
