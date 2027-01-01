"use strict";
{
/* ---------------------------------------------------------------- small helpers */
const $ = id => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const { aria, ...p } = props, n = Object.assign(document.createElement(tag), p); for (const k in aria || {}) n.setAttribute(k === "role" ? k : "aria-" + k, aria[k]); n.append(...kids.flat(Infinity).filter(k => k != null && k !== false)); return n; };
const btn = (text, onclick, more = {}) => el("button", { type: "button", onclick, ...more }, text);
const clock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const ago = t => { const d = (Date.now() / 1000 - t) / 86400; return d < 1 ? "Today" : d < 30 ? `${Math.floor(d)}d` : d < 365 ? `${Math.floor(d / 30)}mo` : `${Math.floor(d / 365)}y`; };
const P = {
  home: "M4 11l8-7 8 7v9h-6v-6h-4v6H4z", song: "M8 18V6l9-2v11M8 18a2.5 2.5 0 11-5 0 2.5 2.5 0 015 0zM17 15a2.5 2.5 0 11-5 0 2.5 2.5 0 015 0zM20 6v5M22.5 8.5h-5", clock: "M4 12a8 8 0 108-8 8 8 0 00-6 2.7L4 9M4 4v5h5M10.5 9v6l4.5-3z", tray: "M12 3v12M7 10.5l5 5 5-5M4 17v3h16v-3", people: "M9 11a3.5 3.5 0 100-7 3.5 3.5 0 000 7zM2.5 20c0-4 2.5-6 6.5-6s6.5 2 6.5 6M16 4.5a3.5 3.5 0 010 6M18 14.5c2.5.8 3.5 2.7 3.5 5.5", lift: "M12 12V3M8 6.5L12 3l4 3.5M5 15v4M8.5 14v6M12 15v6M15.5 14v6M19 15v4", album: "M12 3a9 9 0 100 18 9 9 0 000-18zM12 9.5a2.5 2.5 0 100 5 2.5 2.5 0 000-5z",
  cut: "M6 9a3 3 0 100-6 3 3 0 000 6zM6 21a3 3 0 100-6 3 3 0 000 6zM8.5 8l11.5 9M8.5 16L20 7", longer: "M4 5v14M8 12h12M16 8l4 4-4 4", flip: "M8 7L3 12l5 5M16 7l5 5-5 5M3 12h18", speed: "M4 17a9 9 0 1116 0M12 15l4-5", fadein: "M4 19C12 19 12 5 20 5", fadeout: "M4 5c8 0 8 14 16 14", swap: "M4 7v10M20 7v10M8 8h8v8H8z", words: "M4 6h16M4 11h10M4 16h6M15 20l5-5M17 13l3 3", stems: "M4 9v6M8 5v14M12 8v8M16 4v16M20 9v6",
  tag: "M3 12V4h8l10 10-8 8zM7.5 8.5h.01",
  queue: "M4 6h16M4 11h16M4 16h8M16 14l5 3.5-5 3.5z", prev: "M6 5v14M19 5.5v13L9 12z", next: "M18 5v14M5 5.5v13L15 12z", shuffle: "M3 7h4l9 10h5M3 17h4l2.5-2.8M13.5 9.8L16 7h5M18.5 4.5L21 7l-2.5 2.5M18.5 14.5L21 17l-2.5 2.5", repeat: "M4 11V9a3 3 0 013-3h13M17 3l3 3-3 3M20 13v2a3 3 0 01-3 3H4M7 21l-3-3 3-3", one: "M4 11V9a3 3 0 013-3h13M17 3l3 3-3 3M20 13v2a3 3 0 01-3 3H4M7 21l-3-3 3-3M11 10.5l1.5-1v5.5", talk: "M4 5h16v11h-8l-4.5 4V16H4zM8.5 10.5h.01M12 10.5h.01M15.5 10.5h.01", share: "M13 5l8 7-8 7v-4c-5 0-8 1.5-10 5 .5-6 4-10.500 10-11z", more: "M12 5h.01M12 12h.01M12 19h.01", vol: "M4 9.500v5h3.500L12 19V5L7.500 9.500zM15.500 9a4 4 0 010 6M18 6.500a8 8 0 010 11", mute: "M4 9.500v5h3.500L12 19V5L7.500 9.500zM16 9.500l5 5M21 9.500l-5 5", radio: "M12 12h.01M8.500 15.500a5 5 0 010-7M15.500 8.500a5 5 0 010 7M5.500 18.500a9 9 0 010-13M18.500 5.500a9 9 0 010 13", get: "M12 4v11M8 11l4 4 4-4M4 19h16", side: "M9 6l6 6-6 6", x: "M6 6l12 12M18 6L6 18",
  up: "M7 11v9H4v-9zM7 12l4-8c1.6 0 2.4 1 2.4 2.4L13 10h5.5a1.8 1.8 0 011.8 2.1l-1.1 6.3a2 2 0 01-2 1.6H7", check: "M5 12.5l4.5 4.5L19 7.5", sort: "M4 6h16M4 12h11M4 18h6", filter: "M4 5h16l-6.3 7.5V19l-3.4-2v-4.5z", list: "M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01", bars: "M4 10v4M8 6v12M12 9v6M16 4v16M20 10v4", grid: "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z", pen: "M4 20l1-4L16 5l3 3L8 19zM14 7l3 3",
  play: "M7 4.5v15l12-7.5z", pause: "M6 5h4.5v14H6zM13.5 5H18v14h-4.5z", down: "M6 9l6 6 6-6", plus: "M12 5v14M5 12h14", trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5",
  save: "M7 4h10v16l-5-4-5 4z", shelf: "M5 4v16M9.5 4v16M14 4v16M17 4.5l3.5 15", big: "M9 4H4v5M15 20h5v-5M4 4l6 6M20 20l-6-6", info: "M12 3a9 9 0 100 18 9 9 0 000-18zM12 11v5M12 7.6v.2",
  wand: "M4 20L15 9M14 4v3M19 9h3M17.5 6.5l2-2M10 5l1 1M18 13l1 1", again: "M20 11a8 8 0 00-14.5-4L4 9M4 4v5h5M4 13a8 8 0 0014.5 4l1.5-2M20 20v-5h-5", note: "M9 18V5l11-2v13M9 18a3 3 0 11-6 0 3 3 0 016 0zM20 16a3 3 0 11-6 0 3 3 0 016 0z",
  folder: "M3 6h6l2 2h10v11H3z", dots: "M5 12h.01M12 12h.01M19 12h.01", star: "M12 3.5l2.6 5.6 6.1.7-4.5 4.2 1.2 6-5.4-3-5.4 3 1.2-6L3.3 9.8l6.1-.7z", pic: "M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15.5 9h.01", mic: "M12 3a3 3 0 013 3v5a3 3 0 01-6 0V6a3 3 0 013-3zM5 11a7 7 0 0014 0M12 18v3", file: "M12 15V4M8 8l4-4 4 4M4 15v5h16v-5", ear: "M7 9a5 5 0 0110 0c0 4-4 4-4 8a3 3 0 01-5.5 1.6M10 9.5a2 2 0 014 0c0 1.5-1.5 2-1.5 3", stop: "M7 7h10v10H7z",
};
const icon = name => { const NS = "http://www.w3.org/2000/svg", s = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); if (["prev", "next", "share"].includes(name)) s.style.fill = "currentColor"; if (["play", "pause"].includes(name)) s.setAttribute("class", "solid"); if (name === "dots" || name === "more") s.style.strokeWidth = 3; p.setAttribute("d", P[name]); s.append(p); return s; };
const ic = (name, label, onclick, more) => el("button", { type: "button", className: "ic", title: label, aria: { label }, onclick, ...more }, icon(name));
async function api(path, method = "GET", body, raw) {
  const r = await fetch("/api/" + path, { method, headers: body && !raw ? { "Content-Type": "application/json" } : {}, body: raw ? body : body && JSON.stringify(body) });
  const d = await r.json().catch(() => ({}));
  if (r.status === 401) { unload(); location.replace("/login"); }
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : Array.isArray(d.detail) ? d.detail.map(e => e.msg).join(" ") : "Something went wrong.");
  return d;
}
const store = { get(k, d) { try { return JSON.parse(localStorage[k]) ?? d; } catch { return d; } }, set(k, v) { try { localStorage[k] = JSON.stringify(v); } catch {} } };

/* ---------------------------------------------------------------- dialogs and pop-ups */
let answer = null;
function dialog(big, ...kids) {
  const d = $("dialog"); if (d.open) { d.close(); answer?.(""); } d.className = big ? "big" : ""; $("dialog-form").replaceChildren(...kids); d.returnValue = ""; d.showModal();
  return new Promise(res => answer = res);
}
$("dialog").addEventListener("close", e => { if (!e.target.open) { answer?.(e.target.returnValue); answer = null; } });       // still open: that was the one before it
const ends = (ok, cancel = "Cancel") => el("div", { className: "end" }, cancel && el("button", { value: "", formNoValidate: true }, cancel), el("button", { value: "ok", className: "main" }, ok));
const ask = async (title, text, ok, cancel) => await dialog(false, el("h2", {}, title), el("p", {}, text), ends(ok, cancel)) === "ok";
const tell = (title, text) => ask(title, text, "OK", "");
async function askName(title, value, ok = "Save", max = 80) {
  const i = el("input", { className: "field", value, maxLength: max, required: true, aria: { label: "Name" } });
  const cancel = el("button", { type: "button", onclick: () => $("dialog").close("") }, "Cancel");
  const p = dialog(false, el("h2", {}, title), i, el("div", { className: "end" }, cancel, el("button", { value: "ok", className: "main" }, ok))); i.select();
  return await p === "ok" ? i.value.trim() : "";
}
function pop(anchor, ...kids) {
  const p = $("pop"); p.hidePopover(); ($("dialog").open ? $("dialog") : document.body).append(p); p.replaceChildren(...kids); p.showPopover();
  const a = anchor.getBoundingClientRect(), w = p.offsetWidth, h = p.offsetHeight;
  p.style.left = Math.max(12, Math.min(a.left, innerWidth - w - 12)) + "px";
  p.style.top = Math.max(12, a.bottom + 6 + h > innerHeight - 12 ? Math.min(a.top - h - 6, innerHeight - h - 12) : a.bottom + 6) + "px";
  p.querySelector("input,button")?.focus();
}
const shut = () => $("pop").hidePopover();
const action = (name, text, fn) => btn([icon(name), text], () => { shut(); fn(); }, { className: "do" });
function chooser(anchor, { list, empty, pick, remove, extra = [], find = "Search" }) {
  const box = el("div"), q = el("input", { className: "find", type: "search", placeholder: find, aria: { label: find } });
  const draw = () => {
    const f = q.value.toLowerCase(), all = list(), show = all.filter(x => (x.title + " " + x.text).toLowerCase().includes(f));
    box.replaceChildren(...show.map(x => el("div", { className: "entry" }, el("button", { type: "button", className: "pick", onclick() { shut(); pick(x); } }, el("strong", {}, x.title), x.text && el("span", {}, x.text), x.saved && el("time", {}, ago(x.saved))), remove && ic("trash", `Delete ${x.title}`, async () => { try { await remove(x); await poll(); draw(); } catch (e) { shut(); tell("That didn't work", e.message); } }))));
    if (!show.length) box.append(el("p", {}, all.length ? "Nothing matches." : empty));
  };
  q.oninput = draw; draw(); pop(anchor, ...extra, list().length > 5 ? q : "", box);
}
const shelf = (anchor, name, empty, pick, extra) => chooser(anchor, { list: () => S.shelf[name], empty, pick, extra, remove: x => api(`shelf/${name}/${x.id}`, "DELETE") });
async function keep(name, title, suggested, text) { const t = await askName(title, suggested.slice(0, 60)); if (t) { await act(() => api("shelf/" + name, "POST", { title: t, text })); return t; } }

/* ---------------------------------------------------------------- what's on the page */
const EXAMPLE = `[Verse]
Mama left the porch light on for me
Moths going round like a slow parade
I took the long road home from the city
With a radio song that the static made

[Chorus]
So leave it burning, leave it burning
Little yellow window in the dark
I've been a long time turning, turning
Back to where I left my heart

[Outro]
Leave it burning
I'm in the yard`;
const DEFAULTS = {
  song: { model: "ace", idea: "", lyrics: "", styles: "", exclude: "", voice: "", gender: "", language: "", bpm: "", key: "", reference: "", composing: "full", score: "", scored: "", finish: false, personalize: false, custom: false, seconds: 180, max_mode: false, weirdness: 50, influence: 50, variety: "off", versions: 2, singer: "", singer_title: "", singer_from: "", singer_strength: 50, singer_octave: 0, allowed: false, seed: "", title: "", workspace: "" },
  remake: { mode: "cover", source: "", singer: "", singer_title: "", singer_from: "", singer_strength: 50, singer_octave: 0, allowed: false, lyrics: "", styles: "", exclude: "", gender: "", language: "", max_mode: false, finish: false, closeness: 60, start: 0, end: 0, change: 50, where: "end", longer: 30, instrument: "drums", band: ["drums", "bass", "guitar"], mix: true, versions: 2, seed: "", title: "", workspace: "" },
  speech: { model: "speech", sample: "", sample_title: "", sample_from: "", allowed: false, feeling: 50, hold: 50, speed: 100, language: "en", script: "", tone: "", gender: "", background: false, music: "", music_level: 35, variety: "normal", versions: 1, seed: "", title: "", workspace: "" },
  sound: { sound: "", type: "one-shot", bpm: "", key: "", exclude: "", seconds: 0, influence: 50, versions: 2, seed: "", title: "", workspace: "" },
  image: { prompt: "", look: "", character: "", aspect: "1:1", versions: 1, seed: "", title: "", workspace: "" },
  video: { prompt: "", look: "", character: "", aspect: "9:16", resolution: "480p", seconds: 5, start: "", music: "", music_from: "", exclude: "", versions: 1, seed: "", title: "", workspace: "" },
};
const OPTIONS = { song: ["language", "bpm", "key", "reference", "composing", "score", "finish", "exclude", "voice", "gender", "personalize", "custom", "seconds", "max_mode", "weirdness", "influence", "variety", "versions", "seed"] };
const D = {}; { const old = store.get("drafts", {}); for (const k in DEFAULTS) D[k] = { ...structuredClone(DEFAULTS[k]), ...old[k] }; if (!store.get("drafts")) Object.assign(D.song, { lyrics: EXAMPLE, styles: "soul, warm piano, upright bass, nostalgic, mid tempo", title: "Porch Light" }); }
const V = { tab: "Songs", simple: false, visual: "video", closed: {}, ...store.get("view", {}) };
const kindNow = () => ({ Songs: "song", Remake: "remake", Speech: "speech", Sounds: "sound" })[V.tab] || V.visual;
const engineOf = k => k === "song" ? D.song.model : k === "remake" ? D.remake.mode === "voice" ? "sing" : "ace" : k === "speech" ? D.speech.model : k, engineNow = () => engineOf(kindNow());
const saveView = () => { store.set("view", V); saveSoon(); };
let settingsTimer, loaded = false, savedAs = {}; const parts = () => Object.fromEntries([...Object.entries(D).map(([k, v]) => ["drafts." + k, JSON.stringify(v)]), ...Object.entries(V).map(([k, v]) => ["view." + k, JSON.stringify(v)])]);
const saveNow = first => { clearTimeout(settingsTimer); settingsTimer = 0; const now = parts(), out = { drafts: {}, view: {}, first: first === true }; let any = false; for (const k in now) if (now[k] && now[k] !== savedAs[k]) { const [a, b] = k.split("."); out[a][b] = JSON.parse(now[k]); any = true; } if (!any) return; savedAs = now; const body = JSON.stringify(out); fetch("/api/settings", { method: "PUT", keepalive: body.length < 20000, headers: { "Content-Type": "application/json" }, body }).then(r => { if (!r.ok) savedAs = {}; }).catch(() => { savedAs = {}; }); };
const saveSoon = () => { if (!loaded) return; clearTimeout(settingsTimer); settingsTimer = setTimeout(saveNow, 700); }; addEventListener("pagehide", () => { if (settingsTimer) saveNow(); });
async function loadSettings() { const s = await api("settings"); if (s.drafts) for (const k in DEFAULTS) Object.assign(D[k], s.drafts[k]); if (s.view) Object.assign(V, s.view); loaded = true; if (s.drafts) savedAs = parts(); else saveNow(true); }
let saveTimer; const touched = () => { clearTimeout(saveTimer); saveTimer = setTimeout(() => store.set("drafts", D), 250); saveSoon(); refresh(); };
let refreshers = [], drawn = ""; const refresh = () => { if (drawn === kindNow()) refreshers.forEach(f => f()); };       // not while moving to another page
const set = (k, v) => { D[kindNow()][k] = v; touched(); };

/* ---------------------------------------------------------------- building blocks of the panel */
function card(key, title, tools, body, sub) {
  const closed = !!V.closed[key], b = el("div", { className: "body", hidden: closed }, body), s = sub && el("small", {}, closed ? sub() : "");
  const f = btn([icon("down"), title, s], () => { const c = V.closed[key] = !b.hidden; b.hidden = c; f.setAttribute("aria-expanded", !c); if (s) s.textContent = c ? sub() : ""; saveView(); }, { className: "fold", aria: { expanded: !closed } });
  return el("section", { className: "card" }, el("div", { className: "top" }, f, tools), b);
}
function text(k, id, placeholder, rows, max) {
  const t = el("textarea", { id, placeholder, rows, maxLength: max, value: D[kindNow()][k], aria: { label: id }, spellcheck: true }); t.oninput = () => set(k, t.value); return t;
}
const about = t => t && el("button", { type: "button", className: "info", title: t, aria: { label: "What this does" }, onclick(e) { pop(e.currentTarget, el("p", {}, t)); } }, icon("info"));
const opt = (name, info, ...kids) => el("div", { className: "opt" }, el("span", { className: "name" }, name, about(info)), kids);
const off = (name, why) => el("div", { className: "opt off" }, el("span", { className: "name" }, name), "Not available", el("span", { className: "hint" }, why));
function seg(k, choices, redraw) {
  const d = D[kindNow()], s = el("div", { className: "seg", aria: { role: "group" } });
  for (const [v, label, none] of choices) { const b = btn(label, () => { const now = none && d[k] === v ? "" : v; set(k, now); [...s.children].forEach(x => x.setAttribute("aria-pressed", x === b && now === v)); if (redraw) draw(); }, { aria: { pressed: d[k] === v } }); s.append(b); }
  return s;
}
function slider(k, min, max, step, show, label) {
  const d = D[kindNow()], i = el("input", { type: "range", className: "ticks", min, max, step, value: d[k], aria: { label } }), v = el("output", { className: "val" }, show(+d[k]));
  i.oninput = () => { v.textContent = show(+i.value); set(k, +i.value); }; return [i, v];
}
function pickList(k, choices, label) { const s = el("select", { aria: { label } }, choices.map(([v, t]) => el("option", { value: v }, t))); s.value = D[kindNow()][k]; s.onchange = () => set(k, s.value); return s; }
const num = (k, placeholder, label) => { const i = el("input", { type: "text", inputMode: "numeric", className: "num", placeholder, value: D[kindNow()][k], maxLength: 9, aria: { label } }); i.oninput = () => { i.value = i.value.replace(/\D/g, ""); set(k, i.value); }; return i; };
const line = (k, placeholder) => { const i = el("input", { type: "text", placeholder, value: D[kindNow()][k], maxLength: 300, aria: { label: placeholder } }); i.oninput = () => set(k, i.value); return i; };
const versions = () => opt("Versions", "How many to make from the same page. Each one takes as long as the first.", seg("versions", [1, 2, 3, 4].map(n => [n, n])));
const seed = () => opt("Seed", "The same seed, page and computer give the same result again. Empty picks a new one each time.", num("seed", "Random", "Seed"));
const reset = () => ic("trash", "Reset these options", () => { const k = kindNow(), keepThese = ["model", "sample", "sample_title", "sample_from", "allowed", "singer", "singer_title", "singer_from", "idea", "score", "scored", "mode", "source", "end", "lyrics", "styles", "script", "tone", "sound", "prompt", "title", "workspace", "start"]; for (const o in DEFAULTS[k]) if (!keepThese.includes(o)) D[k][o] = DEFAULTS[k][o]; touched(); draw(); });
function clearBtn(k, what) { const b = ic("trash", `Clear ${what}`, () => { D[kindNow()][k] = ""; touched(); draw(); }); const f = () => b.disabled = !D[kindNow()][k]; f(); refreshers.push(f); return b; }
function saveBtn(k, name, title) { const b = ic("save", title, () => { const v = D[kindNow()][k]; keep(name, title, (k === "lyrics" && D[kindNow()].title) || v.replace(/\[[^\]]*\]/g, "").trim().split("\n")[0], v); }); const f = () => b.disabled = !D[kindNow()][k].trim(); f(); refreshers.push(f); return b; }
function ending() {
  const d = D[kindNow()], w = S.shelf.workspaces.map(x => x.title), t = el("input", { placeholder: "Title (optional)", value: d.title, maxLength: 120, aria: { label: "Title" } }); t.oninput = () => set("title", t.value);
  if (d.workspace && !w.includes(d.workspace)) d.workspace = "";
  const s = btn(d.workspace || "Add to playlist", () => chooser(s, { list: () => S.shelf.workspaces, empty: "No playlists yet. Make one to group songs, such as an album.", pick: x => { set("workspace", x.title); s.textContent = x.title; },
    extra: [action("plus", "New playlist", () => act(async () => { const x = await newList(); if (x) { set("workspace", x.title); s.textContent = x.title; } })), d.workspace && action("folder", "No playlist", () => { set("workspace", ""); s.textContent = "Add to playlist"; })].filter(Boolean) }), { className: "chip" });
  return el("section", { className: "card" }, el("div", { className: "line" }, icon("note"), t), el("div", { className: "line" }, icon("folder"), el("span", { className: "name" }, "Save to"), s));
}
const media = kinds => S.items.filter(i => !i.trashed && kinds.includes(i.kind)).flatMap(i => i.takes.map(t => ({ ref: `${i.id}/${t.n}`, title: i.title, text: `${i.takes.length > 1 ? `Version ${t.n}. ` : ""}${i.about}`, saved: i.created, i, t })));
const nameOf = ref => media(["song", "audio", "sound", "image"]).find(x => x.ref === ref)?.title;
const songPick = (k, blank) => { const b = btn(nameOf(D[kindNow()][k]) || blank, () => chooser(b, { list: () => media(["song", "audio"]), empty: "Make or add a song first.", pick: x => { set(k, x.ref); draw(); } }), { className: "chip" }); return b; };

