const PORTAL_URL = "https://portal.ctdb.hcmus.edu.vn/sinh-vien/ket-qua-dkhp";
const MOODLE_URL = "https://courses.ctda.hcmus.edu.vn/my/";

const appUrlInput = document.querySelector("#app-url");
const pairingCodeInput = document.querySelector("#pairing-code");
const sendButton = document.querySelector("#send");
const statusMessage = document.querySelector("#status");

chrome.storage.local.get(["smartCalendarUrl"], ({ smartCalendarUrl }) => {
  if (smartCalendarUrl) appUrlInput.value = smartCalendarUrl;
});

function showStatus(message, failed = false) {
  statusMessage.textContent = message;
  statusMessage.style.color = failed ? "#a32121" : "#176b55";
}

function normalizeSameSite(value) {
  switch (value) {
    case "strict":
      return "Strict";
    case "lax":
      return "Lax";
    case "no_restriction":
      return "None";
    default:
      return undefined;
  }
}

function serializeCookie(cookie) {
  return {
    name: cookie.name,
    value: cookie.value,
    domain: cookie.domain,
    path: cookie.path,
    expires: Number.isFinite(cookie.expirationDate)
      ? cookie.expirationDate
      : -1,
    httpOnly: cookie.httpOnly,
    secure: cookie.secure,
    sameSite: normalizeSameSite(cookie.sameSite),
  };
}

function belongsToHost(cookie, url) {
  const cookieHost = cookie.domain.replace(/^\./, "").toLowerCase();
  const allowedHosts =
    url === PORTAL_URL
      ? ["portal.ctdb.hcmus.edu.vn", "ctdb.hcmus.edu.vn"]
      : ["courses.ctda.hcmus.edu.vn"];
  return allowedHosts.includes(cookieHost);
}

document.querySelector("#open-portal").addEventListener("click", () => {
  chrome.tabs.create({ url: PORTAL_URL });
});

document.querySelector("#open-moodle").addEventListener("click", () => {
  chrome.tabs.create({ url: MOODLE_URL });
});

async function sendSessions() {
  const appUrl = appUrlInput.value.trim();
  const pairingCode = pairingCodeInput.value.trim();
  let appOrigin;

  try {
    const appAddress = new URL(appUrl);
    if (
      appAddress.protocol !== "https:" ||
      appAddress.username ||
      appAddress.password ||
      !pairingCode
    ) {
      throw new Error();
    }
    appOrigin = appAddress.origin;
  } catch {
    showStatus("Enter the HTTPS app URL and pairing code.", true);
    return;
  }

  sendButton.disabled = true;
  try {
    const originPattern = `${appOrigin}/*`;
    const hasPermission = await chrome.permissions.contains({
      origins: [originPattern],
    });
    if (!hasPermission) {
      const granted = await chrome.permissions.request({
        origins: [originPattern],
      });
      if (!granted) {
        showStatus("Permission to contact Smart Calendar was denied.", true);
        return;
      }
    }

    const [portalCookies, moodleCookies] = await Promise.all([
      chrome.cookies.getAll({ url: PORTAL_URL }),
      chrome.cookies.getAll({ url: MOODLE_URL }),
    ]);
    const portalSessionCookies = portalCookies
      .filter((cookie) => belongsToHost(cookie, PORTAL_URL))
      .map(serializeCookie);
    const moodleSessionCookies = moodleCookies
      .filter(
        (cookie) =>
          cookie.name === "MoodleSession" &&
          belongsToHost(cookie, MOODLE_URL),
      )
      .map(serializeCookie);

    if (!portalSessionCookies.length && !moodleSessionCookies.length) {
      showStatus(
        "No Portal or Moodle session cookies found. Sign in to at least one service and retry.",
        true,
      );
      return;
    }

    showStatus("Sending the available service sessions securely...");
    const response = await fetch(`${appOrigin}/api/session`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pairing_code: pairingCode,
        portal_cookies: portalSessionCookies,
        moodle_cookies: moodleSessionCookies,
      }),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(
        payload.detail || `Smart Calendar returned HTTP ${response.status}`,
      );
    }

    await chrome.storage.local.set({ smartCalendarUrl: appOrigin });
    pairingCodeInput.value = "";
    showStatus(
      `Connected ${[
        portalSessionCookies.length ? "Portal" : "",
        moodleSessionCookies.length ? "Moodle" : "",
      ]
        .filter(Boolean)
        .join(" and ")}. You can close this popup.`,
    );
  } catch (error) {
    showStatus(error.message || "Could not connect to Smart Calendar.", true);
  } finally {
    sendButton.disabled = false;
  }
}

sendButton.addEventListener("click", sendSessions);
