"use strict";

/* ==========================================================================
   KECS front-end. Plain JavaScript, no libraries.
   The page asks the server for fresh data every few seconds ("polling"), so
   new alerts and notices show up without anyone reloading the page.
   ========================================================================== */

const POLL_MS = 3000;

/* ---------- small helpers ---------- */

// Talk to the server. Sends/receives JSON and throws an Error on failure.
async function api(url, options = {}) {
  const opts = { method: "GET", headers: {}, ...options };
  if (opts.body !== undefined) {
    opts.method = opts.method === "GET" ? "POST" : opts.method;
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(opts.body);
  }
  const res = await fetch(url, opts);
  if (res.status === 401) {            // session ended -> back to login
    window.location.href = "/login";
    throw new Error("Please log in again.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

// Build an HTML element:  h("p", {class: "muted"}, "some text")
// Text is added with createTextNode, so anything users type is shown as
// plain text and can never run as code (this prevents XSS).
function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined) continue;
    node.append(child instanceof Node ? child : document.createTextNode(child));
  }
  return node;
}

// "2026-11-30 14:05:09" -> "11-30 14:05"
function shortTime(stamp) {
  return stamp ? stamp.slice(5, 16) : "";
}

function capitalize(word) {
  return word.charAt(0).toUpperCase() + word.slice(1);
}

// Show/hide the "lost connection" bar.
function setOnline(isOnline) {
  document.getElementById("offline-banner").hidden = isOnline;
}

// Run fn now and then again every POLL_MS, even if one try fails.
function poll(fn) {
  async function tick() {
    try {
      await fn();
      setOnline(true);
    } catch (err) {
      if (err instanceof TypeError) setOnline(false);   // fetch() couldn't reach the phone
    }
    setTimeout(tick, POLL_MS);
  }
  tick();
}

// Only redraw a box when its data really changed (keeps typing/scroll intact).
function makeRenderer(box, render) {
  let last = "";
  return function (data) {
    const snapshot = JSON.stringify(data);
    if (snapshot === last) return;
    last = snapshot;
    box.replaceChildren(render(data));
  };
}

/* ---------- pieces used on more than one page ---------- */

function statusBadge(status) {
  const css = status === "Picked up" ? "badge badge-ok" : "badge badge-wait";
  return h("span", { class: css }, status);
}

const KNOWN_TYPES = ["flood", "earthquake", "fire", "landslide", "medical"];

function typeBadge(type) {
  // Typed-in emergencies get the plain badge; known ones keep their colour.
  const key = String(type).toLowerCase();
  const extra = KNOWN_TYPES.includes(key) ? " type-" + key : "";
  return h("span", { class: "badge badge-type" + extra }, capitalize(type));
}

function renderReplies(replies) {
  if (!replies.length) return null;
  return h("ul", { class: "replies" },
    replies.map(r =>
      h("li", {},
        h("strong", {}, r.author + ": "), r.body,
        h("span", { class: "time" }, " " + shortTime(r.created_at))
      )
    )
  );
}

// Draw the list of disaster notices. canClear = show the Clear button (team).
function renderNotices(notices, canClear, onClear) {
  if (!notices.length) {
    return h("p", { class: "muted" }, "No active disaster notices.");
  }
  return h("div", {},
    notices.map((n, index) =>
      h("article", { class: "notice" + (index === 0 ? " notice-latest" : "") },
        h("div", { class: "row" },
          typeBadge(n.type),
          h("strong", {}, n.area),
          h("span", { class: "time" }, shortTime(n.created_at))
        ),
        h("p", {}, n.instructions),
        h("p", { class: "muted small" }, "Posted by " + n.author),
        canClear
          ? h("button", { class: "btn btn-small", onclick: () => onClear(n.id) }, "Clear notice")
          : null
      )
    )
  );
}

/* ==========================================================================
   Page: public home (no login)
   The browser remembers the sender's name and the secret token of each alert
   it sent (in localStorage) so it can show their status and replies later.
   ========================================================================== */

// localStorage can be unavailable (e.g. some private windows), so never crash.
const store = {
  get(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw === null ? fallback : JSON.parse(raw);
    } catch (err) { return fallback; }
  },
  set(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (err) { /* ignore */ }
  },
};