/* ---------------------------------------------------------------- the pages */
const POOL = ["soul", "hip hop beat", "melodic afro house", "kids song", "country trap", "gospel choir", "slap bass", "nylon guitar", "808 bass", "dreamy synths", "brushed drums", "lo-fi", "boom bap", "disco funk", "string quartet", "banjo", "four on the floor", "bossa nova", "worn baritone", "soft falsetto", "stacked harmonies", "raspy vocal", "live band", "1960s production", "wistful", "uplifting", "late night", "epic", "romantic", "reggae groove", "honky tonk piano", "horn section", "ambient pads", "distorted guitar", "acoustic folk", "r&b", "house", "latin pop", "blues", "synthwave"];
let chips = []; const shuffle = () => { chips = [...POOL].sort(() => Math.random() - 0.5).slice(0, 9); }; shuffle();
const words = s => s.split(/[,;\n]/).map(x => x.trim()).filter(Boolean);
const addStyles = (...more) => { const have = words(D[kindNow()].styles), low = have.map(x => x.toLowerCase()); for (const m of more) if (!low.includes(m.toLowerCase())) { have.push(m); low.push(m.toLowerCase()); } set("styles", have.join(", ")); draw(); };
const FILL = [[/hip hop|trap|boom bap|rap/, ["808 bass", "crisp drums", "head-nod groove"]], [/soul|r&b|gospel/, ["warm keys", "deep bass", "stacked harmonies"]], [/country|folk|americana/, ["acoustic guitar", "brushed drums", "storytelling vocal"]], [/house|techno|disco|dance|edm/, ["four on the floor", "bright synths", "danceable"]], [/rock|metal|punk/, ["electric guitar", "live drums", "driving"]], [/jazz|bossa|swing/, ["upright bass", "piano", "brushed drums"]], [/reggae|dancehall|afro/, ["offbeat guitar", "deep bass", "hand percussion"]], [/latin/, ["congas", "nylon guitar", "danceable"]], [/lullaby|ambient|dream/, ["soft pads", "gentle", "slow"]]];
function complete() { const s = D[kindNow()].styles.toLowerCase(), hit = FILL.find(([r]) => r.test(s)) || [0, ["piano", "bass", "drums"]]; addStyles(...hit[1], ...(/tempo|slow|fast|bpm/.test(s + hit[1].join()) ? [] : ["mid tempo"])); }
function taste() { const n = {}; for (const i of S.items) if (i.starred && !i.trashed && i.kind === "song") for (const t of words(i.settings.styles || "")) { const k = t.toLowerCase(); n[k] = (n[k] || 0) + 1; } return Object.entries(n).sort((a, b) => b[1] - a[1]).slice(0, 3).map(x => x[0]); }

function lyricsCard() {
  const t = text("lyrics", "lyrics", "[Verse]\nWrite your words here, one line at a time\n\n[Chorus]\nPut each part's name in brackets\n\nLeave this empty for an instrumental", V.simple || kindNow() === "remake" ? 9 : 12, 8000);
  const map = el("div", { className: "map", aria: { role: "group", label: "Song structure" } });
  const drawMap = () => { const s = t.value, f = [...s.matchAll(/^[ \t]*\[([^\]\n]+)\][ \t]*$/gm)]; map.hidden = !f.length; map.replaceChildren(...f.map((m, i) => { const lines = s.slice(m.index + m[0].length, f[i + 1]?.index).split("\n").filter(x => x.trim()).length, k = m[1].toLowerCase(); const b = btn(m[1], () => { const at = m.index + m[0].length; t.focus(); t.setSelectionRange(at, at); t.scrollTop = (s.slice(0, m.index).split("\n").length - 1) * parseFloat(getComputedStyle(t).lineHeight); }, { title: `${m[1]}: ${lines} line${lines === 1 ? "" : "s"}`, className: /^(chorus|hook)/.test(k) ? "chorus" : /^verse/.test(k) ? "verse" : /^bridge/.test(k) ? "bridge" : "" }); b.style.flexGrow = lines + 1.5; return b; })); };
  drawMap(); refreshers.push(drawMap);
  const parts = el("div", { className: "chips" }, ["Intro", "Verse", "Prechorus", "Chorus", "Bridge", "Outro"].map(p => btn("+ " + p, () => { const at = t.selectionEnd, a = t.value.slice(0, at).trimEnd(), z = t.value.slice(at).trimStart(), h = (a ? a + "\n\n" : "") + `[${p}]\n`; t.value = h + (z ? "\n" + z : ""); t.focus(); t.setSelectionRange(h.length, h.length); set("lyrics", t.value); }, { className: "chip" })));
  return card("lyrics", "Lyrics", [
    ic("big", "Open a larger page", async () => { const b = el("textarea", { value: t.value, maxLength: 8000, aria: { label: "Lyrics" } }); b.oninput = () => { t.value = b.value; set("lyrics", b.value); }; const p = dialog(true, el("h2", {}, "Lyrics"), b, ends("Done", "")); b.focus(); await p; }),
    ic("shelf", "Saved lyrics", e => shelf(e.currentTarget, "lyrics", "Nothing saved yet. Use the bookmark to keep lyrics here.", x => { set("lyrics", x.text); draw(); })),
    saveBtn("lyrics", "lyrics", "Save these lyrics"), clearBtn("lyrics", "lyrics")], [t, map, parts]);
}
function stylesCard() {
  return card("styles", V.simple ? "Describe the sound" : "Styles", [
    ic("shelf", "Saved styles", e => shelf(e.currentTarget, "styles", "Nothing saved yet. Use the bookmark to keep a style here.", x => { set("styles", x.text); draw(); })),
    saveBtn("styles", "styles", "Save this style"), clearBtn("styles", "styles")],
  [text("styles", "styles", "Genre, mood, instruments, voice and tempo, with commas between them", 4, 1000),
    el("div", { className: "chips" }, ic("wand", "Fill in what's missing: instruments, groove and tempo that suit the genre", complete, { className: "chip ic" }), ic("again", "Show other ideas", () => { shuffle(); draw(); }, { className: "chip ic" }), chips.map(c => btn(c, () => addStyles(c), { className: "chip" })))]);
}
const PAGES = {
  song() {
    const d = D.song; if (V.simple) return [engines(), idea(), stylesCard(), lyricsCard(), singerCard(), ending()];
    const mine = taste(), fast = d.model === "ace", composer = d.model === "yue", classic = d.model === "song", most = fast ? 480 : 240; if (d.seconds > most) d.seconds = most;
    return [engines(),
      el("div", { className: "trio" },
        btn([icon("plus"), "Audio"], e => pop(e.currentTarget, el("p", {}, "Adds your own audio to the library, to clean, split, turn into MIDI, master, remake, borrow the sound of, or put under speech and video."), action("file", "Upload audio", () => upload("audio/*,.wav,.flac,.mp3,.aif,.aiff,.ogg,.m4a")), action("mic", "Record audio", record))),
        btn([icon("plus"), d.voice ? "Singer on" : "Singer"], e => shelf(e.currentTarget, "voices", "Describe a voice once, then use it on any song.", x => { set("voice", x.text); draw(); }, [el("p", {}, "A saved description, such as \"raspy low alto, laid back\". It guides the singer. It doesn't copy a real person's voice."), action("plus", "New voice", () => describe("voices", "voice", "New voice", "raspy low alto, laid back")), d.voice && action("trash", "Stop using this voice", () => { set("voice", ""); draw(); })].filter(Boolean))),
        btn([icon("plus"), "Inspo"], e => chooser(e.currentTarget, { list: () => media(["song"]).filter(x => x.t.n === x.i.takes[0].n && x.i.settings.styles), empty: "Your finished songs show up here. Pick one to borrow its styles.", pick: x => addStyles(...words(x.i.settings.styles)) }))),
      idea(), lyricsCard(), singerCard(), stylesCard(), composer && scoreCard(),
      card("more", "More options", [reset()], el("div", { className: "opts" },
        el("div", { className: "opt" }, line("exclude", "Exclude styles"), about("Takes these out of everything sent to the model, including Voice, Inspo and Personalize. The model has no way to be told to avoid a sound it adds by itself.")),
        d.voice && opt("Voice", "", btn(d.voice, () => { set("voice", ""); draw(); }, { className: "chip", title: "Click to stop using it" })),
        opt("Vocal gender", "Asks for a male or female singer. Click again to leave it open.", seg("gender", [["male", "Male", 1], ["female", "Female", 1]])),
        opt("Language", "Auto works it out from the words.", pickList("language", [["", "Auto"], ...Object.entries(S.languages)], "Language")),
        !classic && !(composer && d.score) && el("div", { className: "two" }, opt("BPM", composer ? "Asks for this tempo when the score is written. The score itself says what it became." : "The tempo to aim for. Auto lets the engine choose.", num("bpm", "Auto", "BPM")), opt("Key", "The key to aim for.", pickList("key", [["", "Auto"], ...S.keys.map(k => [k, k])], "Key"))),
        fast && opt("Sound like", "Borrows the sound and mood of one of your songs or recordings, not its tune. To keep the tune, use Remake.", songPick("reference", "Choose audio"), d.reference && ic("trash", "Stop borrowing its sound", () => { set("reference", ""); draw(); })),
        composer ? opt("Composing", "Melody and chords gives you the most to edit. Melody only leaves the backing free. No score is the least predictable, and leaves nothing to edit.", pickList("composing", [["full", "Melody and chords"], ["melody", "Melody only"], ["off", "No score"]], "Composing")) :
        opt("Duration", fast ? "Auto lets the engine choose a length that suits the words." : "Auto lets the song end when it's done, up to 4 minutes. Custom sets the longest it may be.", d.custom && slider("seconds", 30, most, 10, clock, "Longest duration"), seg("custom", [[true, "Custom"], [false, "Auto"]], true)),
        !composer && opt("Max mode", fast ? "Uses the larger, slower model: about six times as many steps, for more detail." : "Spends three times as many steps turning the song into audio. Slower, for cleaner sound.", seg("max_mode", [[false, "Off"], [true, "On"]])),
        opt("Weirdness", "Low plays it safe. High takes more chances, and more of them go wrong.", slider("weirdness", 0, 100, 5, v => v + "%", "Weirdness")),
        opt("Style influence", "How closely to follow your words and styles. Very high can sound harsh.", slider("influence", 0, 100, 5, v => v + "%", "Style influence")),
        opt("Variety", "Makes each version more different from the one before.", pickList("variety", [["off", "Off"], ["low", "Low"], ["normal", "Normal"], ["high", "High"]], "Variety")),
        opt("Personalize", "Adds the styles you use most in songs you marked as favorites.", seg("personalize", [[false, "Off"], [true, "On"]]), el("span", { className: "hint" }, mine.length ? "My taste: " + mine.join(", ") : "Mark some songs as favorites to build your taste.")),
        finishing(), versions(), seed()), () => [d.gender, d.custom && !composer && clock(d.seconds), d.finish && "Finish after", d.max_mode && "Max", d.exclude && "Exclusions"].filter(Boolean).join(", ")),
      ending()];
  },
  speech() {
    const d = D.speech;
    const mine = d.model === "voice";
    return [el("div", { className: "models" }, seg("model", [["speech", "Describe a voice"], ["voice", "Use a voice"]], true), el("p", {}, mine ? "Speaks your script in a voice from a recording: yours, one you saved, or one you described." : "Speaks in a voice made from your description. Like one? Choose Use this voice to keep it for other scripts.")),
      mine && voiceCard(),
      card("script", "Script", [ic("ear", "Write down a recording", transcribe), ic("file", "Open a text or subtitle file", () => { const i = el("input", { type: "file", accept: ".txt,.srt" }); i.onchange = async () => { if (i.files[0]) { set("script", (await i.files[0].text()).slice(0, 60000)); draw(); } }; i.click(); }), clearBtn("script", "script")],
        [text("script", "script", mine ? "Write or paste your speech. Subtitles in SRT format are spoken at their own times." : "Write or paste your speech, in English", 9, 60000), helpBusy() && S.assist.task === "transcribe" && helpLine(),
          mine && el("div", { className: "chips" }, ["Hmm...", "Ah...", "Uh...", "Hehe", "Haha", "Aww...", "Oh?", "Whew..."].map(w => btn(w, () => { const t = $("script"), i = t.selectionStart; t.setRangeText((/\S$/.test(t.value.slice(0, i)) ? " " : "") + w + " ", i, t.selectionEnd, "end"); t.focus(); set("script", t.value); }, { className: "chip", title: "Adds this where the cursor is" })))]),
      mine && moodCard(),
      !mine && card("tone", "Tone", [clearBtn("tone", "tone")], [text("tone", "tone", "Describe the delivery: warm, slow, whispered, excited, in a large hall", 4, 600), el("div", { className: "chips" }, VOICES.map(([n, tone, gender]) => btn(n, () => { Object.assign(d, { tone, gender }); touched(); draw(); }, { className: "chip" })))]),
      !V.simple && card("speech-more", "Advanced", [reset()], el("div", { className: "opts" },
        !mine && opt("Vocal gender", "Click again to let it choose.", seg("gender", [["male", "Male", 1], ["female", "Female", 1]])),
        opt("Background music", "Plays one of your songs quietly under the voice.", seg("background", [[false, "Off"], [true, "On"]], true)),
        d.background && opt("Song", "", songPick("music", "Choose a song")), d.background && opt("Music level", "", slider("music_level", 0, 100, 5, v => v + "%", "Music level")),
        opt("Variety", "Low is steady and even. High is more expressive.", pickList("variety", [["low", "Low"], ["normal", "Normal"], ["high", "High"]], "Variety")), versions(), seed())),
      ending()];
  },
  sound() {
    return [card("sound", "Sound", [clearBtn("sound", "sound")], text("sound", "sound", "Describe the sound: a vinyl crackle, a deep 808 hit, rain on a tin roof", 5, 800)),
      card("sound-more", "Advanced options", [reset()], el("div", { className: "opts" },
        opt("Type", "One-shot is a single hit, trimmed to start right away. Loop repeats without a gap.", seg("type", [["one-shot", "One-shot"], ["loop", "Loop"]], true)),
        el("div", { className: "two" }, opt("BPM", "Loops are cut to whole bars at this tempo. The model is asked for the tempo but may drift.", num("bpm", "Auto", "BPM")), opt("Key", "A request, not a guarantee.", pickList("key", [["", "Any"], ...S.keys.map(k => [k, k])], "Key"))),
        opt("Length", "", slider("seconds", 0, 29, 1, v => v ? v + " s" : "Auto", "Length")),
        el("div", { className: "opt" }, line("exclude", "Exclude sounds"), about("The model is told to steer away from these.")),
        opt("Prompt influence", "How closely to follow your description.", slider("influence", 0, 100, 5, v => v + "%", "Prompt influence")), versions(), seed())),
      ending()];
  },
  image() { return [picture(false), card("image-more", "More options", [reset()], el("div", { className: "opts" }, opt("Aspect ratio", "", pickList("aspect", [["1:1", "1:1 square, cover art"], ["4:5", "4:5 portrait"], ["9:16", "9:16 phone"], ["16:9", "16:9 wide"]], "Aspect ratio")), versions(), seed())), ending()]; },
  video() {
    const d = D.video;
    return [el("div", { className: "trio" }, btn([icon("plus"), d.music ? "Audio on" : "Audio"], e => chooser(e.currentTarget, { list: () => media(["song", "audio", "sound"]), empty: "Make or add a song first, then use it as the soundtrack.", pick: x => { set("music", x.ref); draw(); }, extra: d.music ? [action("trash", "Remove the soundtrack", () => { set("music", ""); draw(); })] : [] })), character()),
      picture(true), card("video-more", "More options", [reset()], el("div", { className: "opts" },
        off("Lip sync", "The video model can't match a mouth to singing."),
        opt("Clip length", "The model films 5 seconds at a time. Longer clips continue from the last frame, and can drift.", slider("seconds", 2, 15, 1, v => v + " s", "Clip length")),
        opt("Resolution", "720p takes about three times as long as 480p.", pickList("resolution", [["480p", "480p"], ["720p", "720p"]], "Resolution")),
        opt("Aspect ratio", "", pickList("aspect", [["9:16", "9:16 phone"], ["16:9", "16:9 wide"], ["1:1", "1:1 square"]], "Aspect ratio")),
        d.music && opt("Soundtrack", "", btn(nameOf(d.music) || "Deleted song", () => { set("music", ""); draw(); }, { className: "chip", title: "Click to remove" })), d.music && opt("Start the song at (seconds)", "", num("music_from", "0", "Start the song at")),
        el("div", { className: "opt" }, line("exclude", "Exclude"), about("The model is told to steer away from these.")), versions(), seed())), ending()];
  },
};
/* ---- voices */
const VOICES = [["Warm storyteller", "warm, low and unhurried, like reading a bedtime story", "male"], ["Kind older woman", "soft, slightly raspy and gentle, a little slow", "female"], ["Radio host", "bright, confident and energetic, at a fast pace", "male"], ["Calm guide", "very calm, quiet and slow", "female"], ["Movie trailer", "very deep, dramatic and slow", "male"], ["Best friend", "cheerful, expressive and quick", "female"]];
const MOODS = { night: ["Good night", 35, 35, 85], morning: ["Good morning", 60, 50, 100], comfort: ["Comfort", 45, 30, 80], party: ["Celebration", 90, 40, 110], chat: ["Just chatting", 55, 50, 100], plain: ["Plain", 50, 50, 100] };
const isVoice = x => x.i.settings.voice || x.i.engine === "speech";
function useVoice(s, t) { V.page = "create"; Object.assign(D.speech, { model: "voice", sample: `${s.id}/${t.n}`, sample_title: s.title.slice(0, 120), sample_from: "", allowed: false }); V.tab = "Speech"; saveView(); touched(); draw(); $("panel").scrollTop = 0; }
/* whose voice sings: a recording, in every kind of song and remake */
function singerCard() {
  if (!S.can_sing) return false;
  const d = D[kindNow()], all = () => media(["audio", "speech"]), x = d.singer && all().find(v => v.ref === d.singer), only = kindNow() === "remake" && d.mode === "voice", e = S.setup.engines.sing; if (d.singer && !x) d.singer = d.singer_title = "";
  const use = (i, t) => { Object.assign(d, { singer: `${i.id}/${t.n}`, singer_title: i.title.slice(0, 120), singer_from: "", allowed: false }); touched(); draw(); }, own = f => async () => { const i = await f(); if (i) use(i, i.takes[0]); }, sure = x && isVoice(x), ok = el("input", { type: "checkbox", checked: d.allowed }); ok.onchange = () => { set("allowed", ok.checked); note(""); };
  const pick = btn(x ? x.title : only ? "Choose a voice" : "The engine's own singer", a => chooser(a.currentTarget, { list: () => all().sort((a, b) => !!isVoice(b) - !!isVoice(a)), empty: "Record or upload 10 to 30 seconds of one person singing or talking, with no music.", find: "Find a voice", pick: v => use(v.i, v.t), extra: [action("mic", "Record a voice", own(record)), action("file", "Upload a voice", own(() => upload("audio/*,.wav,.flac,.mp3,.m4a,.ogg"))), x && action("trash", only ? "Choose no voice" : "Use the engine's own singer", () => { d.singer = d.singer_title = ""; touched(); draw(); })].filter(Boolean) }), { className: "chip" });
  const save = btn([icon("save"), "Save this voice"], async () => { if (!d.allowed) return note("Tick the box first: it's your voice, or you have permission.", true); const name = await askName("Name this voice", x.title); if (!name) return; try { const i = await api("voices", "POST", { source: d.singer, start: +d.singer_from || 0, name, allowed: true }); await poll(); use(i, i.takes[0]); note(`Saved ${i.title}.`); } catch (e) { note(e.message, true); } }, { className: "chip" });
  return card("singer", "Custom voice", [], [el("div", { className: "opts flat" }, opt("Voice", "Sings the song in a voice from a recording: yours, one you saved, or speech you made from a description. Singing without music works best.", x && ic("play", "Play this voice", () => same(x.i, x.t) ? toggle() : play(x.i, x.t)), pick),
    x && opt("Voice strength", "50% is the natural setting. Higher pushes harder to sound like the voice, and can sound rough. Lower keeps some of the first singer.", slider("singer_strength", 0, 100, 5, v => v + "%", "Voice strength")),
    x && opt("Octave", "Use this when a deep voice sings a high song, or the other way around. The music doesn't change.", pickList("singer_octave", [[0, "As in the song"], [-1, "One lower"], [1, "One higher"]], "Octave")),
    x && !sure && opt("Start the sample at (seconds)", "Up to 30 seconds are used, from here.", num("singer_from", "0", "Start the sample at"))),
    x && !sure && el("label", { className: "check sure" }, ok, el("span", {}, "This is my voice, or I have this person's permission to copy it")), x && !sure && el("div", { className: "chips" }, save),
    x && !only && el("p", { className: "why after" }, "The song is made first. Then its lead voice is sung again in this voice and added as another version, so you keep both."),
    x && !only && !e.installed && el("div", { className: "helping" }, el("p", { className: "msg" }, e.status === "installing" || e.status === "waiting" ? "Custom singing voices are being installed." : `Custom singing voices need one more install, about ${gbs(e.left || 4e9)}.`), e.status !== "installing" && e.status !== "waiting" && btn("Install", () => install("sing"), { className: "chip" }))]);
}
function voiceCard() {
  const d = D.speech, all = () => media(["audio", "speech"]), x = d.sample && all().find(v => v.ref === d.sample); if (d.sample && !x) d.sample = "";
  const own = f => async () => { const i = await f(); if (i) useVoice(i, i.takes[0]); }, sure = x && isVoice(x), ok = el("input", { type: "checkbox", checked: d.allowed }); ok.onchange = () => { set("allowed", ok.checked); note(""); };
  const pick = btn(x ? x.title : "Built-in voice", e => chooser(e.currentTarget, { list: () => all().sort((a, b) => !!isVoice(b) - !!isVoice(a)), empty: "Record or upload 10 to 30 seconds of one person talking clearly, with no music.", find: "Find a voice", pick: v => useVoice(v.i, v.t), extra: [action("mic", "Record a voice", own(record)), action("file", "Upload a voice", own(() => upload("audio/*,.wav,.flac,.mp3,.m4a,.ogg"))), x && action("trash", "Use the built-in voice", () => { d.sample = d.sample_title = ""; touched(); draw(); })].filter(Boolean) }), { className: "chip" });
  const save = btn([icon("save"), "Save this voice"], async () => { if (!d.allowed) return note("Tick the box first: it's your voice, or you have permission.", true); const name = await askName("Name this voice", x.title); if (!name) return; try { const i = await api("voices", "POST", { source: d.sample, start: +d.sample_from || 0, name, allowed: true }); await poll(); useVoice(i, i.takes[0]); note(`Saved ${i.title}.`); } catch (e) { note(e.message, true); } }, { className: "chip" });
  return card("voice", "Voice", [], [el("div", { className: "opts flat" }, opt("Voice", "Choose a recording, a voice you saved, or speech made from a description.", x && ic("play", "Play this voice", () => same(x.i, x.t) ? toggle() : play(x.i, x.t)), pick),
    x && !sure && opt("Start the sample at (seconds)", "Up to 30 seconds are used, from here.", num("sample_from", "0", "Start the sample at"))),
    x && !sure && el("label", { className: "check sure" }, ok, el("span", {}, "This is my voice, or I have this person's permission to copy it")), x && !sure && el("div", { className: "chips" }, save)]);
}
function moodCard() {
  const d = D.speech, keys = ["feeling", "hold", "speed"], now = Object.keys(MOODS).find(k => keys.every((x, i) => d[x] === MOODS[k][i + 1])), pc = v => v + "%";
  return card("mood", "Mood", [], [el("div", { className: "chips wrap" }, Object.entries(MOODS).map(([k, m]) => btn(m[0], () => { keys.forEach((x, i) => d[x] = m[i + 1]); touched(); draw(); }, { className: "chip", aria: { pressed: now === k } }))),
    el("div", { className: "opts flat" }, !V.simple && [opt("Feeling", "Low is flat and steady. High is dramatic, and goes wrong more often.", slider("feeling", 0, 100, 5, pc, "Feeling")), opt("Keep to the sample", "High follows the rhythm of the recording. Low is looser and calmer.", slider("hold", 0, 100, 5, pc, "Keep to the sample")), opt("Speed", "", slider("speed", 60, 150, 5, pc, "Speed"))],
      opt("Language", "The voice can speak a language the person doesn't, often with an accent.", pickList("language", Object.entries(S.spoken || { en: "English" }), "Language")))]);
}
function transcribe(e) {
  if (!S.setup.engines.voice.installed) return note("Install the Voices engine first: choose Use a voice.", true); if (helpBusy()) return note("It's still working on the last one.", true);
  chooser(e.currentTarget, { list: () => media(["audio", "speech", "song"]), empty: "Record or upload some speech first.", extra: [action("mic", "Record", record), action("file", "Upload audio", () => upload("audio/*,.wav,.flac,.mp3,.m4a,.ogg"))], pick: async x => {
    const how = await dialog(false, el("h2", {}, "Write this down?"), el("p", {}, `What's said in "${x.title}" replaces what's in Script now. Check it after: it can mishear words.`), el("div", { className: "end" }, el("button", { value: "" }, "Cancel"), el("button", { value: "timed" }, "As subtitles"), el("button", { value: "script", className: "main" }, "Words only")));
    if (how) help({ task: "transcribe", source: x.ref }, r => { D.speech.script = r[how] || r.script; touched(); });
  } });
}

