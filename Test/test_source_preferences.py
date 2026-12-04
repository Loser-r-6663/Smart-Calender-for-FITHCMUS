import asyncio
from datetime import datetime
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ScrapingServer.Standardization.ExtractedTask import ExtractedTask
from ScrapingServer.Standardization.Task import Task
from WebServer.Website.core.mock_backend import MockBackend
from WebServer.Website.core.models import ClientUser
from WebServer.Website.core.source_preferences import ALL_SOURCE_NAMES


def test_registry_contains_every_crawler_source() -> None:
    assert len(ALL_SOURCE_NAMES) == 14
    assert "Portal" in ALL_SOURCE_NAMES
    assert "Moodle" in ALL_SOURCE_NAMES
    assert "Đoàn khoa - Liên chi hội khoa Toán Tin" in ALL_SOURCE_NAMES
    assert "Facebook Khoa Công nghệ thông tin" in ALL_SOURCE_NAMES


def test_toan_tin_source_is_valid_for_extracted_and_scheduled_tasks() -> None:
    source_platform = "Đoàn khoa - Liên chi hội khoa Toán Tin"
    extracted = ExtractedTask(
        title="Thông báo Toán Tin",
        type="announcement",
        source_url="https://example.invalid",
        source_platform=source_platform,
        updated_at=datetime(2026, 1, 1),
    )
    scheduled = Task(
        title=extracted.title,
        type=extracted.type,
        source_url=extracted.source_url,
        source_platform=source_platform,
    )

    assert extracted.source_platform == scheduled.source_platform == source_platform


def test_every_crawler_source_has_an_external_url() -> None:
    from WebServer.Website.core.source_preferences import SOURCE_GROUPS

    sources = [source for _, group in SOURCE_GROUPS for source in group]
    assert all(source.url.startswith("https://") for source in sources)


def test_source_preferences_are_per_user_and_filter_backend_results() -> None:
    async def scenario() -> None:
        backend = MockBackend()
        first = ClientUser(id="first", username="first")
        second = ClientUser(id="second", username="second")
        for user in (first, second):
            await backend.save_portal_credentials(user, "fictional-student", "fictional-password")
            assert (await backend.sync(user)).ok

        await backend.set_source_enabled(first, "Moodle", False)
        assert await backend.get_disabled_sources(first) == {"Moodle"}
        assert await backend.get_disabled_sources(second) == set()
        assert all(
            task.get("source_platform") != "Moodle"
            for task in await backend.get_tasks(first)
        )
        assert any(
            task.get("source_platform") == "Moodle"
            for task in await backend.get_tasks(second)
        )

        await backend.set_all_sources_enabled(first, False)
        assert await backend.get_disabled_sources(first) == set(ALL_SOURCE_NAMES)
        assert await backend.get_tasks(first) == []

        await backend.set_all_sources_enabled(first, True)
        assert await backend.get_disabled_sources(first) == set()

    asyncio.run(scenario())
