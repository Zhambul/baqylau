/* dashboard/static/sw.js — the Web Push service worker. Served at the ROOT path /sw.js (not /static/) so its scope is
   the whole origin — the one reason the server has a bespoke /sw.js route.

   Deliberately minimal: it exists ONLY to receive a push while the installed
   app isn't the foreground tab and raise a system notification, and to focus
   the app when that notification is tapped. It caches nothing and intercepts no
   fetches — the dashboard is a live SSE app, never an offline one. app.js owns
   registration + subscription; the server (dashboard/webpush.py) owns sending. */

// Take control of open pages as soon as a new worker is installed, so a
// refreshed app.js and its worker agree on the same build.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

// The tag a session's alert is shown under. MUST agree with
// notify/channels.push_tag — a resolve push closes by tag, so a mismatch here
// leaves the banner up forever.
const tagFor = (sessionId) => "baqylau-" + (sessionId || "");

// Apple subscriptions use local cleanup when the app returns.
function resolveAlert(d) {
  return self.registration.getNotifications({ tag: d.tag || tagFor(d.session_id) })
    .then((ns) => ns.forEach((n) => n.close()))
    .catch(() => {});
}

// The system can accept a notification without displaying a banner.
async function reportPush(d, received, result, error) {
  try {
    const event = (name, timestamp, details) => ({
      name, timestamp, session_id: d.session_id || null, details,
    });
    await fetch("/api/application/browser-events", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: AbortSignal.timeout(5000),
      body: JSON.stringify({
        client_id: "service-worker",
        device_id: d.device_id || "unknown",
        events: [
          event("push.received", received, { kind: d.kind || "" }),
          event(result, Date.now(), { error: error?.name || "" }),
        ],
      }),
    });
  } catch {
    // A telemetry failure must not change notification delivery.
  }
}

async function showAlert(d, title, options) {
  const received = Date.now();
  try {
    await self.registration.showNotification(title, options);
  } catch (error) {
    await reportPush(d, received, "push.failed", error);
    throw error;
  }
  await reportPush(d, received, "push.accepted");
}

self.addEventListener("push", (e) => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (_) { d = {}; }
  const title = d.title || "baqylau";
  const body = d.body || "";
  const sessionId = d.session_id || "";
  // update the app-icon badge to the needs-you count carried in the push, so
  // the icon is right even though the app is closed (the app itself keeps the
  // badge live from the sessions snapshot while open). Ahead of the type split: a resolve carries the
  // decremented count, and fixing the icon is half of what it is for.
  if (typeof d.badge === "number" && "setAppBadge" in self.navigator) {
    (d.badge ? self.navigator.setAppBadge(d.badge) : self.navigator.clearAppBadge())
      .catch(() => {});
  }
  if (d.type === "resolve") { e.waitUntil(resolveAlert(d)); return; }
  e.waitUntil(showAlert(d, title, {
    body,
    // tag collapses repeat alerts for the same session into one banner (a
    // re-fired asking/done replaces rather than stacks), and is what a resolve
    // push closes by.
    tag: tagFor(sessionId),
    renotify: true,
    data: { url: d.url || "/", session_id: sessionId },
  }));
});

// Tapping the notification focuses an already-open dashboard window (navigating
// it to the deep link) or opens a fresh one. The URL is the same ?s=<sessionId> deep
// link the Telegram alert uses — app.js translates it into the #/s/<sessionId> route.
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const url = (e.notification.data && e.notification.data.url) || "/";
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true })
    .then((wins) => {
      for (const w of wins) {
        if ("focus" in w) {
          if ("navigate" in w) { try { w.navigate(url); } catch (_) { /* cross-origin */ } }
          return w.focus();
        }
      }
      return self.clients.openWindow(url);
    }));
});