/* ---- engines, ideas, scores and remakes */
const MODELS = { ace: ["Fast", "The quickest. Aims for a tempo and key, borrows the sound of your audio, and makes up to 8 minutes."], yue: ["Composer", "Writes a score first. Edit it, keep it as MIDI, or play the same tune again in another style."], song: ["Classic", "Follows your lyrics and style tags, up to 4 minutes."] };
const engines = () => el("div", { className: "models" }, seg("model", Object.entries(MODELS).map(([k, [n]]) => [k, n]), true), el("p", {}, MODELS[D.song.model][1]));
const finishing = () => opt("Finish after", "Every version is cleaned up, split into stems, turned into MIDI and mastered as soon as it's made. This adds several minutes.", seg("finish", [[false, "Off"], [true, "On"]]));
let helping = null;                                     // what to do with the writing help that's on its way
async function help(body, use) { try { const a = await api("assist", "POST", body); helping = { id: a.id, use }; S.assist = a; draw(); await poll(); } catch (e) { tell("That didn't work", e.message); } }
const helpBusy = () => busyNow(S.assist);
function helpLine() { const p = el("div", { className: "prog" }, el("p", { className: "sub" }), el("div", { className: "pbar" }, el("i"))); p.dataset.id = S.assist.id; p.dataset.n = 0; return el("div", { className: "helping" }, p, btn("Stop", () => act(() => api("assist/stop", "POST")), { className: "chip" })); }
function helped() {
  if (!helping || S.assist?.id !== helping.id || helpBusy()) return; const h = helping; helping = null;
  if (S.assist.status === "done") h.use(S.assist.text); else if (S.assist.status === "failed") tell("That didn't work", S.assist.message); draw();
}
const canHelp = () => S.setup.engines.ace.installed;
function idea() {
  const d = D.song, t = el("textarea", { id: "idea", rows: 2, maxLength: 1000, value: d.idea, placeholder: "A slow soul song about driving home at night", aria: { label: "Your idea" } }), go = btn([icon("wand"), "Write it for me"], async () => {
    if ((d.lyrics.trim() || d.styles.trim()) && !await ask("Replace the lyrics and styles?", "What's on the page now will be replaced by what's written for your idea.", "Replace")) return;
    help({ task: "write", idea: d.idea, language: V.simple ? "" : d.language }, x => { Object.assign(d, { lyrics: x.lyrics, styles: x.styles.replace(/\s*\n+\s*/g, " ").slice(0, 1000) }); if (!V.simple) { d.bpm = x.bpm >= 40 && x.bpm <= 220 ? String(x.bpm) : ""; d.key = S.keys.includes(x.key) ? x.key : ""; } touched(); });
  }, { className: "chip" });
  const f = () => go.disabled = !d.idea.trim() || helpBusy() || !canHelp(); t.oninput = () => set("idea", t.value); f(); refreshers.push(f);
  return card("idea", "Start from an idea", [], [t, el("div", { className: "chips" }, go), !canHelp() && el("p", { className: "why" }, "Writing help comes with the Fast engine."), helpBusy() && S.assist.task === "write" && helpLine()]);
}

let sheet = null, sheetTimer, sheetAsk = 0;             // the score on the page, as the program reads it
async function readScore(body = {}) {
  const d = D.song, mine = ++sheetAsk; if (!d.score.trim()) { sheet = null; return; }
  try { const x = await api("score", "POST", { text: d.score, before: d.scored, ...body }); if (mine !== sheetAsk) return; sheet = { ...x, for: x.text }; if (body.do) { d.score = x.text; touched(); draw(); } }
  catch (e) { if (mine !== sheetAsk) return; if (body.do) return tell("That didn't work", e.message); sheet = { for: d.score, wrong: e.message }; }
}
function scoreCard() {
  const d = D.song, t = el("textarea", { id: "score", className: "abc", rows: 8, maxLength: 60000, value: d.score, spellcheck: false, placeholder: "The Composer writes a score by itself. To edit one, choose Edit score on a finished Composer song.", aria: { label: "Score" } });
  const roll = el("canvas", { className: "roll", aria: { role: "img", label: "The melody, with its chords above" } }), says = el("p", { className: "why", aria: { role: "status" } }), tools = el("div", { className: "chips wrap" });
  const show = () => {
    const x = sheet; roll.parentNode.hidden = !x?.notes; tools.hidden = !x?.notes; says.className = x?.wrong ? "msg" : "why";
    says.textContent = !d.score.trim() ? "" : !x ? "Reading the score" : x.wrong ? "The Composer can't play this yet. " + x.wrong + "." : `${x.key}, ${x.bpm} BPM, about ${clock(x.seconds)}. ` + (!d.scored ? "" : x.changed.length ? "The tune is different from the one you started with." : "The tune is the same as the one you started with.");
    if (!x?.notes) return;
    const names = [...new Set(x.chords.map(c => c[1]))];
    tools.replaceChildren(...names.map(c => btn(c, async () => { const n = await askName(`Play another chord instead of ${c}`, c, "Change it"); if (n && n !== c) readScore({ do: "chord", old: c, new: n }); }, { className: "chip", title: `Change every ${c}` })),
      btn("Change tempo", async () => { const n = await askName("New tempo, in beats per minute", String(x.bpm), "Change it"); if (n) readScore({ do: "tempo", bpm: parseInt(n) || 0 }); }, { className: "chip" }),
      names.length ? btn("Remove chords", () => readScore({ do: "melody" }), { className: "chip", title: "Keeps the tune and leaves the backing free" }) : "", x.notes.some(n => n[3] === "Vocal") ? btn("Make it instrumental", () => readScore({ do: "instrumental" }), { className: "chip", title: "Gives the sung tune to an instrument" }) : "");
    const w = Math.max(roll.parentNode.clientWidth, x.beats * 9), h = 120, k = devicePixelRatio || 1, g = roll.getContext("2d"); roll.style.width = w + "px"; roll.width = Math.min(16000, w * k); roll.height = h * k; g.setTransform(roll.width / w, 0, 0, k, 0, 0);
    const low = Math.min(...x.notes.map(n => n[1])), high = Math.max(...x.notes.map(n => n[1])), X = b => b / x.beats * w, step = Math.min(8, (h - 30) / (high - low + 1));
    g.fillStyle = "#38383d"; for (const b of x.bars) g.fillRect(X(b), 20, 1, h - 20); for (const n of x.notes) { g.fillStyle = n[3] === "Vocal" ? "#ff914d" : "#f0eef2"; g.fillRect(X(n[0]), h - 6 - (n[1] - low + 1) * step, Math.max(2, X(n[2]) - 1), Math.max(2, step - 1)); }
    g.fillStyle = "#aeabb3"; g.font = "600 12px Archivo, sans-serif"; let last = -99; for (const [b, c] of x.chords) if (X(b) > last) { g.fillText(c, X(b) + 2, 13); last = X(b) + g.measureText(c).width + 6; }
  };
  const read = async () => { await readScore(); if (t.isConnected) show(); };
  t.oninput = () => { set("score", t.value); sheet = null; show(); clearTimeout(sheetTimer); sheetTimer = setTimeout(read, 500); };
  requestAnimationFrame(() => { if (!t.isConnected) return; show(); if (d.score.trim() && sheet?.for !== d.score) { sheet = null; read(); } });
  const drop = ic("trash", "Clear the score", () => { d.scored = ""; sheet = null; set("score", ""); draw(); }); drop.disabled = !d.score;
  return card("score", "Score", [about("Notes and chords as text, called ABC notation. Orange is the sung tune, white is an instrument. The performance follows the score closely, but not always note for note."), drop], [el("div", { className: "rollbox", hidden: true }, roll), says, tools, t]);
}

const MODES = { cover: ["New style", "Same song, played another way. Change the styles, the words, or both."], section: ["Redo a part", "Drag over the part to make again. The rest stays as it is. In the lyrics, keep the whole song and change only that part's words."], extend: ["Make it longer", "Carries the song on past its end, or adds an opening."], add: ["Add an instrument", "Plays one new part that fits your audio."], band: ["Add a band", "Builds a backing around a voice, a guitar or any single part."], voice: ["Change the voice", "Keeps the song as it is, and changes only who sings it. It's added to the song as a new version."] };
const sourceOf = ref => media(["song", "audio", "sound"]).find(x => x.ref === ref);
function takeSource(ref) { const x = sourceOf(ref), d = D.remake, was = x?.i.settings || {}; d.source = ref; d.start = 0; d.end = x ? Math.min(10, x.t.seconds) : 0; if ("lyrics" in was) Object.assign(d, { lyrics: was.lyrics, styles: was.styles, gender: was.gender || "", language: was.language || "" }); if (x) d.title = ""; touched(); }
function goRemake(s, t) { takeSource(`${s.id}/${t.n}`); V.page = "create"; V.tab = "Remake"; saveView(); draw(); $("panel").scrollTop = 0; }
function region(x) {
  const d = D.remake, c = el("canvas", { className: "region", aria: { label: "The part to make again. Set it below, or drag here." } }), L = x.t.seconds, two = v => Math.round(Math.max(0, Math.min(L, v)) * 10) / 10;
  const box = k => { const i = el("input", { type: "number", className: "num", min: 0, max: Math.ceil(L), step: 0.1, value: d[k], aria: { label: k === "start" ? "From, in seconds" : "To, in seconds" } }); i.oninput = () => { set(k, two(+i.value || 0)); paint(); }; return i; }, from = box("start"), to = box("end");
  const paint = () => { const w = c.clientWidth, h = c.clientHeight; if (!w) return; wave(c, x.t.peaks, 0, "", "#77747d"); const g = c.getContext("2d"), a = d.start / L * w, b = d.end / L * w; g.fillStyle = "rgb(255 145 77/.28)"; g.fillRect(a, 0, Math.max(2, b - a), h); g.fillStyle = "#ff914d"; g.fillRect(a, 0, 2, h); g.fillRect(b - 2, 0, 2, h); };
  let at = null; const here = e => two((e.clientX - c.getBoundingClientRect().left) / c.clientWidth * L), move = e => { if (at == null) return; const v = here(e); d.start = Math.min(at, v); d.end = Math.max(at, v); from.value = d.start; to.value = d.end; paint(); };
  c.onpointerdown = e => { c.setPointerCapture(e.pointerId); at = here(e); }; c.onpointermove = move; c.onpointerup = e => { move(e); at = null; touched(); }; requestAnimationFrame(paint); refreshers.push(paint);
  return el("div", {}, c, el("div", { className: "two" }, opt("From (s)", "", from), opt("To (s)", "", to)), el("div", { className: "chips" }, btn([icon("play"), "Hear this part"], () => { play(x.i, x.t, d.start / L); until = d.end; }, { className: "chip" })));
}
PAGES.remake = () => {
  const d = D.remake, x = sourceOf(d.source); if (d.mode === "voice" && !S.can_sing) d.mode = "cover"; if (d.source && !x) d.source = "";
  const own = f => async () => { const i = await f(); if (i) { takeSource(i.id + "/1"); draw(); } };
  const pick = btn(x ? "Change" : "Choose a song", e => chooser(e.currentTarget, { list: () => media(["song", "audio", "sound"]), empty: "Nothing in your library yet. Upload a song to start.", pick: v => { takeSource(v.ref); draw(); }, extra: [action("file", "Upload audio", own(() => upload("audio/*,.wav,.flac,.mp3,.aif,.aiff,.ogg,.m4a"))), action("mic", "Record audio", own(record))] }), { className: "chip" });
  const from = el("section", { className: "card from" }, el("div", { className: "line" }, icon("note"), el("span", { className: "name" }, x ? x.title : "Start with a song or recording", x && el("small", {}, `Version ${x.t.n}, ${clock(x.t.seconds)}`)), x && ic("play", "Play the original", () => same(x.i, x.t) ? toggle() : play(x.i, x.t)), pick),
    !x && el("p", { className: "why" }, "Use your own music, or music you have permission to change."));
  if (!x) return [from];
  const modes = () => el("div", { className: "modes", aria: { role: "group", label: "How to remake it" } }, Object.entries(MODES).filter(([k]) => k !== "voice" || S.can_sing).map(([k, [n]]) => btn(n, () => { set("mode", k); draw(); }, { aria: { pressed: d.mode === k } })), el("p", {}, MODES[d.mode][1]));
  if (d.mode === "voice") return [from, modes(), singerCard()];
  const sing = d.mode !== "add" || /vocals/.test(d.instrument), tuned = ["cover", "section", "extend"].includes(d.mode);
  const listen = el("div", { className: "chips" }, btn([icon("ear"), "Write down its words and style"], async () => {
    if ((d.lyrics.trim() || d.styles.trim()) && !await ask("Replace the lyrics and styles?", "They'll be replaced by what the engine hears in the original. Check them after: it can mishear words.", "Replace")) return;
    help({ task: "listen", source: d.source }, r => { d.lyrics = r.lyrics; d.styles = r.styles.replace(/\s*\n+\s*/g, " ").slice(0, 480); d.language = r.language in S.languages ? r.language : ""; touched(); });
  }, { className: "chip", disabled: helpBusy() || !canHelp() }));
  return [from,
    modes(),
    d.mode === "section" && region(x),
    el("div", { className: "opts flat" },
      d.mode === "cover" && opt("Keep the original", "High stays close to the original's tune and rhythm. Low keeps only a hint of it.", slider("closeness", 0, 100, 5, v => v + "%", "Keep the original")),
      d.mode === "section" && opt("How different", "Low is a light touch-up. High makes something new there.", slider("change", 0, 100, 5, v => v + "%", "How different")),
      d.mode === "extend" && opt("Add music", "", seg("where", [["end", "After the end"], ["start", "Before the start"]])), d.mode === "extend" && opt("How much longer", "", slider("longer", 5, 120, 5, clock, "How much longer")),
      d.mode === "add" && opt("Instrument", "", (() => { const p = pickList("instrument", Object.entries(S.instruments), "Instrument"), c = p.onchange; p.onchange = () => { c(); draw(); }; return p; })()),
      d.mode === "band" && el("div", { className: "opt" }, el("div", { className: "chips wrap" }, Object.entries(S.instruments).map(([k, n]) => btn(n, () => { set("band", d.band.includes(k) ? d.band.filter(b => b !== k) : [...d.band, k]); draw(); }, { className: "chip", aria: { pressed: d.band.includes(k) } })))),
      !tuned && opt("Result", "New part only gives you a separate track to mix yourself.", seg("mix", [[true, "Mixed together"], [false, "New part only"]]))),
    stylesCard(), listen, helpBusy() && S.assist.task === "listen" && helpLine(), sing && lyricsCard(), singerCard(),
    card("remake-more", "More options", [reset()], el("div", { className: "opts" }, el("div", { className: "opt" }, line("exclude", "Exclude styles"), about("Takes these words out of your styles.")),
      sing && opt("Vocal gender", "Click again to leave it open.", seg("gender", [["male", "Male", 1], ["female", "Female", 1]])), sing && opt("Language", "Auto works it out from the words.", pickList("language", [["", "Auto"], ...Object.entries(S.languages)], "Language")),
      tuned && opt("Max mode", "Uses the larger, slower model: about six times as many steps, for more detail.", seg("max_mode", [[false, "Off"], [true, "On"]])), finishing(), versions(), seed())), ending()];
};
const LOOKS = [["Film", "35mm film, soft grain, natural light"], ["Neon night", "night city, neon reflections, shallow depth of field"], ["Oil painting", "thick oil paint, visible brush strokes"], ["Studio portrait", "studio lighting, plain backdrop, sharp focus"], ["Vintage poster", "1970s screen print, limited colors, paper texture"], ["Black and white", "high contrast black and white photography"], ["Anime", "hand-drawn animation, clean lines, vivid colors"], ["Dreamlike", "surreal, soft haze, floating light"]];
const character = () => btn([icon("plus"), D[kindNow()].character ? "Character on" : "Character"], e => { const k = kindNow(); shelf(e.currentTarget, "characters", "Describe someone once, then put them in any picture.", x => { D[k].character = x.text; touched(); draw(); }, [el("p", {}, "A saved description. The model follows it, but faces can change between pictures."), action("plus", "New character", () => describe("characters", "character", "New character", "a singer in her 40s with silver braids and a red velvet jacket")), D[k].character && action("trash", "Stop using this character", () => { D[k].character = ""; touched(); draw(); })].filter(Boolean)); });
function picture(video) {
  const d = D[kindNow()], start = d.start && media(["image"]).find(x => x.ref === d.start); if (d.start && !start) d.start = "";
  const style = btn(d.look ? "Style: " + (LOOKS.find(l => l[1] === d.look)?.[0] || "yours") : "Style guide", () => chooser(style, { list: () => LOOKS.map(([title, text]) => ({ title, text })), pick: x => { set("look", x.text); draw(); }, extra: d.look ? [action("trash", "No style", () => { set("look", ""); draw(); })] : [], empty: "" }), { className: "chip" });
  return card("prompt", video ? "Scene" : "Picture", [clearBtn("prompt", "description")], [
    video && el("div", { className: "frames" }, btn([start ? el("img", { src: url(start.i, start.t), alt: "" }) : icon("pic"), start ? "Start frame set" : "Start frame"], e => chooser(e.currentTarget, { list: () => media(["image"]), empty: "Make or upload a picture first.", pick: x => { set("start", x.ref); draw(); }, extra: [action("file", "Upload a picture", async () => { const i = await upload("image/png,image/jpeg,image/webp"); if (i) { D.video.start = i.id + "/1"; touched(); draw(); } }), start && action("trash", "Remove it", () => { set("start", ""); draw(); })].filter(Boolean) }), { className: "frame" }),
      btn([icon("pic"), "End frame"], null, { className: "frame", disabled: true }), btn([icon("pic"), "References"], null, { className: "frame", disabled: true })),
    video && el("p", { className: "why" }, "End frame and references aren't available: this video model only takes a start frame."),
    text("prompt", "prompt", video ? "Slow push-in on a singer under one spotlight, dust drifting in the beam" : "Describe the cover, poster or picture you want", 5, 2000),
    el("div", { className: "chips" }, style, !video && (() => { const c = character(); c.className = "chip"; c.replaceChildren(d.character ? "Character on" : "Character"); return c; })())]);
}
async function describe(shelfName, field, title, example) {
  const n = el("input", { className: "field", placeholder: "Name", maxLength: 60, required: true, aria: { label: "Name" } }), t = el("textarea", { className: "field", rows: 4, placeholder: example, maxLength: 300, required: true, aria: { label: "Description" } }), k = kindNow();
  if (await dialog(false, el("h2", {}, title), n, t, el("div", { className: "end" }, btn("Cancel", () => $("dialog").close("")), el("button", { value: "ok", className: "main" }, "Save and use"))) !== "ok") return;
  await act(() => api("shelf/" + shelfName, "POST", { title: n.value.trim(), text: t.value.trim() })); D[k][field] = t.value.trim(); touched(); draw();
}