function initHome() {
  const form = document.getElementById("alert-form");
  const formMsg = document.getElementById("form-msg");

  form.name.value = store.get("kecs_name", "");     // remember who you are

  // Room menu: only show the rooms on the chosen floor.
  const roomsByFloor = JSON.parse(form.room.dataset.rooms);
  function fillRooms() {
    const rooms = roomsByFloor[form.floor.value] || [];
    form.room.replaceChildren(
      h("option", { value: "", disabled: "", selected: "" }, "Choose your room"),
      ...rooms.map(room => h("option", { value: room }, room))
    );
  }
  form.floor.addEventListener("change", fillRooms);
  fillRooms();

  const drawNotices = makeRenderer(
    document.getElementById("notices"),
    notices => renderNotices(notices, false)
  );

  const drawMyAlerts = makeRenderer(document.getElementById("my-alerts"), alerts => {
    if (!alerts.length) return h("p", { class: "muted" }, "You have not sent any alerts.");
    return h("div", {},
      alerts.map(a =>
        h("article", { class: "card alert" },
          h("div", { class: "row" },
            typeBadge(a.type),
            h("strong", {}, a.room + " · " + a.floor),
            statusBadge(a.status)
          ),
          a.message ? h("p", {}, a.message) : null,
          h("p", { class: "muted small" },
            "Sent " + shortTime(a.created_at) +
            (a.picked_up_at ? " · Picked up " + shortTime(a.picked_up_at) : "")),
          renderReplies(a.replies)
        )
      )
    );
  });

  async function refresh() {
    const tokens = store.get("kecs_tokens", []);
    const [notices, alerts] = await Promise.all([
      api("/api/notices"),
      tokens.length
        ? api("/api/my-alerts", { method: "POST", body: { tokens } })
        : Promise.resolve([]),
    ]);
    drawNotices(notices);
    drawMyAlerts(alerts);
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();               // stop the browser reloading the page
    const button = form.querySelector("button");
    button.disabled = true;
    formMsg.className = "form-msg";
    formMsg.textContent = "Sending…";
    try {
      const result = await api("/api/alerts", {
        method: "POST",
        body: {
          name: form.name.value,
          type: form.type.value,
          floor: form.floor.value,
          room: form.room.value,
          message: form.message.value,
        },
      });
      // remember this alert's token and the person's name
      const tokens = store.get("kecs_tokens", []);
      tokens.push(result.token);
      store.set("kecs_tokens", tokens.slice(-50));
      store.set("kecs_name", form.name.value.trim());

      form.reset();
      fillRooms();                       // reset() put the floor back to the first one
      form.name.value = store.get("kecs_name", "");
      formMsg.textContent = "Alert sent. The rescue team can see it now.";
      formMsg.classList.add("ok");
      refresh();
    } catch (err) {
      formMsg.textContent = err instanceof TypeError
        ? "Could not reach the host phone. Check you are still on its hotspot."
        : err.message;
      formMsg.classList.add("bad");
    } finally {
      button.disabled = false;
    }
  });

  poll(refresh);
}

/* ==========================================================================
   Page: admin panel
   ========================================================================== */
