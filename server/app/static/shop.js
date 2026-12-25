// Ticks on the shopping list. Each one is kept on the phone first and
// sent afterwards, so a lost signal never loses a tick.
const signal = document.getElementById("signal");
const list = document.getElementById("list");
const NAME = `ticks:${list.dataset.for}`;
const AT_ONCE = 50;
let shown = list.innerHTML;
let painted = false;
let busy = false;
let again = false;
let problem = "";

// An action stays here until a fresh list shows it was received.
function queue() {
  return JSON.parse(localStorage.getItem(NAME) || "[]");
}

function change(edit) {
  localStorage.setItem(NAME, JSON.stringify(edit(queue())));
}

function rowOf(line) {
  return [...list.querySelectorAll(".item")]
    .find((row) => row.dataset.line === line);
}

// Show waiting actions on top of what the site said.
function paint() {
  const week = list.dataset.week;
  for (const action of queue().filter((one) => one.week === week)) {
    const row = rowOf(action.line);
    if (!row) continue;
    painted = true;
    const ticked = !action.undo;
    row.querySelector("input").checked = ticked;
    row.classList.toggle("done", ticked);
  }
  const done = document.getElementById("done");
  if (done) {
    done.textContent = list.querySelectorAll(".item.done:not(.gone)").length;
  }
}

function say(state) {
  const waiting = queue().filter((action) => !action.sent).length;
  const ticks = waiting === 1 ? "1 change is" : `${waiting} changes are`;
  let words = problem;
  if (state === "away") {
    const made = new Date(list.dataset.made).toLocaleString([], {
      weekday: "long", hour: "2-digit", minute: "2-digit",
    });
    words = `No answer from the site. This is the list from ${made}. ` +
      (waiting ? `${ticks} saved on this phone.` : "You can still tick things.");
  } else if (state === "signed-out") {
    words = `You are signed out. ${waiting ? `${ticks} saved on this phone. ` : ""}`;
  }
  signal.classList.toggle("on", Boolean(words));
  // Screen readers read this aloud, so change it only when needed.
  if (signal.dataset.words === words) return;
  signal.dataset.words = words;
  signal.textContent = words;
  if (state === "signed-out") {
    const link = document.createElement("a");
    link.href = "/sign-in?next=/list";
    link.textContent = "Sign in";
    signal.append(link);
  }
}

async function send() {
  for (;;) {
    const batch = queue().filter((one) => !one.sent).slice(0, AT_ONCE);
    if (!batch.length) return "";
    const reply = await fetch("/list/ticks", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Ticks": "1" },
      body: JSON.stringify(batch),
      redirect: "manual",
      signal: AbortSignal.timeout(15000),
    });
    if (reply.type === "opaqueredirect") return "signed-out";
    if (!reply.ok) throw new Error(`The site said ${reply.status}`);
    const { done, refused } = await reply.json();
    if (!done.length && !refused.length) throw new Error("No progress");
    if (refused.length) {
      problem = "Something you ticked could not be saved. Please check the list.";
    }
    change((all) => all
      .filter((one) => !refused.includes(one.ref))
      .map((one) => (done.includes(one.ref) ? { ...one, sent: true } : one)));
  }
}

async function refresh() {
  const received = queue().filter((one) => one.sent).map((one) => one.ref);
  const reply = await fetch(location.pathname + location.search, {
    redirect: "manual",
  });
  if (reply.type === "opaqueredirect") return "signed-out";
  if (!reply.ok || reply.headers.has("X-Saved-Copy")) return "away";
  const page = new DOMParser()
    .parseFromString(await reply.text(), "text/html");
  const fresh = page.getElementById("list");
  if (!fresh || fresh.dataset.for !== list.dataset.for) {
    // Somebody else has signed in on this phone.
    location.reload();
    return "";
  }
  Object.assign(list.dataset, fresh.dataset);
  change((all) => all.filter(
    (one) => one.week !== list.dataset.week || !received.includes(one.ref),
  ));
  if (fresh.innerHTML !== shown || painted) replace(fresh);
  return "";
}

// Put the new list in place, without closing lines or losing focus.
function replace(fresh) {
  shown = fresh.innerHTML;
  const open = [...list.querySelectorAll(".item details[open]")]
    .map((one) => one.closest(".item").dataset.line);
  const focus = document.activeElement?.closest?.(".item")?.dataset.line;
  const inBox = document.activeElement?.matches("input");
  list.replaceChildren(...fresh.childNodes);
  painted = false;
  for (const line of open) {
    rowOf(line)?.querySelector("details")?.setAttribute("open", "");
  }
  if (focus) {
    rowOf(focus)?.querySelector(inBox ? "input" : "summary")?.focus();
  }
}

async function sync() {
  if (busy) {
    again = true;
    return;
  }
  busy = true;
  let state;
  do {
    // Something new may be ticked while an earlier try is failing.
    again = false;
    try {
      state = (await send()) || (await refresh());
    } catch {
      state = "away";
    }
  } while (again);
  busy = false;
  paint();
  say(state);
}

list.addEventListener("change", (event) => {
  const box = event.target;
  const row = box.closest(".item");
  if (!row) return;
  const { line } = row.dataset;
  const action = { ref: crypto.randomUUID(), week: list.dataset.week, line };
  if (box.checked) {
    action.amounts = JSON.parse(row.dataset.enough);
  } else {
    const here = queue().filter((one) => one.week === action.week
      && one.line === line && !one.undo);
    action.undo = [...new Set([
      ...row.dataset.ticks.split(" ").filter(Boolean),
      ...here.map((one) => one.ref),
    ])];
  }
  problem = "";
  try {
    change((all) => [...all, action]);
  } catch {
    box.checked = !box.checked;
    problem = "This phone has no room to save ticks.";
    say("");
    return;
  }
  paint();
  sync();
});

window.addEventListener("online", sync);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) sync();
});
setInterval(() => {
  if (!document.hidden) sync();
}, 20000);

paint();
if ("serviceWorker" in navigator) {
  // The first visit has to be fetched again to be kept.
  navigator.serviceWorker.addEventListener("controllerchange", sync);
  navigator.serviceWorker
    .register("/list-worker.js", { scope: "/list" })
    .catch(() => {});
}
sync();