/* ---------------------------------------------------------------- your own audio and pictures */
async function send(file, name) { note(`Adding ${name}`); try { const i = await api(`import?name=${encodeURIComponent(name)}&workspace=${encodeURIComponent(D[kindNow()].workspace)}`, "POST", file, true); note(`Added ${i.title} to your library.`); await poll(); return i; } catch (e) { note(e.message, true); } }
function upload(accept) { return new Promise(res => { const i = el("input", { type: "file", accept }); i.onchange = async () => res(i.files[0] ? await send(i.files[0], i.files[0].name) : null); i.oncancel = () => res(null); i.click(); }); }
async function record() {
  let stream; try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } }); } catch { return tell("No microphone", "Connect a microphone and allow this program to use it, then try again."); }
  const rec = new MediaRecorder(stream), got = [], t0 = Date.now(), time = el("p", {}, "0:00"); rec.ondataavailable = e => got.push(e.data); const tick = setInterval(() => time.textContent = clock((Date.now() - t0) / 1000), 250);
  const done = new Promise(r => rec.onstop = r); rec.start();
  const ok = await dialog(false, el("h2", {}, "Recording"), time, ends("Stop and keep", "Throw away")); clearInterval(tick); rec.stop(); await done; stream.getTracks().forEach(t => t.stop());
  if (ok === "ok") return send(new Blob(got), `Recording ${new Date().toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }).replace(/[:/]/g, ".")}.${/ogg/.test(rec.mimeType) ? "ogg" : /mp4/.test(rec.mimeType) ? "m4a" : "webm"}`);
}

/* ---------------------------------------------------------------- top bar, setup, create */
let S = { items: [], shelf: { lyrics: [], styles: [], voices: [], characters: [], workspaces: [], albums: [] }, keys: [], setup: null };
const note = (t, bad) => { $("note").textContent = t; $("note").className = bad ? "bad" : ""; };
function drawBar() {
  const e = S.setup?.engines, two = (a, b, on, fn) => el("div", { className: "seg", aria: { role: "group" } }, [a, b].map((t, i) => btn(t, () => { fn(!i); saveView(); draw(); }, { aria: { pressed: on === !i } })));
  const model = btn([el("span", { className: "dot " + (S.now ? "busy" : e?.[engineNow()].installed ? "on" : "") }), "Engine", icon("down")], () => pop(model, el("p", {}, "Each kind has its own engine. They run on this computer."), ...Object.entries(S.setup.engines).filter(([k]) => k !== "sing" || S.can_sing).map(([key, x]) => el("div", { className: "entry" }, el("button", { type: "button", className: "pick", onclick() { shut(); if (key === "image" || key === "video") { V.visual = key; V.tab = "Visuals"; } else if (key === "sing") { V.tab = "Remake"; D.remake.mode = "voice"; touched(); } else if (MODELS[key]) { V.tab = "Songs"; D.song.model = key; touched(); } else { V.tab = key === "sound" ? "Sounds" : "Speech"; if (key !== "sound") { D.speech.model = key; touched(); } } saveView(); draw(); } }, el("strong", {}, x.label), el("span", {}, x.installed ? "Installed, works offline" : x.status === "installing" ? `Installing, ${Math.round(x.done * 100)}%` : x.status === "waiting" ? "Next in line" : `Not installed. About ${x.gb} GB`))))), { className: "pill push" });
  $("bar").replaceChildren(...[V.tab === "Visuals" ? two("Image", "Video", V.visual === "image", i => V.visual = i ? "image" : "video") : V.tab === "Sounds" || V.tab === "Remake" ? null : two("Simple", "Advanced", V.simple, s => V.simple = s), el("span", { className: "pill", title: "It runs on your computer, so there's nothing to pay per song" }, icon("note"), "No credits"), model].filter(Boolean));
}
const ENGINE = { ace: "Fast", yue: "Composer", song: "Classic", speech: "Speech", voice: "Voices", sing: "Custom singing", sound: "sound", image: "image", video: "video" };
/* ---------------------------------------------------------------- installing engines: a chart of what's done, running and next */
const gbs = n => n >= 1e9 ? `${(n / 1e9).toFixed(n < 1e10 ? 1 : 0)} GB` : `${Math.max(1, Math.round(n / 1e6))} MB`, span = t => t < 60 ? "less than a minute" : t < 3570 ? `${Math.round(t / 60)} min` : `${Math.floor((t + 30) / 3600)} hr ${Math.round(t % 3600 / 60) % 60} min`;
const at12 = t => new Date(t * 1000).toLocaleTimeString([], { ...(new Date(t * 1000).toDateString() !== new Date().toDateString() && { weekday: "short" }), hour: "numeric", minute: "2-digit" });
async function install(k) { const e = S.setup.engines[k]; if (e.terms && !await agree(e.terms)) return; await act(() => api(`engine/${k}/install` + (e.terms ? "?agree=true" : ""), "POST")); }
function chart() {
  const s = S.setup, E = s.engines, keys = Object.keys(E).filter(k => (k !== "sing" || S.can_sing) && (["ace", "yue", "song", "sing", "voice"].includes(k) || k === engineNow() || ["installing", "waiting", "failed"].includes(E[k].status))).sort((a, b) => ["ace", "yue", "song", "sing", "voice"].indexOf(b) < 0 ? -1 : ["ace", "yue", "song", "sing", "voice"].indexOf(a) < 0 ? 1 : 0);
  const from = el("span", {}), to = el("span", {}), rows = keys.map(k => { const e = E[k], text = el("span", { className: "left" }), fill = el("i", {}), bar = el("div", { className: "bar " + e.status, role: "progressbar", aria: { label: `${ENGINE[k]} engine`, valuemin: 0, valuemax: 100 } }, fill);
    return { k, text, bar, fill, node: el("div", { className: "plan" }, el("div", { className: "row" }, el("strong", {}, ENGINE[k][0].toUpperCase() + ENGINE[k].slice(1)), text, ["none", "failed", "update"].includes(e.status) && btn(e.status === "failed" ? "Try again" : e.status === "update" ? e.extras ? "Get the rest" : "Update" : s.installing ? "Add next" : "Install", () => install(k), { title: `${e.status === "update" ? "Update" : "Install"} the ${ENGINE[k]} engine` }), e.status === "waiting" && btn("Take out", () => act(() => api(`engine/${k}/install`, "DELETE")), { title: `Don't install the ${ENGINE[k]} engine now` })), el("div", { className: "lane2" }, bar)) }; });
  const box = el("div", { className: "chart" }, el("div", { className: "axis" }, from, to), el("div", { className: "plans" }, rows.map(r => r.node)));
  box.fill = () => {
    const s = S.setup, E = s.engines, now = Date.now() / 1000, rate = s.rate, line = [s.installing, ...s.waiting].filter(Boolean), start = Math.min(now, ...keys.map(k => E[k].start || now)); let end = now; const when = {};
    for (const k of line) { const t = rate ? E[k].left / rate : 0; when[k] = [k === s.installing ? E[k].start : end, end + t]; end += t; }
    for (const k of keys) if (!when[k]) when[k] = E[k].status === "installed" ? E[k].end ? [E[k].start, E[k].end] : null : [end, end + (rate ? E[k].left / rate : 0)];
    const most = Math.max(1, ...keys.map(k => E[k].left)), last = Math.max(now + 60, ...keys.map(k => when[k]?.[1] || 0)), x = t => (t - start) / (last - start) * 100;
    from.textContent = line.length ? `Started ${at12(start)}` : ""; to.textContent = rate && line.length ? `${line.length > 1 ? "All done" : "Done"} about ${at12(when[line.at(-1)][1])}` : "";
    for (const r of rows) { const e = E[r.k], w = when[r.k], known = rate && e.left > 0;
      r.text.textContent = e.status === "installed" ? "Installed" : e.status === "installing" ? `${Math.round(e.done * 100)}% · ${known ? `about ${span(e.left / rate)} left` : "working out the time"}` : e.status === "waiting" ? known ? `Starts about ${at12(w[0])}, takes about ${span(e.left / rate)}` : "Next in line" : `${e.status === "failed" ? "Stopped. " : ""}${e.left ? gbs(e.left) + " to download" : "Ready to finish"}${known ? `, about ${span(e.left / rate)}` : ""}`;
      const l = w && rate ? x(w[0]) : 0, wide = w && rate ? x(w[1]) - l : e.left ? e.left / most * 100 : 100; r.bar.style.left = l + "%"; r.bar.style.width = Math.max(1.5, wide) + "%"; r.fill.style.width = (e.status === "installed" ? 100 : e.status === "installing" ? e.done * 100 : 0) + "%"; r.bar.setAttribute("aria-valuenow", Math.round(e.status === "installed" ? 100 : e.done * 100)); r.bar.setAttribute("aria-valuetext", r.text.textContent); }
  };
  box.fill(); return box;
}
let setupBox = null;
function setupCard() {
  const k = engineNow(), s = S.setup, e = s.engines[k], now = s.installing, failed = e.status === "failed", box = el("div", { className: "setup" }), plan = chart(), sum = el("p", { className: "sum" }), soon = el("p", {}), slow = el("div", { className: "row", hidden: true }, el("p", {}, "The download is very slow right now. A new connection often helps, and nothing is lost."), btn("Restart download", () => act(() => api("engine/restart", "POST")))), pre = el("pre", {});
  const logs = title => el("details", {}, el("summary", {}, title), pre);
  if (now) box.append(el("h3", {}, s.engines[now].extras ? `The ${ENGINE[now]} engine is ready to use` : `${s.engines[now].installed ? "Updating" : "Installing"} the ${ENGINE[now]} engine`), soon, sum, slow, plan, el("p", {}, "Keep the program open. You can write while you wait, and add the other engines so they follow one after another. If it's cut off, it carries on from where it stopped."), logs("Show the details"));
  else if (e.extras) box.append(el("h3", {}, `The ${ENGINE[k]} engine works, with two parts to go`), el("p", {}, "You can make songs. Max mode and adding instruments need the rest."), btn("Download the rest", () => install(k)), plan);
  else if (e.status === "update") box.append(el("h3", {}, `An update for the ${ENGINE[k]} engine is ready`), el("p", {}, "Only the parts that changed are downloaded. You can keep using the engine and update later."), plan);
  else box.append(el("h3", {}, failed ? "The install didn't finish" : `Install the ${ENGINE[k]} engine once, then work offline`), el("p", {}, failed ? "Try again to carry on from where it stopped. The last messages:" : `It needs about ${e.gb} GB of disk space, and is made for an NVIDIA graphics card with ${e.vram} GB of memory or more.`), ...(failed ? [el("pre", {}, s.failed[k].join("\n"))] : []), btn(failed ? "Try again" : `Install ${ENGINE[k]} engine`, () => install(k)), plan);
  box.fill = () => { const s = S.setup, x = s.engines[s.installing]; plan.fill(); if (!x) return; slow.hidden = !s.rate || s.rate > 1e6 || x.done < 0.02; soon.textContent = x.extras ? "Make songs now. Max mode and adding instruments follow when the rest is downloaded." : x.first && s.rate && x.first < x.left - 1e8 ? `You can make your first song in about ${span(x.first / s.rate)}. The rest follows while you work.` : ""; soon.hidden = !soon.textContent; sum.textContent = x.total ? `${gbs(x.total - x.left)} of ${gbs(x.total)}` + (s.rate ? `, at ${(s.rate / 1e6).toFixed(1)} MB a second` : "") : ""; const log = s.log.join("\n") || "Starting"; if (pre.textContent !== log) { pre.textContent = log; pre.scrollTop = pre.scrollHeight; } };
  box.fill(); return box;
}
async function agree(terms) {
  const i = el("input", { type: "checkbox", required: true });
  return await dialog(false, el("h2", {}, "Before you install the Composer"), el("p", {}, terms), el("label", { className: "check" }, i, el("span", {}, "I've read this, and it fits how I'll use it")), ends("Accept and install")) === "ok";
}
let setupKey = "";
function drawSetup() {
  if (!S.setup) return; const k = engineNow(), e = S.setup.engines[k], show = !e.installed || e.outdated || !!S.setup.installing, key = k + JSON.stringify([show, Object.values(S.setup.engines).map(x => [x.status, x.extras]), Object.keys(S.setup.failed)]);
  $("make").disabled = !e.installed; if (key === setupKey && (!show || setupBox?.isConnected)) return setupBox?.fill(); const open = setupBox?.querySelector("details")?.open; setupKey = key; setupBox?.remove(); setupBox = null;
  if (show) { setupBox = setupCard(); if (open) setupBox.querySelector("details")?.setAttribute("open", ""); $("panel").prepend(setupBox); setupBox.fill(); }
}
const NAMES = { song: "Create song", remake: "Create remake", speech: "Create speech", sound: "Create sound", image: "Create image", video: "Create clip" };
function draw() {
  drawRail(); const k = kindNow(), at = $("panel").scrollTop; refreshers = []; drawn = k;
  $("tabs").replaceChildren(...["Songs", "Remake", "Speech", "Sounds", "Visuals"].map(t => btn(t, () => { V.tab = t; saveView(); note(""); $("panel").scrollTop = 0; draw(); [...$("tabs").children].find(b => b.textContent === t).focus(); }, { aria: { role: "tab", selected: V.tab === t } })));
  drawBar(); $("panel").replaceChildren(...PAGES[k]().filter(Boolean)); setupKey = ""; drawSetup(); $("panel").scrollTop = at;
  const label = () => $("make").replaceChildren(icon("note"), k === "video" ? `Create ${D.video.seconds}s clip` : k === "remake" && D.remake.mode === "voice" ? "Change the voice" : NAMES[k] + (D[k].versions > 1 && k !== "speech" ? "s" : "")); label(); refreshers.push(label);
}
$("make").onclick = async () => {
  const k = kindNow(), d = { ...D[k] }, n = s => s === "" || s == null ? null : +s; d.seed = n(d.seed);
  if (k === "song") { if (V.simple) for (const o of OPTIONS.song) d[o] = DEFAULTS.song[o] === "" ? (o === "seed" ? null : "") : DEFAULTS.song[o]; d.taste = d.personalize ? taste().join(", ").slice(0, 300) : ""; d.seconds = d.custom && d.model !== "yue" ? d.seconds : 0; d.bpm = n(d.bpm) || 0; if (d.model !== "yue") d.score = ""; else if (d.score) { d.bpm = 0; d.key = ""; } if (d.model !== "ace") d.reference = ""; for (const o of ["personalize", "custom", "idea", "scored"]) delete d[o]; }
  if (k === "remake" && !d.source) return note("Choose a song to remake first.", true);
  if ("singer" in d) { d.singer_from = n(d.singer_from) || 0; d.singer_octave = +d.singer_octave || 0; if (d.singer && !S.setup.engines.sing.installed) return note("Install Custom singing voices first, or choose the engine's own singer.", true); }
  if (k === "remake" && d.mode === "voice") {
    if (!d.singer) return note("Choose a voice first.", true); const [id, at] = d.source.split("/"); $("make").disabled = true;
    try { await api(`items/${id}/takes/${at}/sing`, "POST", d); note("It will be added to the song as a new version. You can keep working."); await poll(); } catch (e) { note(e.message, true); } return drawSetup(), $("make").disabled = !S.setup?.engines.sing.installed;
  }
  if (k === "speech") { if (V.simple) Object.assign(d, { music: "", variety: "normal", versions: 1, seed: null }); else if (!d.background) d.music = ""; else if (!d.music) return note("Choose a song for the background, or turn background music off.", true); delete d.background; d.sample_from = n(d.sample_from) || 0; }
  if (k === "sound") d.bpm = n(d.bpm) || 0; if (k === "video") d.music_from = n(d.music_from) || 0;
  $("make").disabled = true; try { await api("create/" + k, "POST", d); note("Added to your library. You can keep working while it's made."); await poll(); } catch (e) { note(e.message, true); } drawSetup(); $("make").disabled = !S.setup?.engines[engineOf(kindNow())].installed;
};

