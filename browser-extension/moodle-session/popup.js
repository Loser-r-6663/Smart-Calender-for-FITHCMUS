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

async function sendMoodleSession() {
  const appUrl = appUrlInput.value.trim();
  const pairingCode = pairingCodeInput.value.trim();
  let appOrigin;

  try {
    appOrigin = new URL(appUrl).origin;
    if (!appUrl.startsWith("https://") || !pairingCode) {
      throw new Error();
    }
  } catch {
    showStatus("Enter the HTTPS app URL and pairing code.", true);
    return;
  }

  sendButton.disabled = true;
  try {
    const [activeTab] = await chrome.tabs.query({
      active: true,
      currentWindow: true,
    });
    let activeOrigin;
    try {
      activeOrigin = activeTab?.url ? new URL(activeTab.url).origin : "";
    } catch {
      activeOrigin = "";
    }
    if (activeOrigin !== new URL(MOODLE_URL).origin) {
      showStatus("Open Moodle in this tab and sign in before connecting.", true);
      return;
    }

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

    const cookies = await chrome.cookies.getAll({ url: MOODLE_URL });
    const sessionCookies = cookies.filter(
      (cookie) => cookie.name === "MoodleSession",
    );
    if (sessionCookies.length === 0) {
      showStatus("No Moodle session cookie found. Sign in to Moodle and retry.", true);
      return;
    }

    const transferCookies = sessionCookies.map((cookie) => ({
      name: cookie.name,
      value: cookie.value,
      domain: cookie.domain,
      path: cookie.path,
      expires: Number.isFinite(cookie.expirationDate) ? cookie.expirationDate : -1,
      httpOnly: cookie.httpOnly,
      secure: cookie.secure,
      sameSite: normalizeSameSite(cookie.sameSite),
    }));

    showStatus("Sending the Moodle session securely...");
    const response = await fetch(`${appOrigin}/api/moodle/session`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pairing_code: pairingCode,
        cookies: transferCookies,
      }),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(payload.detail || `Smart Calendar returned HTTP ${response.status}`);
    }

    await chrome.storage.local.set({ smartCalendarUrl: appOrigin });
    pairingCodeInput.value = "";
    showStatus("Moodle session connected. You can close this popup.");
  } catch (error) {
    showStatus(error.message || "Could not connect to Smart Calendar.", true);
  } finally {
    sendButton.disabled = false;
  }
}

sendButton.addEventListener("click", sendMoodleSession);