function initAdmin() {
  const inboxCount = document.getElementById("inbox-count");
  const noticeForm = document.getElementById("notice-form");
  const noticeMsg = document.getElementById("notice-msg");

  // Text typed in reply boxes is remembered here so a refresh never wipes it.
  const drafts = {};

  async function clearNotice(id) {
    await api("/api/notices/" + id + "/clear", { method: "POST", body: {} });
    refresh();
  }

  async function pickUp(id) {
    await api("/api/alerts/" + id + "/pickup", { method: "POST", body: {} });
    refresh();
  }

  async function sendReply(id) {
    const text = (drafts[id] || "").trim();
    if (!text) return;
    await api("/api/alerts/" + id + "/reply", { method: "POST", body: { body: text } });
    drafts[id] = "";
    refresh();
  }

  const drawNotices = makeRenderer(
    document.getElementById("notices"),
    notices => renderNotices(notices, true, clearNotice)
  );

  const drawInbox = makeRenderer(document.getElementById("inbox"), alerts => {
    if (!alerts.length) return h("p", { class: "muted" }, "No alerts yet.");
    return h("div", {},
      alerts.map(a => {
        const box = h("textarea", {
          rows: "2", maxlength: "500", placeholder: "Reply to the sender…",
          oninput: e => { drafts[a.id] = e.target.value; },
        });
        box.value = drafts[a.id] || "";
        return h("article", { class: "card alert" + (a.status === "Sent" ? " alert-new" : "") },
          h("div", { class: "row" },
            typeBadge(a.type),
            h("strong", {}, a.room + " · " + a.floor),
            statusBadge(a.status)
          ),
          h("p", { class: "sender" }, a.sender_name),
          a.message ? h("p", {}, a.message) : null,
          h("p", { class: "muted small" },
            shortTime(a.created_at) +
            (a.picked_up_at ? " · Picked up " + shortTime(a.picked_up_at) : "")),
          renderReplies(a.replies),
          a.status === "Sent"
            ? h("button", { class: "btn btn-primary btn-small", onclick: () => pickUp(a.id) },
                "Mark picked up")
            : null,
          box,
          h("button", { class: "btn btn-small", onclick: () => sendReply(a.id) }, "Send reply")
        );
      })
    );
  });

  async function refresh() {
    const [notices, alerts] = await Promise.all([
      api("/api/notices"),
      api("/api/inbox"),
    ]);
    drawNotices(notices);
    drawInbox(alerts);
    const waiting = alerts.filter(a => a.status === "Sent").length;
    inboxCount.textContent = waiting ? waiting + " waiting" : "";
    document.title = waiting ? "(" + waiting + ") Admin - KECS" : "Admin - KECS";
  }

  noticeForm.addEventListener("submit", async event => {
    event.preventDefault();
    const button = noticeForm.querySelector("button");
    button.disabled = true;
    noticeMsg.className = "form-msg";
    try {
      await api("/api/notices", {
        method: "POST",
        body: {
          type: document.getElementById("n-type").value,
          area: document.getElementById("n-area").value,
          instructions: document.getElementById("n-text").value,
        },
      });
      noticeForm.reset();
      noticeMsg.textContent = "Notice posted.";
      noticeMsg.classList.add("ok");
      refresh();
    } catch (err) {
      noticeMsg.textContent = err.message;
      noticeMsg.classList.add("bad");
    } finally {
      button.disabled = false;
    }
  });

  // Delete buttons: two taps (button, then confirm) so nothing is lost by accident.
  function setupWipe(id, url, doneText) {
    const box = document.getElementById(id);
    const q = role => box.querySelector('[data-role="' + role + '"]');
    const start = q("start"), confirmBox = q("confirm"), yes = q("yes"), no = q("no"), msg = q("msg");

    start.addEventListener("click", () => {
      start.hidden = true;
      confirmBox.hidden = false;
      msg.textContent = "";
    });
    no.addEventListener("click", () => {
      confirmBox.hidden = true;
      start.hidden = false;
    });
    yes.addEventListener("click", async () => {
      yes.disabled = true;
      msg.className = "form-msg";
      try {
        await api(url, { method: "POST", body: {} });
        if (url !== "/api/wipe/notices") Object.keys(drafts).forEach(k => delete drafts[k]);
        msg.textContent = doneText;
        msg.classList.add("ok");
        refresh();
      } catch (err) {
        msg.textContent = err.message;
        msg.classList.add("bad");
      } finally {
        yes.disabled = false;
        confirmBox.hidden = true;
        start.hidden = false;
      }
    });
  }

  setupWipe("wipe-notices", "/api/wipe/notices", "All announcements were deleted.");
  setupWipe("wipe-alerts", "/api/wipe/alerts", "All user calls were deleted.");
  setupWipe("wipe-all", "/api/wipe", "Everything was deleted. The dashboard is clean.");

  poll(refresh);
}

/* ==========================================================================
   Page: analytics (admin only). Charts are made from plain <div>s.
   ========================================================================== */
function initAnalytics() {
  function bars(box, items) {
    const max = Math.max(1, ...items.map(i => i.count));
    box.replaceChildren(...(items.length ? items.map(i =>
      h("div", { class: "bar-row" },
        h("span", { class: "bar-label" }, capitalize(i.label)),
        h("div", { class: "bar-track" },
          h("div", { class: "bar-fill", style: "width:" + (i.count / max * 100) + "%" })),
        h("span", { class: "bar-num" }, String(i.count))
      )) : [h("p", { class: "muted" }, "No data yet.")]));
  }

  function columns(box, perHour) {
    const max = Math.max(1, ...perHour);
    box.replaceChildren(...perHour.map((n, hour) =>
      h("div", { class: "col", title: hour + ":00  -  " + n + " alerts" },
        h("div", { class: "col-fill", style: "height:" + (n / max * 100) + "%" }),
        h("span", { class: "col-label" }, hour % 3 === 0 ? String(hour) : "")
      )));
  }

  function minutes(secs) {
    if (secs === null) return "-";
    return secs < 90 ? secs + " s" : (secs / 60).toFixed(1) + " min";
  }

  async function refresh() {
    const d = await api("/api/analytics");
    const kpi = (value, label) => h("div", { class: "kpi" }, h("b", {}, String(value)), h("span", {}, label));
    document.getElementById("kpis").replaceChildren(
      kpi(d.total, "Alerts received"),
      kpi(d.total ? Math.round(d.picked_up / d.total * 100) + "%" : "-", "Picked up"),
      kpi(minutes(d.avg_response_seconds), "Average response time"),
      kpi(d.waiting, "Still waiting")
    );
    bars(document.getElementById("chart-type"), d.by_type);
    bars(document.getElementById("chart-floor"), d.by_floor);
    bars(document.getElementById("chart-room"), d.by_room);
    columns(document.getElementById("chart-hour"), d.by_hour);
  }
  poll(refresh);
}

/* ---------- start the right code for the current page ---------- */
const page = document.body.dataset.page;
if (page === "home") initHome();
if (page === "admin") initAdmin();
if (page === "analytics") initAnalytics();