/* ---------------------------------------------------------------- the library */
const KINDS = { song: "Songs", speech: "Speech", sound: "Sounds", image: "Images", video: "Video", audio: "Your audio" };
let cur = null, editing = false; const url = (s, t) => `/api/items/${s.id}/takes/${t.n}/file`, dl = (s, t, k) => `/api/items/${s.id}/takes/${t.n}/download/${k}`;
const busyNow = x => ["queued", "working"].includes(x?.status), same = (s, t) => cur && cur.s.id === s.id && cur.t.n === t.n, link = (t, href) => el("a", { href, download: "" }, t);
async function act(fn) { try { await fn(); await poll(); } catch (e) { tell("That didn't work", e.message); } }
function wave(c, peaks, done, on, rest) {
  const w = c.clientWidth, h = c.clientHeight, r = devicePixelRatio || 1; if (!w) return; if (c.width !== Math.round(w * r) || c.height !== Math.round(h * r)) { c.width = Math.round(w * r); c.height = Math.round(h * r); }
  const g = c.getContext("2d"); g.setTransform(r, 0, 0, r, 0, 0); g.clearRect(0, 0, w, h); const n = Math.floor(w / 4);
  for (let i = 0; i < n; i++) { const a = Math.floor(i * peaks.length / n), b = Math.max(a + 1, Math.floor((i + 1) * peaks.length / n)), v = Math.max(2, Math.max(...peaks.slice(a, b)) * h); g.fillStyle = i / n < done ? on : rest; g.fillRect(i * 4, (h - v) / 2, 2.5, v); }
}
function progress(s, t, kind = "finish") { const p = el("div", { className: "prog" }, el("p", { className: "sub" }), el("div", { className: "pbar" }, el("i"))); p.dataset.id = s.id; p.dataset.n = t ? t.n : 0; p.dataset.kind = t ? kind : ""; return p; }
function drawProgress() {
  for (const box of document.querySelectorAll(".prog")) {
    const n = +box.dataset.n, w = S.now?.song === box.dataset.id && (["finish", "split", "sing"].includes(S.now.kind) ? S.now.take === n && S.now.kind === box.dataset.kind : !n) ? S.now : null; let t = "Waiting for its turn";
    if (w) { const s = S.items.find(x => x.id === w.song); t = w.stage; if (w.kind === "make" && s?.settings.versions > 1 && w.progress) t += `, version ${w.take} of ${s.settings.versions}`; const gone = Date.now() / 1000 - w.started; if (w.progress > 0.03 && gone > 5) t += `, up to ${Math.max(1, Math.ceil(gone / w.progress * (1 - w.progress) / 60))} min left`; if (w.device === "cpu") t += ". No supported graphics card found, so this will be very slow"; }
    box.firstChild.textContent = t; box.querySelector("i").style.width = (w ? Math.round(w.progress * 100) : 0) + "%";
  }
}
const stopSinging = (s, t) => btn("Stop the new voice", () => act(() => api(`items/${s.id}/takes/${t.n}/sing/stop`, "POST")), { className: "chip" });
function sounding(s, t) {
  const c = el("canvas", { onclick: e => start(s, t, e.offsetX / c.clientWidth) }), f = t.finish || {}, can = ["song", "audio"].includes(s.kind), from = s.settings.source && sourceOf(s.settings.source); c._p = t.peaks;
  const tools = el("div", { className: "tools" }, link("WAV", dl(s, t, "wav")), S.ffmpeg && link("MP3", dl(s, t, "mp3")), f.master && link("Master", dl(s, t, "master")), f.zip && link(f.split ? "Stems and MIDI" : "Finished track", dl(s, t, "zip")), s.engine === "speech" && btn("Use this voice", () => useVoice(s, t)), s.settings.voice && btn("Speak with it", () => useVoice(s, t)), t.score && link("Score MIDI", dl(s, t, "mid")), t.score && btn("Edit score", () => editScore(s, t)), s.kind !== "speech" && btn("Remake", () => goRemake(s, t)), from && btn("Compare", () => compare(s, t, from), { title: `Switch between this and "${from.title}" at the same spot` }), s.kind !== "speech" && btn("Stems and MIDI", () => openStems(s, t)), can && !busyNow(f) && btn(f.status === "done" ? "Finish again" : "Finish", () => finish(s, t)), s.kind === "song" && btn("Cover art", () => coverArt(s)), can && btn("Video", () => musicVideo(s, t)));
  const r = el("div", { className: "take" }, btn(icon("play"), () => same(s, t) ? toggle() : start(s, t), { className: "pp", aria: { label: `Play ${s.title}, version ${t.n}` } }), c, el("span", { className: "len" }, clock(t.seconds)), t.how && el("p", { className: "sub wide" }, `Version ${t.n}: ${t.how}`), tools); r._s = s; r._t = t; c._r = r;
  if (busyNow(f)) { const p = progress(s, t); p.classList.add("wide"); r.append(p); } if (busyNow(t.stems)) { const p = progress(s, t, "split"); p.classList.add("wide"); r.append(p); } if (busyNow(t.voice)) { const p = progress(s, t, "sing"); p.classList.add("wide"); r.append(p, stopSinging(s, t)); } if (t.voice?.status === "failed") r.append(el("p", { className: "msg wide" }, "The custom voice didn't work: " + t.voice.message)); if (f.status === "failed") r.append(el("p", { className: "msg wide" }, "Finishing failed: " + f.message)); return r;
}
const coverArt = s => { Object.assign(D.image, { prompt: `Album cover for "${s.title}": ${s.settings.styles || s.about}`, aspect: "1:1", title: s.title + " cover", workspace: s.workspace }); goVisual("image"); }, musicVideo = (s, t) => { D.video.music = `${s.id}/${t.n}`; goVisual("video"); };
const goVisual = k => { V.page = "create"; V.tab = "Visuals"; V.visual = k; saveView(); touched(); draw(); $("panel").scrollTop = 0; $("prompt").focus(); };
function compare(s, t, x) { const at = cur ? audio.currentTime : 0; if (same(s, t)) play(x.i, x.t, Math.min(1, at / x.t.seconds)); else play(s, t, same(x.i, x.t) ? Math.min(1, at / t.seconds) : 0); }
async function editScore(s, t) {
  if (!await ask("Open this score?", `The Songs page will be filled with everything used for "${s.title}". Change the score, the words or the style, then create it again.`, "Open")) return;
  act(async () => { const { text } = await api(`items/${s.id}/takes/${t.n}/score`); reuse(s); Object.assign(D.song, { model: "yue", score: text, scored: text, composing: D.song.composing === "off" ? "full" : D.song.composing }); V.closed.score = false; touched(); draw(); $("score").scrollIntoView({ block: "center" }); });
}
const seeing = (s, t) => s.kind === "video" ? el("div", {}, el("video", { src: url(s, t), controls: true, loop: true, preload: "metadata" }), el("div", { className: "tools" }, link("MP4", dl(s, t, "mp4")))) : el("div", {}, el("img", { src: url(s, t), alt: s.title, loading: "lazy" }), el("div", { className: "tools" }, link("PNG", dl(s, t, "png")), btn("Animate", () => { V.page = "create"; D.video.start = `${s.id}/${t.n}`; V.tab = "Visuals"; V.visual = "video"; saveView(); touched(); draw(); $("prompt").focus(); })));
function reuse(s) {                                    // put everything that made it back on the page
  const k = s.settings.mode ? "remake" : s.kind, d = structuredClone(DEFAULTS[k]); for (const o in s.settings) if (o in d) d[o] = s.settings[o];
  if (k === "song") { d.model = s.settings.model || "song"; d.custom = !!s.settings.seconds; d.seconds = s.settings.seconds || 180; d.scored = d.score; } if ("singer" in d) { d.allowed = false; if (!d.singer_from) d.singer_from = ""; } if (k === "speech") { d.background = !!d.music; d.allowed = false; d.model = s.settings.model || "speech"; if (!d.sample_from) d.sample_from = ""; }
  if (!d.bpm && "bpm" in d) d.bpm = ""; if ("music_from" in d && !d.music_from) d.music_from = ""; d.title = s.title; d.workspace = s.workspace; D[k] = d;
  V.page = "create"; V.tab = { song: "Songs", remake: "Remake", speech: "Speech", sound: "Sounds" }[k] || "Visuals"; if (V.tab === "Visuals") V.visual = k; V.simple = false; saveView(); touched(); draw(); $("panel").scrollTop = 0;
}
function item(s) {
  const h = el("h3", {}, s.title), a = el("article", {}, el("div", { className: "row" }, pickBox(s), h, ...likes(s), lib().look !== "wave" && ic("down", "Show less", () => { opened.delete(s.id); drawItems(); }, { className: "ic less" })), el("p", { className: "sub" }, [KINDS[s.kind].replace(/s$/, ""), s.workspace, s.about].filter(Boolean).join(" · ")));
  if (busyNow(s)) a.append(progress(s)); if (s.message) a.append(el("p", { className: "msg" }, s.message));
  if (["image", "video"].includes(s.kind)) a.append(el("div", { className: "pics" }, s.takes.map(t => seeing(s, t)))); else a.append(...s.takes.map(t => sounding(s, t)));
  const again = () => reuse(s), page = s.settings.mode ? "remake" : s.kind;
  a.append(el("div", { className: "tools" },
    page in DEFAULTS && Object.keys(s.settings).length > 0 && btn("Use again", async () => { if (await ask("Replace what's on the page?", `The page will be filled with everything used for "${s.title}".`, "Replace")) again(); }),
    btn("Rename", () => { const i = el("input", { value: s.title, maxLength: 120, className: "rename", aria: { label: "New title" } }); let over = false; const end = ok => { if (over) return; over = true; editing = false; const v = i.value.trim(); if (ok && v && v !== s.title) act(() => api("items/" + s.id, "PATCH", { title: v })); else i.replaceWith(h); }; editing = true; h.replaceWith(i); i.select(); i.onblur = () => end(true); i.onkeydown = e => { if (e.key === "Enter") end(true); if (e.key === "Escape") end(false); }; }),
    btn("Move to playlist", e => moveMenu(e.currentTarget, [s.id])),
    busyNow(s) ? btn("Stop", () => act(() => api(`items/${s.id}/stop`, "POST"))) : btn("Notes", () => notes(s)), btn("Move to trash", () => trash([s]))));
  return a;
}
/* ---------------------------------------------------------------- playlists, sorting, filters and views */
const picked = new Set(), opened = new Set(); let dragging = false;
const lib = () => V.lib = { list: "", sort: "new", show: [], hide: true, look: "list", ...V.lib };
const setLib = x => { Object.assign(lib(), x); saveView(); drawItems(); };
const isAlbum = x => S.shelf.albums.some(y => y.id === x.id), kindOf = x => isAlbum(x) ? "album" : "playlist", fieldOf = x => isAlbum(x) ? "album" : "workspace", rowOf = x => S.shelf[isAlbum(x) ? "albums" : "workspaces"];
const inList = x => S.items.filter(s => !s.trashed && s[fieldOf(x)] === x.title), many = n => `${n} ${n === 1 ? "item" : "items"}`;
const paint = id => { let h = 7; for (const c of id) h = (h * 31 + c.charCodeAt(0)) >>> 0; const a = h % 360; return `conic-gradient(from ${h % 90}deg, hsl(${a} 75% 62%), hsl(${(a + 70) % 360} 70% 48%), hsl(${(a + 150) % 360} 65% 58%), hsl(${a} 75% 62%))`; };
const dot = x => { const i = el("i", { className: "disc" }); i.style.background = paint(x.id); return i; };
async function newList(album) { const n = await askName(album ? "New album" : "New playlist", "", "Create", 60); return n && await api(album ? "shelf/albums" : "shelf/workspaces", "POST", { title: n }); }
const openList = id => { picked.clear(); setLib({ list: id, trash: false }); $("library").scrollTop = 0; };
const renamed = (was, now) => { for (const k in D) if (D[k].workspace === was) D[k].workspace = now; touched(); };
async function move(ids, to, album = false) { await api("move", "POST", { ids, to: to?.id || "", album }); picked.clear(); note(`Moved ${many(ids.length)} ${to ? `to ${to.title}` : `out of the ${album ? "album" : "playlist"}`}.`); }
const moveMenu = (anchor, ids, album = false) => chooser(anchor, { list: () => album ? S.shelf.albums : S.shelf.workspaces, empty: album ? "No albums yet." : "No playlists yet.", find: album ? "Find an album" : "Find a playlist", pick: x => act(() => move(ids, x)),
  extra: [action("plus", album ? "New album" : "New playlist", () => act(async () => { const x = await newList(album); if (x) await move(ids, x); })), S.items.some(s => ids.includes(s.id) && s[album ? "album" : "workspace"]) && action("folder", album ? "No album" : "No playlist", () => act(() => move(ids, null, album)))].filter(Boolean) });
async function editList(x) { const n = await askName(`Edit ${kindOf(x)} name`, x.title, "Save", 60); if (n && n !== x.title) act(async () => { const y = await api("playlists/" + x.id, "PATCH", { title: n }); if (!isAlbum(x)) renamed(x.title, y.title); }); }
async function deleteList(x) {
  const n = inList(x).length, album = isAlbum(x), what = kindOf(x), others = rowOf(x).filter(y => y.id !== x.id); let to = "";
  if (!n) { if (!await ask(`Delete "${x.title}"?`, `This ${what} is empty.`, `Delete ${what}`)) return; }
  else {
    const pick = el("select", { className: "field", required: true, aria: { label: "Move them to" } }, el("option", { value: "" }, album ? "Choose an album" : "Choose a playlist"), ...others.map(y => el("option", { value: y.id }, y.title)), el("option", { value: "new" }, `A new ${what}`), el("option", { value: "none" }, `No ${what}, keep them in the library`));
    const name = el("input", { className: "field", maxLength: 60, placeholder: `Name of the new ${what}`, hidden: true, aria: { label: `Name of the new ${what}` } }); pick.onchange = () => { name.hidden = !(name.required = pick.value === "new"); if (!name.hidden) name.focus(); };
    if (await dialog(false, el("h2", {}, `Delete "${x.title}"?`), el("p", {}, `It has ${many(n)}. Where should ${n === 1 ? "it" : "they"} go? Only the ${what} is deleted, never your songs.`), pick, name, ends("Move and delete")) !== "ok") return;
    to = pick.value === "none" ? "" : pick.value; if (to === "new" && !name.value.trim()) return tell(`Give the new ${what} a name`, "Nothing was changed.");
    if (to === "new") try { to = (await api(album ? "shelf/albums" : "shelf/workspaces", "POST", { title: name.value })).id; } catch (e) { return tell("That didn't work", e.message); }
  }
  act(async () => { await api(`playlists/${x.id}?to=${to}`, "DELETE"); if (!album) renamed(x.title, ""); lib().list = to; saveView(); note(`Deleted ${x.title}.${n ? ` Its ${many(n)} ${n === 1 ? "is" : "are"} safe.` : ""}`); await poll(); drawItems(); });
}
function drawLists() {
  const L = lib(), all = S.shelf.workspaces, own = [...all, ...S.shelf.albums]; if (L.list && S.setup && !SMART[L.list] && !own.some(x => x.id === L.list)) L.list = "";
  const full = V.page === "library", home = full && !L.list && !L.trash && !$("search").value; $("lists").hidden = full; $("home").hidden = !home; if (home) drawHome();
  $("where").replaceChildren(full && !home ? btn([icon("side"), "Library"], () => { $("search").value = ""; openList(""); }, { className: "back" }) : "Library");
  const tab = (x, name) => { const b = btn([x && dot(x), el("span", {}, name)], () => { picked.clear(); setLib({ list: x ? x.id : "", trash: false }); }, { className: "tab", title: name, aria: { pressed: !L.trash && L.list === (x ? x.id : "") } }); b.ondragover = e => { if (dragging) { e.preventDefault(); b.classList.add("over"); } }; b.ondragleave = () => b.classList.remove("over"); b.ondrop = e => { e.preventDefault(); const ids = dragging; dragging = false; if (ids) act(() => move(ids, x)); }; return b; };
  $("lists").replaceChildren(btn([icon("plus"), "New playlist"], () => act(async () => { const x = await newList(); if (x) { Object.assign(lib(), { list: x.id, trash: false }); saveView(); } }), { className: "tab" }), tab(null, "All songs"), ...all.map(x => tab(x, x.title)));
  const gone = S.items.filter(s => s.trashed); $("bin").setAttribute("aria-pressed", !!L.trash);
  if (L.trash) return $("list-head").replaceChildren(el("div", {}, el("h3", {}, "Trash"), el("p", { className: "sub" }, `${many(gone.length)}. They stay here until you delete them.`)), gone.length ? btn([icon("trash"), "Empty trash"], () => destroy(gone), { className: "pill" }) : "");
  if (home) return $("list-head").replaceChildren(el("h3", { className: "mine" }, "My Songs"));
  if (SMART[L.list]) { const [name, i, , , tint] = SMART[L.list], b = el("i", { className: "disc smart" }, icon(i)); b.style.background = tint; return $("list-head").replaceChildren(b, el("div", {}, el("h3", {}, name), el("p", { className: "sub" }, many(shown().length))), btn([icon("play"), "Play all"], () => playAll(), { className: "pill" })); }
  const x = own.find(x => x.id === L.list), face = x && dot(x), art = x && coverOf({ kind: "", takes: [], title: x.title }); if (art) face.style.background = `center/cover url("${art}")`;
  $("list-head").replaceChildren(...(x ? [face, el("div", {}, el("h3", {}, x.title), el("p", { className: "sub" }, `${isAlbum(x) ? "Album" : "Playlist"} · ${many(inList(x).length)}`)), isAlbum(x) && btn([icon("pic"), "Cover art"], () => { goPage("create"); coverArt({ title: x.title, settings: { styles: inList(x).map(s => s.settings.styles).filter(Boolean)[0] || "" }, about: "", workspace: "" }); }, { className: "pill" }) || "", btn([icon("play"), "Play all"], () => playAll(), { className: "pill" }), btn([icon("pen"), "Edit name"], () => editList(x), { className: "pill" }), btn([icon("trash"), "Delete"], () => deleteList(x), { className: "pill" })] : []));
}
function playAll() { const q = shown().filter(s => s.takes[0]?.seconds).map(s => [s, s.takes[0]]); if (!q.length) return note("There's nothing to play here yet."); const i = V.player?.shuffle ? Math.floor(Math.random() * q.length) : 0; play(...q[i]); fill(q); }
const SMART = {       // lists that fill themselves: name, picture, what's in it, newest by, colors
  liked: ["Liked Songs", "up", s => s.starred, "created", "linear-gradient(160deg,#6b86f2,#35a5b8 55%,#27c840)"],
  played: ["Recently Played", "clock", s => s.played, "played", "linear-gradient(165deg,#ff7a62,#e86aa0 55%,#f3c4da)"],
  made: ["Recently Made", "song", s => Date.now() / 1000 - s.created < 30 * 86400 && !["audio"].includes(s.kind), "created", "linear-gradient(150deg,#c49325,#a3b52e 45%,#d5605c)"],
  downloaded: ["Downloaded", "tray", s => s.downloaded, "downloaded", "linear-gradient(165deg,#f0598d,#eeb04c 50%,#c9bdf0)"],
  shared: ["Shared", "people", s => s.shared, "shared", "linear-gradient(165deg,#c8922a,#7a9a5e 50%,#c06bd0)"],
  uploaded: ["Uploaded", "lift", s => s.kind === "audio", "created", "linear-gradient(165deg,#62c9ea,#7b84ee 50%,#d9c0f3)"],
};
function tile(name, under, face, open, songs) {
  const b = el("button", { type: "button", className: "face", aria: { label: `Open ${name}` }, onclick: open }, face), go = ic("play", `Play ${name}`, () => { const q = songs().filter(s => s.takes[0]?.seconds).map(s => [s, s.takes[0]]); if (!q.length) return note(`There's nothing to play in ${name} yet.`); play(...q[0]); fill(q); }, { className: "ic go" });
  return el("div", { className: "tile" }, el("div", { className: "stack" }, b, go), el("strong", {}, name), el("span", {}, under));
}
function drawHome() {
  const group = x => { const songs = () => inList(x), art = coverOf({ kind: "", takes: [], title: x.title }) || songs().map(coverOf).find(Boolean), t = tile(x.title, many(songs().length), icon(isAlbum(x) ? "album" : "note"), () => openList(x.id), songs), f = t.querySelector(".face"); f.style.background = art ? `center/cover url("${art}")` : paint(x.id); if (art) f.replaceChildren(); return t; };
  const smart = Object.entries(SMART).map(([k, [name, i, is, by, tint]]) => { const songs = () => S.items.filter(s => !s.trashed && is(s)).sort((a, b) => (b[by] || 0) - (a[by] || 0)), t = tile(name, V.name || "You", icon(i), () => openList(k), songs); t.querySelector(".face").style.background = tint; return t; });
  const head = (name, add, fn) => el("div", { className: "row" }, el("h3", {}, name), btn([icon("plus"), add], fn, { className: "pill" })), make = album => () => act(async () => { const x = await newList(album); if (x) openList(x.id); });
  $("home").replaceChildren(head("Playlists", "New playlist", make(false)), el("div", { className: "tiles" }, smart, S.shelf.workspaces.map(group)), head("Albums", "New album", make(true)), S.shelf.albums.length ? el("div", { className: "tiles" }, S.shelf.albums.map(group)) : el("p", { className: "sub" }, "You haven't created any albums yet."));
}
const TYPES = { song: ["Songs", s => s.kind === "song" && !s.settings.mode], remake: ["Remakes", s => !!s.settings.mode], speech: ["Speech", s => s.kind === "speech"], voice: ["Saved voices", s => !!s.settings.voice], sound: ["Sounds", s => s.kind === "sound"], audio: ["Your audio", s => s.kind === "audio"], image: ["Images", s => s.kind === "image"], video: ["Video", s => s.kind === "video"] };
const LIKES = { liked: ["Liked", s => s.starred], disliked: ["Disliked", s => s.disliked] };
const SORTS = { new: "Newest", old: "Oldest", name: "A to Z", played: "Most played", liked: "Liked first", disliked: "Disliked first" }, VIEWS = { list: ["list", "List"], wave: ["bars", "Waveform"], grid: ["grid", "Grid"] };
function shown() {
  const L = lib(), q = $("search").value.toLowerCase().trim(), list = [...S.shelf.workspaces, ...S.shelf.albums].find(x => x.id === L.list), smart = SMART[L.list], any = (set, s) => { const on = L.show.filter(k => k in set); return !on.length || on.some(k => set[k][1](s)); };
  if (L.trash) return S.items.filter(s => s.trashed);
  const out = S.items.filter(s => !s.trashed && (!list || s[fieldOf(list)] === list.title) && (!smart || smart[2](s)) && any(TYPES, s) && any(LIKES, s) && !(L.hide && s.disliked && !L.show.includes("disliked")) && (!q || [s.title, s.about, s.settings.lyrics, s.settings.script, voiceOf(s)].join(" ").toLowerCase().includes(q)));
  if (smart && L.sort === "new") out.sort((a, b) => (b[smart[3]] || 0) - (a[smart[3]] || 0));
  const by = { old: (a, b) => a.created - b.created, name: (a, b) => a.title.localeCompare(b.title), played: (a, b) => (b.plays || 0) - (a.plays || 0), liked: (a, b) => !!b.starred - !!a.starred, disliked: (a, b) => !!b.disliked - !!a.disliked }[L.sort]; return by ? out.sort(by) : out;
}
const choice = (on, name, text, fn) => btn([icon(name), el("span", {}, text), on && icon("check")], fn, { className: "do tick", aria: { pressed: !!on } });
$("sort").onclick = e => pop(e.currentTarget, ...Object.entries(SORTS).map(([k, t]) => choice(lib().sort === k, "sort", t, () => { shut(); setLib({ sort: k }); })));
$("look").onclick = e => pop(e.currentTarget, ...Object.entries(VIEWS).map(([k, [i, t]]) => choice(lib().look === k, i, t, () => { shut(); opened.clear(); setLib({ look: k }); })));
$("filter").onclick = e => { const b = e.currentTarget, L = lib(), flip = k => { setLib({ show: L.show.includes(k) ? L.show.filter(x => x !== k) : [...L.show, k] }); b.onclick({ currentTarget: b }); };
  pop(b, ...Object.entries({ ...LIKES, ...TYPES }).map(([k, [t]]) => choice(L.show.includes(k), { liked: "up", disliked: "up", voice: "mic", speech: "mic", remake: "again", audio: "file", image: "pic", video: "pic" }[k] || "note", t, () => flip(k))), choice(L.hide, "up", "Hide disliked", () => { setLib({ hide: !L.hide }); b.onclick({ currentTarget: b }); }), L.show.length > 0 && action("again", "Show everything", () => setLib({ show: [] }))); };
