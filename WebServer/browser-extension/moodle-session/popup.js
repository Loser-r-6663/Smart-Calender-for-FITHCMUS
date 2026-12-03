const APP_URL = "https://smart-calender-for-fithcmus.onrender.com";
const PORTAL_URL = "https://portal.ctdb.hcmus.edu.vn/sinh-vien/ket-qua-dkhp";
const MOODLE_URL = "https://courses.ctda.hcmus.edu.vn/my/";

const pairingCodeInput = document.querySelector("#pairing-code");
const sendButton = document.querySelector("#send");
const sendLabel = document.querySelector("#send-label");
const statusMessage = document.querySelector("#status");

function showStatus(message, failed = false) {
  statusMessage.textContent = message;
  statusMessage.dataset.state = failed ? "error" : "success";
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
  const pairingCode = pairingCodeInput.value.trim();
  if (!pairingCode) {
    showStatus("Paste the one-time pairing code from Settings.", true);
    pairingCodeInput.focus();
    return;
  }

  sendButton.disabled = true;
  sendLabel.textContent = "Connecting...";
  try {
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
        "No signed-in session found. Sign in to Portal or Moodle and try again.",
        true,
      );
      return;
    }

    showStatus("Sending your available sessions securely...");
    const response = await fetch(`${APP_URL}/api/session`, {
      method: "POST",
      redirect: "error",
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

    pairingCodeInput.value = "";
    const connected = [
      portalSessionCookies.length ? "Portal" : "",
      moodleSessionCookies.length ? "Moodle" : "",
    ]
      .filter(Boolean)
      .join(" and ");
    showStatus(
      `${connected} connected. Refresh Settings to update the status.`,
    );
  } catch (error) {
    showStatus(error.message || "Could not connect to Smart Calendar.", true);
  } finally {
    sendButton.disabled = false;
    sendLabel.textContent = "Send available sessions";
  }
}

sendButton.addEventListener("click", sendSessions);
