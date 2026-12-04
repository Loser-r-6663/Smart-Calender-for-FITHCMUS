import os
import json
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from ScrapingServer.Standardization.User import User
from ScrapingServer.Standardization.BaseTask import Location, DateDayTime
from ScrapingServer.Crawler.BaseCrawler.BaseCrawler import RawTask
from ScrapingServer.Crawler.BaseCrawler.PlaywrightCrawler import PlaywrightCrawler

APP_ROLE = os.environ.get("APP_ROLE")

get_location = lambda v: Location(room=v, campus="Nguyễn Văn Cừ (cơ sở 1)") if v else None
def get_daytime(v: str):
    if not v: return (None, None)
    day, time_range = v.split(" ")
    start_time, end_time = time_range.split("-")

    start_time = datetime.strptime(start_time, "%H:%M").time()
    end_time = datetime.strptime(end_time, "%H:%M").time()

    return DateDayTime(day=day, time=start_time), DateDayTime(day=day, time=end_time)


class PortalCrawler(PlaywrightCrawler):
    def __init__(self, user: User):
        self.history_key = None
        self.state_key = (
            "PortalState-" + sha256(user.id.encode("utf-8")).hexdigest() if user.id else None
        )

        self.login_url = "https://portal.ctdb.hcmus.edu.vn/Login?returnurl=%2fsinh-vien%2fket-qua-dkhp"
        self.home_url = "https://portal.ctdb.hcmus.edu.vn/sinh-vien/ket-qua-dkhp"
        self.user = user

    def get_state(self):
        if self.user.portal_session:
            return json.loads(self.user.portal_session)

    def check_state(self):
        if not self.state:
            if APP_ROLE == "SERVER":
                raise ConnectionError(
                    "Portal requires a browser session. Reconnect using the extension."
                )
            if not (self.user.portal_username and self.user.portal_password):
                raise ConnectionError(
                    "Portal session is missing. Reconnect using the extension."
                )
            return False, {"headless": False, "storage_state": None}

        headless = APP_ROLE == "SERVER"
        return False, {"headless": headless, "storage_state": self.state}

    def login(self, settings):
        page, context, browser = self.launch_engine(self.home_url, settings)
        try:
            if getattr(self, 'state', None) is None:
                self.state = {}

            if page.url.startswith(self.login_url):
                username = self.user.portal_username
                password = self.user.portal_password
                if not username or not password:
                    raise ConnectionError(
                        "Portal session expired. Reconnect using the extension."
                    )
                page.locator('xpath=//*[@id="dnn_ctr_Login_Login_DNN_txtUsername"]').fill(username)
                page.locator('xpath=//*[@id="dnn_ctr_Login_Login_DNN_txtPassword"]').fill(password)
                page.locator('xpath=//*[@id="dnn_ctr_Login_Login_DNN_cmdLogin"]').click()

                try:
                    page.wait_for_url(
                        lambda url: url.startswith(self.home_url),
                        timeout=30_000 if APP_ROLE == "SERVER" else 120_000,
                    )
                except Exception as exc:
                    current_url = page.url
                    try:
                        page_text = page.locator("body").inner_text(timeout=3000)
                    except Exception:
                        page_text = "Page text unavailable"
                    raise AssertionError(
                        "Portal login failed before reaching the timetable page "
                        f"(current URL: {current_url}). Page text: {page_text[:1000]}"
                    ) from exc

                if APP_ROLE == "SERVER" or self.state_key is None:
                    self.state.update(context.storage_state())
                else:
                    state_file = Path("ScrapingServer/Crawler/State") / f"{self.state_key}.json"
                    state_file.parent.mkdir(parents=True, exist_ok=True)
                    self.state.update(context.storage_state(path=str(state_file)))
        finally:
            browser.close()

    def browse_page(self, page):
        page.wait_for_selector("table", timeout=10000)
        rows = page.locator("table tr").all()
        if not rows: return []

        # Extract headers and table data
        headers = rows[0].locator("th").all_inner_texts()
        table = [
            dict(zip(headers, row.locator("td").all_inner_texts()))
            for row in rows[1:] if row.locator("td").count() > 0
        ]

        # Process table data and create RawTask objects
        raw_tasks: list[RawTask] = []
        for row in table:
            title = f'{row["Mã MH"]} · {row["Tên MH"]}'
            course = row["Tên MH"]

            dur_loc = lambda st: str(st).rstrip(")").split(" (") if "(" in st else (st or None, None)
            duration, location = dur_loc(row["Lịch LT"]); time_range = get_daytime(duration)
            raw_task = RawTask(
                title=title,
                type="class",
                description="Lý Thuyết" if row["Lịch LT"] else None,
                start_time=time_range[0],
                end_time=time_range[1],
                course=course,
                location=get_location(location),
                link=self.home_url
            )
            raw_tasks.append(raw_task)

            if row["Lịch TH"]:
                duration, location = dur_loc(row["Lịch TH"]); time_range = get_daytime(duration)
                raw_task = RawTask(
                    title=title,
                    type="class",
                    description="Thực Hành",
                    start_time=time_range[0],
                    end_time=time_range[1],
                    course=course,
                    location=get_location(location),
                    link=self.home_url
                )
                raw_tasks.append(raw_task)

        return raw_tasks