const likes = s => [["starred", "Like"], ["disliked", "Dislike"]].map(([k, t]) => ic("up", t, () => act(() => api("items/" + s.id, "PATCH", { [k]: !s[k] })), { className: `ic star ${k}`, aria: { label: t, pressed: !!s[k] } }));
const pickBox = s => { const i = el("input", { type: "checkbox", className: "pickbox", checked: picked.has(s.id), aria: { label: `Select ${s.title}` } }); i.onchange = () => { i.checked ? picked.add(s.id) : picked.delete(s.id); drawPicked(); }; return i; };
function drawPicked() {
  const have = new Set(S.items.map(s => s.id)); for (const id of picked) if (!have.has(id)) picked.delete(id);
  $("picked").hidden = !picked.size; $("picked").replaceChildren(el("strong", {}, `${picked.size} selected`), btn([icon("folder"), "Move to playlist"], e => moveMenu(e.currentTarget, [...picked]), { className: "pill" }), btn([icon("trash"), "Trash"], () => trash(S.items.filter(s => picked.has(s.id))), { className: "pill" }), btn("Select all shown", () => { shown().forEach(s => picked.add(s.id)); drawItems(); }, { className: "pill" }), btn("Clear", () => { picked.clear(); drawItems(); }, { className: "pill" }));
}
const draggable = (n, s) => { n.draggable = true; n.ondragstart = e => { dragging = picked.has(s.id) ? [...picked] : [s.id]; e.dataTransfer.setData("text/plain", s.title); e.dataTransfer.effectAllowed = "move"; }; n.ondragend = () => { dragging = false; drawItems(); }; return n; };
const voiceOf = s => s.settings.sample_title || s.settings.singer_title || (s.settings.voice && typeof s.settings.voice === "string" && (S.shelf.voices.find(v => v.text === s.settings.voice)?.title || "")) || "";
const badge = s => [s.kind === "audio" ? "Upload" : ENGINE[s.engine] && !["speech", "sound", "image", "video"].includes(s.engine) ? ENGINE[s.engine] : KINDS[s.kind].replace(/s$/, ""), s.settings.mode && "remake"].filter(Boolean).join(" ");
function small(s) {
  const t = s.settings.singer && s.takes.find(x => x.sung) || s.takes[0], sound = t?.seconds, thumb = el("button", { type: "button", className: "thumb" + (sound ? " plays" : ""), aria: { label: sound ? `Play ${s.title}` : `Open ${s.title}` }, onclick() { if (!sound) { opened.add(s.id); drawItems(); } else cur?.s.id === s.id ? toggle() : start(s, t); } }, coverOf(s) ? [el("img", { src: coverOf(s), alt: "", loading: "lazy" }), sound && icon("play")] : icon(sound ? "play" : s.kind === "video" ? "pic" : "note"), sound && el("span", {}, clock(t.seconds)));
  thumb.style.background = paint(s.id); thumb._s = s;
  const a = el("article", { className: "small" }, pickBox(s), draggable(thumb, s), el("div", { className: "text" }, el("div", { className: "name" }, draggable(el("h3", {}, s.title), s), el("span", { className: "badge" }, badge(s))), el("p", { className: "sub" }, s.about), s.message && el("p", { className: "msg" }, s.message), busyNow(s) && progress(s), s.takes.filter(x => busyNow(x.stems)).map(x => progress(s, x, "split")), s.takes.filter(x => busyNow(x.finish)).map(x => progress(s, x)), s.takes.filter(x => busyNow(x.voice)).map(x => [progress(s, x, "sing"), stopSinging(s, x)]).flat(), s.takes.filter(x => x.voice?.status === "failed").slice(0, 1).map(x => el("p", { className: "msg" }, "The custom voice didn't work: " + x.voice.message)),
      el("div", { className: "tools acts" }, voiceOf(s) && btn([dot({ id: voiceOf(s) }), el("span", {}, voiceOf(s))], () => { $("search").value = voiceOf(s); drawItems(); }, { className: "voice", title: `Voice: ${voiceOf(s)}. Show everything with it` }), sound && btn([icon("play"), String(s.plays || 0)], () => cur?.s.id === s.id ? toggle() : start(s, t), { className: "count", title: `Played ${s.plays || 0} ${s.plays === 1 ? "time" : "times"}` }), ...likes(s), ic("talk", "Notes", () => notes(s), { className: "ic" + (s.notes ? " has" : "") }), sound && btn([icon("share"), "Share"], e => share(e.currentTarget, s, t)), [s.workspace, s.album].filter(Boolean).map(x => el("span", { className: "in" }, x)))),
    el("div", { className: "tools side" }, s.takes.length > 1 && sound && (s.takes.length < 4 ? s.takes.filter(x => x !== t).map(x => btn(`Version ${x.n}`, () => same(s, x) ? toggle() : start(s, x), { title: x.how || "" })) : btn([`${s.takes.length} versions`, icon("down")], e => pop(e.currentTarget, ...s.takes.map(x => action("play", `Version ${x.n}${x.how ? `: ${x.how}` : ""}`, () => start(s, x)))))), sound && s.kind !== "speech" && btn([icon("again"), "Remake"], () => goRemake(s, t)), ic("dots", "More", e => songMenu(e.currentTarget, s, t))));
  a._id = s.id; if (s.trashed) { a.querySelector(".pickbox").remove(); a.querySelector(".acts").remove(); a.querySelector(".side").replaceChildren(btn("Restore", () => act(() => api("items/" + s.id, "PATCH", { trashed: false }))), btn("Delete forever", () => destroy([s]))); }
  return a;
}
const day = t => { const d = new Date(t * 1000), n = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 864e5); return n < 1 ? "Today" : n === 1 ? "Yesterday" : n < 7 ? d.toLocaleDateString(undefined, { weekday: "long" }) : d.toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" }); };
function drawItems() {
  if (editing || dragging || [...document.querySelectorAll("#items video")].some(v => !v.paused)) return;
  const L = lib(); drawLists(); drawPicked(); $("sort").replaceChildren(icon("sort"), SORTS[L.sort]); $("filter").replaceChildren(icon("filter"), L.show.length ? `Filter (${L.show.length})` : "Filter"); $("filter").setAttribute("aria-pressed", L.show.length > 0); $("look").replaceChildren(icon(VIEWS[L.look][0]), VIEWS[L.look][1], icon("down"));
  const show = shown(), dated = !L.trash && !(SMART[L.list] && L.list !== "made") && (L.sort === "new" || L.sort === "old"), out = []; let last = ""; $("items").className = L.look;
  for (const s of show) { const d = day(s.created); if (dated && d !== last) out.push(el("h4", {}, last = d)); const full = !s.trashed && (L.look === "wave" || opened.has(s.id)), a = full ? item(s) : small(s); if (full) draggable(a.querySelector("h3"), s); out.push(a); }
  $("items").replaceChildren(...out); if (!show.length) $("items").append(el("p", { className: "empty" }, L.trash ? "The trash is empty." : L.list && !$("search").value && !L.show.length ? "Nothing in this playlist. Drag songs onto its name above, or choose Move to playlist under a song." : S.items.length ? "Nothing matches." : "Nothing here yet. What you make shows up here, ready to play and download.")); drawProgress(); drawWaves();
}
function drawWaves() {
  const at = cur ? audio.currentTime / (cur.t.seconds || 1) : 0;
  for (const a of document.querySelectorAll("article.small")) { const on = cur?.s.id === a._id; a.classList.toggle("on", on); a.querySelector(".count path")?.setAttribute("d", on && !audio.paused ? P.pause : P.play); }
  for (const b of document.querySelectorAll(".thumb.plays")) { const on = cur?.s.id === b._s.id; b.classList.toggle("cur", on); b.querySelector("path").setAttribute("d", on && !audio.paused ? P.pause : P.play); }
  for (const c of document.querySelectorAll(".take canvas")) { const r = c._r, on = same(r._s, r._t); wave(c, c._p, on ? at : 0, "#ff914d", "#77747d"); r.classList.toggle("cur", !!on); const p = r.querySelector(".pp path"), d = on && !audio.paused ? P.pause : P.play; if (p.getAttribute("d") !== d) p.setAttribute("d", d); }
}

/* ---------------------------------------------------------------- player: what's playing, what's next */
const audio = $("audio"); audio.volume = store.get("volume", 1);
let until = 0, upNext = [], past = [], context = []; const isIn = (list, [s, t]) => list.findIndex(x => x[0].id === s.id && x[1].n === t.n);
const pl = () => V.player = { shuffle: false, repeat: "off", ...V.player }, mix = a => { a = [...a]; for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
function play(s, t, at) { until = 0; if (!same(s, t)) { if (cur) past.push([cur.s, cur.t]); upNext = []; cur = { s, t }; audio.src = url(s, t); $("player").hidden = false; drawPlayer(); heard = false; } if (at != null) audio.currentTime = at * t.seconds; audio.play().catch(() => {}); tick(); }
function fill(list) { context = list; const i = isIn(list, [cur.s, cur.t]), rest = list.filter((x, n) => n !== i); upNext = pl().shuffle ? mix(rest) : list.slice(i + 1); drawQueue(); }
function start(s, t, at) { const again = same(s, t); play(s, t, at); if (!again) { const q = shown().filter(x => x.takes[0]?.seconds).map(x => x.id === s.id ? [s, t] : [x, x.takes[0]]); fill(q); } }         // the rest of what's on screen comes after it
function jump(x, rest) { play(...x); upNext = rest; drawQueue(); }
const alive = x => S.items.some(s => s.id === x[0].id && !s.trashed);
function next(byItself) {
  if (!cur) return; if (byItself && pl().repeat === "one") { audio.currentTime = 0; return audio.play(); } upNext = upNext.filter(alive);
  if (!upNext.length && pl().repeat === "all") { const all = context.filter(alive); upNext = pl().shuffle ? mix(all) : all; if (upNext.length === 1 && same(...upNext[0])) { audio.currentTime = 0; return audio.play(); } }
  if (upNext.length) jump(upNext[0], upNext.slice(1)); else if (!byItself) note("That's the end of the queue.");
}
function previous() { past = past.filter(alive); if (audio.currentTime > 3 || !past.length) { audio.currentTime = 0; return; } const x = past.pop(), was = [cur.s, cur.t], rest = [was, ...upNext]; jump(x, rest); past.pop(); }
const toggle = () => audio.paused ? audio.play() : audio.pause(); function unload() { audio.pause(); audio.removeAttribute("src"); cur = null; upNext = []; past = []; $("player").hidden = true; }
function tick() {
  if (until && audio.currentTime >= until) { until = 0; audio.pause(); }
  if (cur) { const d = cur.t.seconds, at = Math.min(d, audio.currentTime), k = $("seek"); k.max = d; k.value = at; k.style.setProperty("--p", at / d * 100 + "%"); k.setAttribute("aria-valuetext", `${clock(at)} of ${clock(d)}`); $("p-at").textContent = clock(at); $("p-end").textContent = clock(d); const b = $("play"); if (b) { b.querySelector("path").setAttribute("d", audio.paused ? P.play : P.pause); b.title = audio.paused ? "Play" : "Pause"; b.setAttribute("aria-label", b.title); } }
  drawWaves();
}
for (const e of ["timeupdate", "play", "pause", "seeked", "ended"]) audio.addEventListener(e, tick); audio.addEventListener("ended", () => { heard = false; next(true); });
let heard = true; audio.addEventListener("playing", () => { if (heard || !cur || !S.items.some(x => x.id === cur.s.id)) return; heard = true; api(`items/${cur.s.id}/did/played`, "POST").then(poll).catch(() => {}); });       // every time it starts from the top counts as a play
$("seek").oninput = e => { audio.currentTime = +e.target.value; };
addEventListener("keydown", e => { if (e.code === "Space" && cur && !e.target.closest("input,textarea,button,a,select,summary,dialog,video")) { e.preventDefault(); toggle(); } }); addEventListener("resize", () => { tick(); refresh(); });
const coverOf = s => { if (s.kind === "image" && s.takes[0]) return url(s, s.takes[0]); const c = S.items.find(i => i.kind === "image" && !i.trashed && i.takes[0] && i.title === s.title + " cover"); return c && url(c, c.takes[0]); };
const artwork = s => { const i = el("i", { className: "pic" }); i.style.background = coverOf(s) ? `center/cover url("${coverOf(s)}")` : paint(s.id); return i; };
function drawPlayer() {
  if (!cur) return; const { s, t } = cur, m = pl(), on = (pressed, more = {}) => ({ className: "ic " + (more.k || ""), aria: { label: more.label, pressed: !!pressed } });
  const pic = artwork(s); pic.id = "p-pic"; $("p-pic").replaceWith(pic); $("p-title").textContent = s.title; $("p-take").textContent = [s.takes.length > 1 && `Version ${t.n}`, s.about].filter(Boolean).join(" · ");
  $("p-main").replaceChildren(
    ic("shuffle", "Shuffle", () => { m.shuffle = !m.shuffle; V.player = m; saveView(); const i = isIn(context, [s, t]); upNext = m.shuffle ? mix(upNext) : upNext.sort((a, b) => isIn(context, a) - isIn(context, b)).filter(x => i < 0 || isIn(context, x) !== i); drawPlayer(); }, on(m.shuffle, { label: "Shuffle" })),
    ic("prev", "Previous", previous), ic("play", "Play", toggle, { id: "play", className: "ic big" }), ic("next", "Next", () => next()),
    ic(m.repeat === "one" ? "one" : "repeat", "Repeat", () => { m.repeat = { off: "all", all: "one", one: "off" }[m.repeat]; V.player = m; saveView(); drawPlayer(); }, on(m.repeat !== "off", { label: { off: "Repeat is off", all: "Repeating the queue", one: "Repeating this song" }[m.repeat] })));
  for (const b of $("p-main").children) b.title = b.getAttribute("aria-label");
  $("p-more").replaceChildren(ic("queue", "Queue", e => showQueue(e.currentTarget), { id: "p-queue" }), ...likes(s), ic("talk", "Notes", () => notes(cur.s), { className: "ic" + (s.notes ? " has" : "") }), ic("share", "Share", e => share(e.currentTarget, cur.s, cur.t)), ic("more", "More", e => songMenu(e.currentTarget, cur.s, cur.t)), ic(audio.muted || !audio.volume ? "mute" : "vol", "Volume", e => volume(e.currentTarget), { id: "p-vol" }), ic("info", "Song details", () => details(cur.s, cur.t)));
  tick(); drawQueue();
}
function volume(anchor) {
  const draw = () => { const n = ic(audio.muted || !audio.volume ? "mute" : "vol", "Volume", e => volume(e.currentTarget), { id: "p-vol" }); $("p-vol").replaceWith(n); store.set("volume", audio.volume); m.textContent = audio.muted ? "Unmute" : "Mute"; };
  const r = el("input", { type: "range", min: 0, max: 1, step: 0.02, value: audio.volume, aria: { label: "Volume" }, oninput() { audio.volume = +r.value; audio.muted = false; draw(); } }), m = btn(audio.muted ? "Unmute" : "Mute", () => { audio.muted = !audio.muted; draw(); }, { className: "pill" });
  pop(anchor, el("div", { className: "loud" }, r, m));
}
let queueBox = null;
const queueRow = (x, fn, drop) => el("div", { className: "entry" }, el("button", { type: "button", className: "pick queued", onclick: fn }, artwork(x[0]), el("span", { className: "what" }, el("strong", {}, x[0].title), el("span", {}, [x[0].takes.length > 1 && `Version ${x[1].n}`, x[0].about].filter(Boolean).join(" · ")))), drop && ic("x", `Take ${x[0].title} out of the queue`, drop));
function drawQueue() {
  if (!queueBox?.isConnected || !$("pop").matches(":popover-open") || !cur) return;
  queueBox.replaceChildren(el("div", { className: "row" }, el("h2", {}, "Queue"), ic("x", "Close", shut)), el("h3", {}, "Now playing"), queueRow([cur.s, cur.t], toggle), el("div", { className: "row" }, el("h3", {}, "Next up"), upNext.length > 0 && btn("Clear", () => { upNext = []; drawQueue(); }, { className: "quiet" })),
    ...(upNext.length ? upNext.slice(0, 100).map((x, i) => queueRow(x, () => jump(x, upNext.slice(i + 1)), () => { upNext = upNext.filter(y => y !== x); drawQueue(); })) : [el("p", {}, "Nothing is next. Add songs with Add to queue in a song's menu.")]));
}
function showQueue(anchor) { queueBox = el("div", { className: "queue" }); pop(anchor, queueBox); drawQueue(); pop(anchor, queueBox); }
function enqueue(s, t, first) { if (!cur) return start(s, t); first ? upNext.unshift([s, t]) : upNext.push([s, t]); if (isIn(context, [s, t]) < 0) context.push([s, t]); note(first ? `${s.title} plays next.` : `Added ${s.title} to the queue.`); drawQueue(); }
function radio(s, t) {                                // songs in your library that sound alike, by their style words
  const bag = x => new Set(`${x.settings.styles || ""} ${x.about}`.toLowerCase().match(/[\p{L}\d]{3,}/gu) || []), mine = bag(s), q = S.items.filter(x => x.id !== s.id && !x.trashed && !x.disliked && ["song", "audio"].includes(x.kind) && x.takes[0]?.seconds).map(x => [[...bag(x)].filter(w => mine.has(w)).length + (x.starred ? 0.5 : 0), x]).filter(x => x[0] >= 1).sort((a, b) => b[0] - a[0]).slice(0, 30).map(x => [x[1], x[1].takes[0]]);
  play(s, t); context = [[s, t], ...q]; upNext = pl().shuffle ? mix(q) : q; drawQueue(); note(q.length ? `Playing ${s.title} and ${q.length} more like it from your library.` : "No other songs in your library share its style yet.");
}

/* ---------------------------------------------------------------- metadata: what's written inside the downloaded files */
const TAGS = ["Track Title", "Artist Name", "Album Title", "Track Number", "Year", "Genre", "Production Studio", "Made With", "Comments", "Album Artist", "Songwriter", "Copyright", "ISRC"];
const GENRES = ["Acoustic", "Alternative", "Ambient", "Blues", "Children's Music", "Christian", "Classical", "Country", "Dance", "Electronic", "Folk", "Funk", "Gospel", "Hip-Hop", "Holiday", "House", "Indie", "Jazz", "Latin", "Lo-Fi", "Metal", "Pop", "Punk", "R&B", "Rap", "Reggae", "Rock", "Singer/Songwriter", "Soul", "Soundtrack", "Trap", "World"];
async function editTags(s) {
  const rows = el("div", { className: "tags" }), problem = el("p", { className: "msg", aria: { role: "alert" } }), said = el("p", { className: "sub", aria: { role: "status" } }), inputs = () => [...rows.querySelectorAll("input")];
  const move = e => { const all = inputs(), i = all.indexOf(e.target), own = e.target.classList.contains("name"), to = e.key === "Enter" || e.key === "ArrowDown" ? 1 : e.key === "ArrowUp" ? -1 : 0; if (!to || (e.key !== "Enter" && e.target.hasAttribute("list"))) return; e.preventDefault(); const same = all.filter(x => x.classList.contains("name") === own); (own && e.key === "Enter" ? all[i + 1] : same[same.indexOf(e.target) + to])?.focus(); };
  const row = (name, value = "") => { const v = el("input", { value, maxLength: 5000, autocomplete: "off", onkeydown: move, aria: { label: name || "Value" } }); if (name === "Genre") v.setAttribute("list", "genres"); if (name === "Year" || name === "Track Number") v.inputMode = "numeric";
    const known = TAGS.includes(name), k = known ? el("span", {}, name) : el("input", { className: "name", value: name, maxLength: 60, placeholder: "Tag name", onkeydown: move, oninput: () => v.setAttribute("aria-label", k.value || "Value"), aria: { label: "Tag name" } }), r = el("div", {}, k, v, ic("x", known ? `Clear ${name}` : "Remove this tag", () => { if (known) { v.value = ""; v.focus(); } else r.remove(); })); r.get = () => [known ? name : k.value.trim(), v.value.trim()]; return r; };
  const fill = t => rows.replaceChildren(...TAGS.map(k => row(k, t[k])), ...Object.keys(t).filter(k => !TAGS.includes(k)).map(k => row(k, t[k])));
  const read = () => { const out = {}; for (const r of rows.children) { const [k, v] = r.get(); if (!k && v) throw new Error("Give every tag a name."); if (v) { if (Object.keys(out).some(x => x.toLowerCase() === k.toLowerCase())) throw new Error(`${k} is in the list twice.`); out[k] = v; } } return out; }, guard = fn => async (...a) => { problem.textContent = said.textContent = ""; try { await fn(...a); } catch (e) { problem.textContent = e.message; } };
  const list = () => S.shelf.tags.map(x => ({ ...x, saved: null, text: (x.default ? "Used for everything new. " : "") + Object.values(x.fields).slice(0, 3).join(", ") }));
  const load = e => chooser(e.currentTarget, { list, empty: "No templates yet. Fill in the tags, then press Save.", remove: x => api(`shelf/tags/${x.id}`, "DELETE"), pick: x => { const own = {}; for (const r of rows.children) { const [k, v] = r.get(); if (["Track Title", "Track Number"].includes(k)) own[k] = v; } fill({ ...own, ...x.fields }); problem.textContent = ""; said.textContent = `Loaded "${x.title}".`; } });
  const store = e => { const at = e.currentTarget, n = el("input", { className: "find", maxLength: 60, placeholder: "Name of the template", aria: { label: "Name of the template" } }), go = guard(async () => { const title = n.value.trim(); if (!title) return n.focus(); shut(); await api("tag-templates", "POST", { title, tags: read() }); await poll(); said.textContent = `Saved the template "${title}".`; }); n.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); go(); } }; pop(at, el("p", {}, "The track title and number aren't saved in it, because every song has its own."), n, ...S.shelf.tags.map(x => action("again", `Replace "${x.title}"`, () => { n.value = x.title; go(); })), btn([icon("check"), "Save template"], go, { className: "do" })); };
  const first = e => pop(e.currentTarget, el("p", {}, "Fill in this template by itself for every new song, speech and sound."), ...S.shelf.tags.map(x => btn([icon(x.default ? "check" : "tag"), x.title], guard(async () => { shut(); await api(`tag-templates/${x.id}/default`, "POST", { on: true }); await poll(); said.textContent = `New songs start with "${x.title}".`; }), { className: "do" })), S.shelf.tags.some(x => x.default) ? btn([icon("x"), "None"], guard(async () => { shut(); await api(`tag-templates/${S.shelf.tags.find(x => x.default).id}/default`, "POST", { on: false }); await poll(); said.textContent = "New songs start without metadata."; }), { className: "do" }) : !S.shelf.tags.length && el("p", {}, "Save a template first."));
  const save = guard(async () => { await api(`items/${s.id}/tags`, "PUT", { tags: read() }); $("dialog").close("ok"); await poll(); note("Metadata saved. It's in every download of this song from now on."); });
  fill(s.tags && Object.keys(s.tags).length ? s.tags : {}); const title = inputs()[0];
  const done = dialog(true, el("h2", {}, `Metadata of "${s.title}"`), el("p", {}, "This is written inside the WAV, MP3 and master you download. Empty tags are left out, and nothing else is added."), s.engine === "voice" && el("p", {}, "The Voices engine also puts an inaudible mark in the sound, so it can be recognised as made by AI. That isn't metadata, and it stays."), el("datalist", { id: "genres" }, GENRES.map(value => el("option", { value }))), rows,
    el("div", { className: "chips wrap" }, btn([icon("plus"), "Add tag"], () => { const r = row(""); rows.append(r); r.querySelector("input").focus(); }, { className: "pill" }), btn("Use the song's name as title", () => { title.isConnected ? title.value = s.title : inputs()[0].value = s.title; }, { className: "pill" }), btn("Clear all", () => { fill({}); inputs()[0].focus(); }, { className: "pill" })),
    el("div", { className: "row tpl" }, el("strong", {}, "Template"), btn("Load", load, { className: "pill" }), btn("Save", store, { className: "pill" }), btn("Set default", first, { className: "pill" })), said, problem,
    el("div", { className: "end" }, btn("Cancel", () => $("dialog").close("")), btn("Save metadata", save, { className: "main" }))); title.focus(); await done;
}

/* ---------------------------------------------------------------- quick edits: always a new version */
async function change(s, t, what) { note("Working on it"); try { const { n } = await api(`items/${s.id}/takes/${t.n}/edit`, "POST", what); await poll(); const now = S.items.find(x => x.id === s.id), x = now?.takes.find(x => x.n === n); note(`Saved as version ${n}. The original is still there.`); if (x) start(now, x, 0); } catch (e) { note(""); tell("That didn't work", e.message); } }
async function changeSection(s, t, what) {
  const L = t.seconds; let a = 0, b = Math.min(L, what === "crop" ? L : 10); const two = v => Math.round(Math.max(0, Math.min(L, v)) * 10) / 10, c = el("canvas", { className: "region", aria: { label: "The song. Drag to choose a part, or set it below." } });
  const num = (k, name) => { const i = el("input", { type: "number", className: "field", min: 0, max: Math.ceil(L), step: 0.1, aria: { label: name } }); i.oninput = () => { k ? b = two(+i.value || 0) : a = two(+i.value || 0); paint(); }; return i; }, from = num(0, "From, in seconds"), to = num(1, "To, in seconds");
  const paint = () => { const w = c.clientWidth, h = c.clientHeight; if (!w) return; wave(c, t.peaks, 0, "", "#77747d"); const g = c.getContext("2d"), x = a / L * w, y = b / L * w; g.fillStyle = "rgb(255 145 77/.3)"; g.fillRect(x, 0, Math.max(2, y - x), h); g.fillStyle = "#ff914d"; g.fillRect(x, 0, 2, h); g.fillRect(y - 2, 0, 2, h); }, show = () => { from.value = two(a); to.value = two(b); paint(); };
  let anchor = null; const at = e => two(e.offsetX / c.clientWidth * L); c.onpointerdown = e => { anchor = at(e); c.setPointerCapture(e.pointerId); }; c.onpointermove = e => { if (anchor == null) return; const v = at(e); [a, b] = v < anchor ? [v, anchor] : [anchor, v]; show(); }; c.onpointerup = () => { anchor = null; };
  const p = dialog(true, el("h2", {}, what === "crop" ? `Crop "${s.title}"` : `Remove a section from "${s.title}"`), el("p", {}, what === "crop" ? "Drag over the part to keep. Everything else is left out." : "Drag over the part to take out. The rest is joined together."), c, el("div", { className: "two" }, el("label", {}, "From (seconds)", from), el("label", {}, "To (seconds)", to)), btn([icon("play"), "Hear this part"], () => { play(s, t, a / L); until = b; }, { className: "pill hear" }), ends(what === "crop" ? "Crop" : "Remove"));
  requestAnimationFrame(show); const ok = await p === "ok"; if (until) { until = 0; audio.pause(); } if (ok) change(s, t, { do: what, start: a, end: b });
}
async function changeSpeed(s, t) {
  const v = el("output", { className: "val" }, "100%"), r = el("input", { type: "range", min: 50, max: 200, step: 5, value: 100, className: "wide-range", aria: { label: "Speed" } }), k = el("input", { type: "checkbox", checked: true }), len = el("p", {}); const show = () => { v.textContent = r.value + "%"; len.textContent = `It will be ${clock(t.seconds / r.value * 100)} long.`; }; r.oninput = show; show();
  if (await dialog(false, el("h2", {}, `Change the speed of "${s.title}"`), el("div", { className: "row" }, r, v), len, el("label", { className: "check" }, k, el("span", {}, "Keep the pitch", el("small", {}, "Off: higher when faster and lower when slower, like a record."))), ends("Change speed")) === "ok" && +r.value !== 100) change(s, t, { do: "speed", speed: +r.value, keep_pitch: k.checked });
}
async function changeFade(s, t, what) {
  const max = Math.min(60, Math.floor(t.seconds)) || 1, i = el("input", { type: "number", className: "field", min: 0.5, max, step: 0.5, value: Math.min(what === "fade_in" ? 3 : 6, max), required: true, aria: { label: "Seconds" } });
  if (await dialog(false, el("h2", {}, what === "fade_in" ? "Fade in" : "Fade out"), el("label", {}, "How many seconds?", i), ends(what === "fade_in" ? "Fade in" : "Fade out")) === "ok") change(s, t, { do: what, seconds: +i.value });
}

/* ---------------------------------------------------------------- stems and MIDI */
const PAINT = { lead: "#a81c60", backing: "#c2500a", drums: "#8f7a00", bass: "#0a8f3d", guitar: "#0b5fc4", piano: "#5a35d6", percussion: "#7d8f00", strings: "#3f6fd6", synth: "#a63bd0", brass: "#b3541e", woodwinds: "#1b8a86", fx: "#6b6b78", other: "#56606e" };
let watching = null;
async function openStems(s0, t0) {
  const id = s0.id, n = t0.n, where = `items/${id}/takes/${n}/stems`, ready = S.setup.engines.ace.installed; let mode = "auto", one = "lead", many = [], problem = "", busy = "", solo = "", muted = new Set(), known = new Set(), at = {}, seen = "";
  let ctx = null, nodes = [], buffers = {}, playing = false, began = 0, from = 0; const box = el("div", { className: "stems" }), item = () => S.items.find(x => x.id === id), take = () => item()?.takes.find(x => x.n === n), L = t0.seconds;
  const parts = () => take()?.stems?.parts || [], keys = () => [...new Set(parts().map(p => p.key))], chosen = () => keys().map(k => { const all = parts().filter(p => p.key === k); return all.find(p => p.v === at[k]) || all.at(-1); });
  const label = k => k.startsWith("not-") ? `Everything but ${label(k.slice(4))}` : S.parts[k] || S.redrawn[k], now = () => playing ? Math.min(L, from + Math.max(0, ctx.currentTime - began)) : from;
  // all parts play in step with each other
  const loud = () => { for (const x of nodes) x.gain.gain.value = solo ? +(x.key === solo) : +(x.key !== "mix" && !muted.has(x.key)); };
  const halt = () => { from = now(); playing = false; for (const x of nodes) { x.node.onended = null; try { x.node.stop(); } catch {} } nodes = []; };
  async function go(pos = from >= L - 0.05 ? 0 : from) {
    halt(); from = pos; audio.pause(); ctx ??= new AudioContext(); await ctx.resume(); const want = [["mix", `/api/items/${id}/takes/${n}/file`], ...chosen().map(p => [p.key, `/api/${where}/${p.id}/play`])];
    if (want.some(w => !buffers[w[1]])) { busy = "Loading the parts"; draw(); try { await Promise.all(want.map(async w => { buffers[w[1]] ??= await ctx.decodeAudioData(await (await fetch(w[1])).arrayBuffer()); })); } catch { problem = "The parts couldn't be loaded."; } busy = ""; if (!box.isConnected) return; if (problem) return draw(); }
    if (!chosen().length) solo = "mix"; began = ctx.currentTime + 0.08; nodes = want.map(([key, u]) => { const node = ctx.createBufferSource(), gain = ctx.createGain(); node.buffer = buffers[u]; node.connect(gain).connect(ctx.destination); node.start(began, Math.min(from, node.buffer.duration)); return { key, node, gain }; });
    loud(); playing = true; draw(); frame();
  }
  const restart = () => playing ? go(now()) : draw();
  function frame() { if (!box.isConnected) return halt(); const p = now(); if (playing && p >= L) { halt(); from = 0; draw(); return; } for (const c of box.querySelectorAll("canvas")) wave(c, c._p, p / L, "rgb(0 0 0/.72)", "rgb(0 0 0/.38)"); const k = box.querySelector(".when"); if (k) k.textContent = `${clock(p)} / ${clock(L)}`; if (playing) requestAnimationFrame(frame); }
  async function fetchFile(url, what) { problem = ""; busy = what; draw(); try { const r = await fetch("/api/" + url); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "The file couldn't be made."); const name = /filename\*?=(?:utf-8'')?"?([^";]+)/i.exec(r.headers.get("content-disposition") || "")?.[1] || "download", u = URL.createObjectURL(await r.blob()), a = el("a", { href: u, download: decodeURIComponent(name) }); a.click(); setTimeout(() => URL.revokeObjectURL(u), 60000); } catch (e) { problem = e.message; } busy = ""; if (box.isConnected) draw(); }
  const kinds = (anchor, link) => pop(anchor, ...[["mp3", "MP3 audio", "Small files, fast download"], ["wav", "WAV audio", "Large files, best quality"], ["mid", "MIDI", "Notes for your own instruments. Takes a little longer"]].filter(k => k[0] !== "mp3" || S.ffmpeg).map(([k, name, about]) => el("div", { className: "entry" }, el("button", { type: "button", className: "pick", onclick() { shut(); fetchFile(link(k), k === "mid" ? "Writing the MIDI" : "Getting the file ready"); } }, el("strong", {}, name), el("span", {}, about)))));
  const extract = async () => { problem = ""; const want = mode === "auto" ? [] : mode === "mix" ? [one] : many; try { await api(where, "POST", { want, rest: mode === "mix" }); at = {}; await poll(); } catch (e) { problem = e.message; } draw(); };
  const row = (key, name, peaks, color, ...tools) => { const c = el("canvas", { onclick: e => go(e.offsetX / c.clientWidth * L), aria: { label: `${name}. Click to play from there` } }); c._p = peaks; c.style.background = color; const mute = key !== "mix" && btn(icon(muted.has(key) ? "mute" : "vol"), () => { muted.has(key) ? muted.delete(key) : muted.add(key); loud(); draw(); }, { className: "mute", title: muted.has(key) ? `Turn ${name} on` : `Mute ${name}`, aria: { label: `Mute ${name}`, pressed: muted.has(key) } }); if (mute && !muted.has(key)) mute.style.background = color;
    return el("div", { className: "stem" + ((solo ? solo !== key : muted.has(key) || key === "mix" && playing) ? " quiet-row" : "") }, el("div", { className: "row" }, el("strong", {}, name), ...tools), el("div", { className: "lane" }, el("div", { className: "keys" }, mute, btn("S", () => { solo = solo === key ? "" : key; loud(); draw(); }, { className: "solo", title: `Hear only ${name}`, aria: { label: `Solo ${name}`, pressed: solo === key } })), c)); };
  function draw() {
    const s = item(), t = take(); if (!s || !t) return $("dialog").close(); const st = t.stems || {}, working = busyNow(st), list = chosen(), scroll = box.querySelector(".tracks")?.scrollTop || 0; seen = JSON.stringify([st.status, parts().map(p => [p.id, p.like])]);
    for (const p of list) if (!known.has(p.key)) { known.add(p.key); if (p.key.startsWith("not-")) muted.add(p.key); }        // together with the other parts it would sound twice
    const pickOne = btn([label(one), icon("down")], e => chooser(e.currentTarget, { list: () => Object.entries(S.parts).map(([k, title]) => ({ k, title, text: "" })), empty: "", pick: x => { one = x.k; draw(); } }), { className: "pill" });
    const pickMany = btn([icon("plus"), "Add instrument"], e => chooser(e.currentTarget, { list: () => Object.entries({ ...S.parts, ...S.redrawn }).filter(([k]) => !many.includes(k)).map(([k, title]) => ({ k, title, text: S.redrawn[k] ? ready ? "Played again by the Fast engine" : "Needs the Fast engine" : "" })), empty: "That's all of them.", find: "Search for an instrument", pick: x => { if (S.redrawn[x.k] && !ready) { problem = `${x.title} needs the Fast engine. Install it from the Songs page first.`; return draw(); } problem = ""; many.push(x.k); draw(); } }), { className: "pill" });
    const how = { auto: el("p", {}, `Finds up to ${Object.keys(S.parts).length} parts: ${Object.values(S.parts).join(", ")}.`), mix: el("div", { className: "chips wrap" }, pickOne, el("span", {}, "+"), el("span", { className: "chip in" }, `Everything but ${label(one)}`)), more: el("div", { className: "chips wrap" }, many.map(k => btn([label(k), icon("x")], () => { many = many.filter(y => y !== k); draw(); }, { className: "chip", title: `Take out ${label(k)}` })), pickMany) }[mode];
    box.replaceChildren(el("div", { className: "row" }, el("h2", {}, "Extract Stems and MIDI"), ic("x", "Close", () => $("dialog").close())),
      el("div", { className: "well" }, el("div", { className: "row" }, artwork(s), el("div", { className: "what" }, el("strong", {}, s.title), el("span", {}, s.about))), row("mix", "Full Song", t.peaks, "#6c6a73"),
        el("div", { className: "ways" }, [["auto", "Auto split"], ["mix", "Split from mix"], ["more", "Advanced split"]].map(([k, name]) => btn(name, () => { mode = k; problem = ""; draw(); }, { aria: { pressed: mode === k } }))),
        el("div", { className: "row" }, how, working ? btn("Stop", () => act(() => api(where + "/stop", "POST")), { className: "pill" }) : btn("Extract", extract, { className: "extract", disabled: !S.can_split && !(mode === "more" && many.length && many.every(k => S.redrawn[k])) || mode === "more" && !many.length })),
        mode === "more" && many.some(k => S.redrawn[k]) && el("p", {}, "Percussion, strings, synth, brass, woodwinds and effects are played again by the Fast engine while it listens to the song. They can differ from the original."),
        working ? progress(s, t, "split") : !S.can_split ? el("p", { className: "msg" }, "Stem splitting is installed together with the first song engine. Install Fast, Composer or Classic first.") : list.length > 0 && el("p", {}, "This song already has stems. Extracting again adds new versions and keeps these."),
        (problem || st.status === "failed" && st.message) && el("p", { className: "msg" }, problem || st.message)),
      list.length > 0 && el("div", { className: "well tracks" }, list.map(p => { const all = parts().filter(x => x.key === p.key); return row(p.key, p.name, p.peaks, PAINT[p.key] || "#4d5560",
        all.length > 1 && el("div", { className: "seg" }, all.map(x => btn(String(x.v), () => { at[p.key] = x.v; restart(); }, { title: `Version ${x.v}`, aria: { pressed: x === p } }))), el("span", { className: "push" }),
        ...[[1, "Like"], [-1, "Dislike"]].map(([v, name]) => ic("up", `${name} ${p.name}`, () => act(async () => { await api(`${where}/${p.id}`, "PATCH", { like: p.like === v ? 0 : v }); }), { className: `ic star ${v < 0 ? "disliked" : ""}`, aria: { label: `${name} ${p.name}`, pressed: p.like === v } })),
        ic("get", `Download ${p.name}`, e => kinds(e.currentTarget, k => `${where}/${p.id}/${k}`)),
        !p.redrawn && !p.key.startsWith("not-") && ic("dots", `More for ${p.name}`, e => pop(e.currentTarget, action("mute", `Get the mix without ${p.name}`, () => fetchFile(`${where}/${p.id}/without`, "Making the mix"))))); })) || "",
      el("div", { className: "row foot" }, ic(playing ? "pause" : "play", playing ? "Pause" : "Play the parts together", () => { if (playing) { halt(); draw(); } else go(); }, { className: "ic big" }), el("span", { className: "when" }), el("span", { className: "sub push" }, busy), list.length > 0 && btn(["Download all", icon("down")], e => kinds(e.currentTarget, k => `items/${id}/takes/${n}/parts/${k}?ids=${chosen().map(p => p.id).join(",")}`), { className: "pill" })));
    const l = box.querySelector(".tracks"); if (l) l.scrollTop = scroll; drawProgress(); requestAnimationFrame(frame);
  }
  const closed = dialog(true, box); draw(); watching = () => { const st = take()?.stems || {}; if (JSON.stringify([st.status, parts().map(p => [p.id, p.like])]) !== seen) { if (playing) restart(); else draw(); } };
  await closed; watching = null; halt(); ctx?.close(); buffers = {};
}

/* ---------------------------------------------------------------- one song: menu, share, notes, details, trash */
async function notes(s) { const i = el("textarea", { className: "field notes", value: s.notes || "", maxLength: 8000, placeholder: "What works, what to fix, who it's for", aria: { label: "Notes" } }), p = dialog(false, el("h2", {}, `Notes on "${s.title}"`), i, ends("Save notes")); i.focus(); if (await p === "ok") act(async () => { await api("items/" + s.id, "PATCH", { notes: i.value.trim() }); note("Notes saved."); }); }
function details(s, t) {
  const x = s.settings, rows = [["Made", new Date(s.created * 1000).toLocaleString(undefined, { dateStyle: "long", timeStyle: "short" })], ["Engine", ENGINE[s.engine]], ["Playlist", s.workspace], ["Length", t?.seconds && clock(t.seconds)], ["Version", s.takes.length > 1 && t && `${t.n} of ${s.takes.length}`], ["Style", x.styles || x.sound || x.prompt || x.tone], ["Left out", x.exclude], ["Sung by", x.singer && `${x.singer_title}, strength ${x.singer_strength}%`], ["Tempo", x.bpm && `${x.bpm} BPM`], ["Key", x.key], ["Played", `${s.plays || 0} ${s.plays === 1 ? "time" : "times"}`], ["Last played", s.played && new Date(s.played * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })], ["Edit", t?.how], ["Seed", t?.seed]].filter(r => r[1] || (r[0] === "Seed" && r[1] === 0));
  dialog(false, el("div", { className: "row" }, artwork(s), el("h2", {}, s.title)), el("dl", {}, rows.map(([k, v]) => [el("dt", {}, k), el("dd", {}, String(v))])), ...(x.lyrics || x.script ? [el("pre", {}, x.lyrics || x.script)] : []), ...(s.notes ? [el("h3", {}, "Notes"), el("pre", {}, s.notes)] : []), ends("Close", ""));
}
const words1 = s => [s.title, s.settings.styles, s.settings.lyrics || s.settings.script].filter(Boolean).join("\n\n");
function share(anchor, s, t) {
  const kind = S.ffmpeg ? "mp3" : "wav", type = kind === "mp3" ? "audio/mpeg" : "audio/wav"; let can = false; try { can = navigator.canShare?.({ files: [new File(["x"], "x." + kind, { type })] }); } catch {}
  const send = async () => { note("Getting the file ready"); try { const r = await fetch(dl(s, t, kind) + "?sharing=true"); if (!r.ok) throw new Error("The file couldn't be made."); const data = { title: s.title, files: [new File([await r.blob()], `${s.title.replace(/[^\p{L}\d ._-]/gu, "") || "song"}.${kind}`, { type })] }; note(""); const did = () => api(`items/${s.id}/did/shared`, "POST").catch(() => {}); try { await navigator.share(data); did(); } catch (e) { if (e.name === "NotAllowedError" && await ask("Ready to share", `"${s.title}" is ready.`, "Share it")) { await navigator.share(data); did(); } else if (e.name !== "AbortError" && e.name !== "NotAllowedError") throw e; } } catch (e) { if (e.name !== "AbortError") tell("That didn't work", e.message); } };
  pop(anchor, el("p", {}, "Your songs are private, so there's no public link. Send the song itself."), can && action("share", `Send the ${kind.toUpperCase()} to an app or person`, send), grab("get", `Download the ${kind.toUpperCase()} to send`, dl(s, t, kind) + "?sharing=true", () => api(`items/${s.id}/did/shared`, "POST").catch(() => {})), action("file", "Copy the title, style and words", async () => { try { await navigator.clipboard.writeText(words1(s)); note("Copied."); } catch { tell("That didn't work", "Your browser didn't allow copying."); } }));
}
const grab = (i, name, href, fn) => el("a", { className: "do", href, download: "", onclick: () => { fn?.(); setTimeout(shut); } }, icon(i), name);
function trash(list) { act(async () => { for (const s of list) await api("items/" + s.id, "PATCH", { trashed: true }); list.forEach(s => picked.delete(s.id)); note(`Moved ${list.length === 1 ? list[0].title : many(list.length)} to the trash.`); }); }
async function destroy(list) { if (await ask(list.length === 1 ? `Delete "${list[0].title}" forever?` : `Delete ${many(list.length)} forever?`, "Every version and everything made from it is deleted from this computer. This can't be undone.", "Delete forever")) act(async () => { for (const s of list) await api("items/" + s.id, "DELETE"); }); }
function songMenu(anchor, s, t) {
  const sound = !!t?.seconds, can = ["song", "audio"].includes(s.kind) && sound, f = t?.finish || {}, from = s.settings.source && sourceOf(s.settings.source), page = s.settings.mode ? "remake" : s.kind, top = () => songMenu(anchor, s, t);
  const more = (i, name, ...kids) => { kids = kids.filter(Boolean); return kids.some(k => k.tagName !== "HR") && btn([icon(i), el("span", {}, name), icon("side")], () => pop(anchor, btn([icon("side"), name], top, { className: "do back" }), ...kids), { className: "do tick" }); }, line = () => el("hr");
  const remake = mode => { goRemake(s, t); D.remake.mode = mode; touched(); draw(); }, music = sound && s.kind !== "speech";
  pop(anchor, ...[
    s.takes.length > 1 && more("note", `Version ${t.n} of ${s.takes.length}`, ...s.takes.map(x => btn([icon(x === t ? "check" : "note"), `Version ${x.n}${x.how ? `: ${x.how}` : ""}`], () => songMenu(anchor, s, x), { className: "do" }))),
    more("again", "Remake", sound && s.kind !== "speech" && action("again", "Remake this", () => goRemake(s, t)), page in DEFAULTS && Object.keys(s.settings).length > 0 && action("note", "Use its settings again", async () => { if (await ask("Replace what's on the page?", `The page will be filled with everything used for "${s.title}".`, "Replace")) reuse(s); }), from && action("play", "Compare with the original", () => compare(s, t, from))),
    more("pen", "Edit", music && action("words", "Edit lyrics", () => { remake("cover"); $("lyrics")?.focus(); }), music && action("longer", "Extend", () => remake("extend")), can && S.can_sing && action("mic", "Change the voice", () => remake("voice")), sound && action("cut", "Crop", () => changeSection(s, t, "crop")), sound && action("cut", "Remove section", () => changeSection(s, t, "remove")), sound && action("flip", "Reverse", () => change(s, t, { do: "reverse" })), sound && action("speed", "Adjust speed", () => changeSpeed(s, t)), sound && action("fadein", "Fade in", () => changeFade(s, t, "fade_in")), sound && action("fadeout", "Fade out", () => changeFade(s, t, "fade_out")), music && action("swap", "Replace section", () => remake("section")), music && action("stems", "Get stems and MIDI", () => openStems(s, t)), can && !busyNow(f) && action("wand", "Remaster", () => act(async () => { await api(`items/${s.id}/takes/${t.n}/finish`, "POST", { split: false, midi: false, master: true }); note("Remastering. It will be under Download, Master."); })), line(),
      action("pen", "Rename", async () => { const n = await askName("Rename", s.title, "Save", 120); if (n && n !== s.title) act(() => api("items/" + s.id, "PATCH", { title: n })); }), t?.score && action("note", "Edit score", () => editScore(s, t)), can && !busyNow(f) && action("wand", f.status === "done" ? "Finish again" : "Finish", () => finish(s, t))),
    line(), sound && btn([icon("share"), "Share"], () => share(anchor, s, t), { className: "do" }),
    can && more("pic", "Create visual", action("pic", "Cover art", () => coverArt(s)), action("play", "Music video", () => musicVideo(s, t))),
    t && more("get", "Download", ...(sound ? [grab("get", "WAV", dl(s, t, "wav")), S.ffmpeg && grab("get", "MP3", dl(s, t, "mp3")), f.master && grab("get", "Master", dl(s, t, "master")), f.zip && grab("get", f.split ? "Stems and MIDI" : "Finished track", dl(s, t, "zip")), t.score && grab("get", "Score MIDI", dl(s, t, "mid"))] : [grab("get", s.kind === "video" ? "MP4" : "PNG", dl(s, t, s.kind === "video" ? "mp4" : "png"))])),
    action("talk", s.notes ? "Edit notes" : "Add notes", () => notes(s)), sound && action("tag", "Metadata editor", () => editTags(s)), action("info", s.kind === "song" ? "Song details" : "Details", () => details(s, t)), lib().look !== "wave" && !opened.has(s.id) && action("big", "Show all its controls", () => { opened.add(s.id); drawItems(); }),
    line(), sound && action("play", "Play next", () => enqueue(s, t, true)), sound && action("queue", "Add to queue", () => enqueue(s, t)), btn([icon("plus"), "Add to playlist"], () => moveMenu(anchor, [s.id]), { className: "do" }), sound && btn([icon("album"), "Add to album"], () => moveMenu(anchor, [s.id], true), { className: "do" }), can && action("radio", "Song radio", () => radio(s, t)),
    line(), action("trash", "Move to trash", () => trash([s])),
  ].filter(Boolean));
}
$("bin").append(icon("trash")); $("bin").onclick = () => { picked.clear(); setLib({ trash: !lib().trash }); };

/* ---------------------------------------------------------------- finish, about, quit */
async function finish(s, t) {
  const c = (on, name, info, disabled) => el("label", { className: "check" }, el("input", { type: "checkbox", checked: on, disabled }), el("span", {}, name, el("small", {}, info)));
  const split = c(S.can_split, "Split into stems", S.can_split ? "Vocals, drums, bass and other, as separate tracks." : "Stem splitting isn't installed.", !S.can_split), midi = c(true, "Make MIDI", "Notes for each track, to use with your own instruments."), master = c(true, "Mix and master", S.ffmpeg ? "One finished song at streaming loudness." : "FFmpeg isn't installed, so this only evens out the level.");
  const v = el("output", { className: "val" }, "40%"), r = el("input", { type: "range", className: "ticks", min: 0, max: 100, step: 5, value: 40, aria: { label: "Cleanup strength" } }); r.oninput = () => v.textContent = r.value + "%"; const on = x => x.querySelector("input").checked;
  if (await dialog(false, el("h2", {}, `Finish "${s.title}"`), el("p", {}, "It's cleaned up first, then:"), split, midi, master, opt("Cleanup strength", "", r, v), ends("Finish it")) === "ok") act(() => api(`items/${s.id}/takes/${t.n}/finish`, "POST", { split: on(split), midi: on(midi), master: on(master), strength: +r.value }));
}
let gone = false;
const aboutProgram = () => { const pre = el("pre"); const d = el("details", {}, el("summary", {}, "Open source licenses"), pre); d.ontoggle = async () => { if (!pre.textContent) pre.textContent = (await api("licenses")).text; }; dialog(false, el("h2", {}, "Hyphenated Music Studio"), el("p", {}, `Version ${S.version}. ${S.hosted ? "Runs on your own server." : "Runs on this computer only."}`), el("p", {}, "Everything is saved in ", el("code", {}, S.folder)), d, ends("Close", "")); };
const signOut = async () => { gone = true; unload(); await api("logout", "POST").catch(() => {}); location.replace("/login"); };
const quit = async () => {
  if (!await ask("Quit Hyphenated Music Studio?", S.now || S.setup?.installing ? "Work in progress will stop. Finished work is safe." : "Everything is saved. Open it again from the desktop icon.", "Quit")) return;
  gone = true; unload(); await api("quit", "POST").catch(() => {}); window.close(); document.querySelector("main").replaceChildren(el("p", { className: "empty" }, "The program has closed. You can close this window."));
};

/* ---------------------------------------------------------------- the menu on the left, and you */
const goPage = x => { V.page = x; saveView(); draw(); drawItems(); };
const NEWS = ["Custom voices: choose whose voice sings, in every kind of song and remake, and how strong it is. Change the voice does it for songs you already have.", "The Fast engine works after about half of its download. The rest follows while you make songs.", "A download that breaks off goes on where it stopped, and a stuck one starts a new connection by itself.", "Metadata editor: write the artist, album, studio and anything else into your downloads, with templates. Nothing is added by itself.", "A chart shows how far each engine's download is and how long it still takes. Pick several and they install one after another.", "Edit, stems and MIDI are in every song's menu, and every play is counted.", "Your library has its own page, with playlists and albums.", "Liked Songs, Recently Played, Downloaded and the others fill themselves.", "Like or dislike a song, then sort and filter by it.", "A new player: queue, shuffle, repeat, notes, share and song radio.", "Songs go to a trash first, so you can bring them back.", "Your settings are kept when you update, and engines only download what changed.", "The Fast engine stays loaded after a song, so the next one starts sooner."];
const helpPage = () => dialog(false, el("h2", {}, "Help"), el("dl", {}, [["Make a song", "Create, Songs. Type a style and words, or start from an idea. Then press Create songs."], ["Remake a song", "Choose Remake under any song, or add your own recording."], ...(S.can_sing ? [["Sing in your own voice", "Under Custom voice, record or upload 10 to 30 seconds of one person, without music. Save it to use it again. Voice strength sets how hard it tries to sound like it."]] : []), ["First time", "Each kind of engine is installed once from its own tab. After that it works offline."], ["It ran out of memory", "Close games and other heavy programs, choose 1 version and a shorter song."], ["Update the program", "Download the ZIP again and open INSTALL HYPHENATED MUSIC STUDIO. Everything you made and downloaded stays."]].map(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])), ends("Close", ""));
const myTaste = () => { const t = taste(), n = S.items.filter(s => s.starred && !s.trashed).length; dialog(false, el("h2", {}, "My taste"), el("p", {}, t.length ? `From the ${many(n)} you liked, these styles come up most:` : "Like some songs and the styles you like most show up here."), t.length ? el("div", { className: "chips wrap" }, t.map(x => el("span", { className: "chip in" }, x))) : "", el("p", {}, "Turn on Personalize under Songs to add them to new songs."), ends("Close", "")); };
function drawRail() {
  if (!["create", "library"].includes(V.page)) V.page = "create"; document.body.dataset.page = V.page;
  const place = (k, i, name) => btn([icon(i), el("span", {}, name)], () => { if (k === "library") { $("search").value = ""; Object.assign(lib(), { list: "", trash: false }); } goPage(k); }, { className: "place", title: name, aria: { current: V.page === k ? "page" : "false" } });
  $("places").replaceChildren(place("create", "song", "Create"), place("library", "shelf", "Library"));
  const me = el("i", { className: "disc" }); me.style.background = paint(V.name || "You");
  $("me").replaceChildren(btn([me, el("span", {}, V.name || "You"), icon("dots")], e => pop(e.currentTarget, action("pen", "Edit your name", async () => { const n = await askName("Your name", V.name || "", "Save", 40); if (n) { V.name = n; saveView(); drawRail(); drawItems(); } }), action("up", "My taste", myTaste), action("shelf", "My library", () => { Object.assign(lib(), { list: "", trash: false }); goPage("library"); }), S.hosted ? action("pause", "Sign out", signOut) : action("pause", "Quit", quit)), { className: "place", title: "You" }),
    btn([icon("dots"), el("span", {}, "More")], e => pop(e.currentTarget, action("star", "What's new?", () => dialog(false, el("h2", {}, `New in version ${S.version}`), el("ul", {}, NEWS.slice(S.can_sing ? 0 : 1).map(x => el("li", {}, x))), ends("Close", ""))), action("talk", "Help", helpPage), action("info", "About", aboutProgram)), { className: "place", id: "more", title: "More" }));
}
$("add").append(icon("plus"), "Upload audio"); $("add").onclick = () => upload("audio/*");
$("search").oninput = drawItems;

/* ---------------------------------------------------------------- keep up with the server */
let timer, first = true;
async function poll() {
  clearTimeout(timer); if (gone) return;
  try {
    const d = await api("state?rev=" + (S.rev || 0)); if (!d.items) d.items = S.items; const fresh = d.rev !== S.rev, had = JSON.stringify([S.now?.song, S.setup?.installing]); S = d; if (fresh && cur) { const now = S.items.find(x => x.id === cur.s.id); if (!now || now.trashed) unload(); else { cur.s = now; drawPlayer(); } }
    const start = first; if (first) { await loadSettings(); first = false; draw(); } else { drawSetup(); if (had !== JSON.stringify([S.now?.song, S.setup.installing])) drawBar(); }
    helped(); fresh || start ? drawItems() : drawProgress(); if (fresh) watching?.(); if (/^The studio (isn|can)/.test($("note").textContent)) note("");
  } catch (e) { if (e instanceof TypeError && !/fetch|network/i.test(e.message)) console.error(e); note(S.hosted ? "The studio can't be reached right now. This page keeps trying." : "The studio isn't running anymore. Open it again with its desktop icon, and leave its black window open while you work. Your finished songs are safe.", true); }
  clearTimeout(timer); timer = setTimeout(poll, S.now || S.setup?.installing ? 1000 : 3000);
}
poll();
}
