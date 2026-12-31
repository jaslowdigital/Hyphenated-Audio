"use strict";
{
/* ---------------------------------------------------------------- small helpers */
const $ = id => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const { aria, ...p } = props, n = Object.assign(document.createElement(tag), p); for (const k in aria || {}) n.setAttribute(k === "role" ? k : "aria-" + k, aria[k]); n.append(...kids.flat(Infinity).filter(k => k != null && k !== false)); return n; };
const btn = (text, onclick, more = {}) => el("button", { type: "button", onclick, ...more }, text);
const clock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const ago = t => { const d = (Date.now() / 1000 - t) / 86400; return d < 1 ? "Today" : d < 30 ? `${Math.floor(d)}d` : d < 365 ? `${Math.floor(d / 30)}mo` : `${Math.floor(d / 365)}y`; };
const P = {
  play: "M7 4.5v15l12-7.5z", pause: "M6 5h4.5v14H6zM13.5 5H18v14h-4.5z", down: "M6 9l6 6 6-6", plus: "M12 5v14M5 12h14", trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5",
  save: "M7 4h10v16l-5-4-5 4z", shelf: "M5 4v16M9.5 4v16M14 4v16M17 4.5l3.5 15", big: "M9 4H4v5M15 20h5v-5M4 4l6 6M20 20l-6-6", info: "M12 3a9 9 0 100 18 9 9 0 000-18zM12 11v5M12 7.6v.2",
  wand: "M4 20L15 9M14 4v3M19 9h3M17.5 6.5l2-2M10 5l1 1M18 13l1 1", again: "M20 11a8 8 0 00-14.5-4L4 9M4 4v5h5M4 13a8 8 0 0014.5 4l1.5-2M20 20v-5h-5", note: "M9 18V5l11-2v13M9 18a3 3 0 11-6 0 3 3 0 016 0zM20 16a3 3 0 11-6 0 3 3 0 016 0z",
  folder: "M3 6h6l2 2h10v11H3z", dots: "M5 12h.01M12 12h.01M19 12h.01", star: "M12 3.5l2.6 5.6 6.1.7-4.5 4.2 1.2 6-5.4-3-5.4 3 1.2-6L3.3 9.8l6.1-.7z", pic: "M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15.5 9h.01", mic: "M12 3a3 3 0 013 3v5a3 3 0 01-6 0V6a3 3 0 013-3zM5 11a7 7 0 0014 0M12 18v3", file: "M12 15V4M8 8l4-4 4 4M4 15v5h16v-5", ear: "M7 9a5 5 0 0110 0c0 4-4 4-4 8a3 3 0 01-5.5 1.6M10 9.5a2 2 0 014 0c0 1.5-1.5 2-1.5 3", stop: "M7 7h10v10H7z",
};
const icon = name => { const NS = "http://www.w3.org/2000/svg", s = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); if (name === "play" || name === "pause") s.setAttribute("class", "solid"); if (name === "dots") s.style.strokeWidth = 3; p.setAttribute("d", P[name]); s.append(p); return s; };
const ic = (name, label, onclick, more) => el("button", { type: "button", className: "ic", title: label, aria: { label }, onclick, ...more }, icon(name));
async function api(path, method = "GET", body, raw) {
  const r = await fetch("/api/" + path, { method, headers: body && !raw ? { "Content-Type": "application/json" } : {}, body: raw ? body : body && JSON.stringify(body) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : Array.isArray(d.detail) ? d.detail.map(e => e.msg).join(" ") : "Something went wrong.");
  return d;
}
const store = { get(k, d) { try { return JSON.parse(localStorage[k]) ?? d; } catch { return d; } }, set(k, v) { try { localStorage[k] = JSON.stringify(v); } catch {} } };

/* ---------------------------------------------------------------- dialogs and pop-ups */
function dialog(big, ...kids) {
  const d = $("dialog"); if (d.open) d.close(); d.className = big ? "big" : ""; $("dialog-form").replaceChildren(...kids); d.returnValue = ""; d.showModal();
  return new Promise(res => d.addEventListener("close", () => res(d.returnValue), { once: true }));
}
const ends = (ok, cancel = "Cancel") => el("div", { className: "end" }, cancel && el("button", { value: "", formNoValidate: true }, cancel), el("button", { value: "ok", className: "main" }, ok));
const ask = async (title, text, ok, cancel) => await dialog(false, el("h2", {}, title), el("p", {}, text), ends(ok, cancel)) === "ok";
const tell = (title, text) => ask(title, text, "OK", "");
async function askName(title, value, ok = "Save") {
  const i = el("input", { className: "field", value, maxLength: 80, required: true, aria: { label: "Name" } });
  const cancel = el("button", { type: "button", onclick: () => $("dialog").close("") }, "Cancel");
  const p = dialog(false, el("h2", {}, title), i, el("div", { className: "end" }, cancel, el("button", { value: "ok", className: "main" }, ok))); i.select();
  return await p === "ok" ? i.value.trim() : "";
}
function pop(anchor, ...kids) {
  const p = $("pop"); p.hidePopover(); p.replaceChildren(...kids); p.showPopover();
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
  song: { model: "ace", idea: "", lyrics: "", styles: "", exclude: "", voice: "", gender: "", language: "", bpm: "", key: "", reference: "", composing: "full", turbo: true, score: "", scored: "", finish: false, personalize: false, custom: false, seconds: 180, max_mode: false, weirdness: 50, influence: 50, variety: "off", versions: 2, seed: "", title: "", workspace: "" },
  remake: { model: "ace", keep: "high", mode: "cover", source: "", lyrics: "", styles: "", exclude: "", gender: "", language: "", max_mode: false, finish: false, closeness: 60, start: 0, end: 0, change: 50, where: "end", longer: 30, instrument: "drums", band: ["drums", "bass", "guitar"], mix: true, versions: 2, seed: "", title: "", workspace: "" },
  speech: { model: "speech", voice: "0e4ab6ec", voice_name: "", sample: "", sample_from: "", denoise: false, allowed: false, wanted: "", joy: 0, tenderness: 0, sadness: 0, excitement: 0, speed: 100, enhance: false, script: "", tone: "", gender: "", background: false, music: "", music_level: 35, variety: "normal", versions: 1, seed: "", title: "", workspace: "" },
  sound: { sound: "", type: "one-shot", bpm: "", key: "", exclude: "", seconds: 0, influence: 50, versions: 2, seed: "", title: "", workspace: "" },
  image: { prompt: "", look: "", character: "", aspect: "1:1", versions: 1, seed: "", title: "", workspace: "" },
  video: { prompt: "", look: "", character: "", aspect: "9:16", resolution: "480p", seconds: 5, start: "", music: "", music_from: "", exclude: "", versions: 1, seed: "", title: "", workspace: "" },
};
const OPTIONS = { song: ["language", "bpm", "key", "reference", "composing", "turbo", "score", "finish", "exclude", "voice", "gender", "personalize", "custom", "seconds", "max_mode", "weirdness", "influence", "variety", "versions", "seed"] };
const D = {}; { const old = store.get("drafts", {}); for (const k in DEFAULTS) D[k] = { ...structuredClone(DEFAULTS[k]), ...old[k] }; if (!store.get("drafts")) Object.assign(D.song, { lyrics: EXAMPLE, styles: "soul, warm piano, upright bass, nostalgic, mid tempo", title: "Porch Light" }); }
const V = { tab: "Songs", simple: false, visual: "video", closed: {}, ...store.get("view", {}) };
const kindNow = () => ({ Songs: "song", Remake: "remake", Speech: "speech", Sounds: "sound" })[V.tab] || V.visual;
const engineOf = k => k === "song" ? D.song.model : k === "remake" ? (D.remake.mode === "cover" ? D.remake.model : "ace") : k === "speech" ? D.speech.model : k, engineNow = () => engineOf(kindNow());
const saveView = () => store.set("view", V);
let saveTimer; const touched = () => { clearTimeout(saveTimer); saveTimer = setTimeout(() => store.set("drafts", D), 250); refresh(); };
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
const reset = () => ic("trash", "Reset these options", () => { const k = kindNow(), keepThese = ["model", "voice", "voice_name", "sample", "sample_from", "allowed", "wanted", "idea", "score", "scored", "mode", "source", "end", "lyrics", "styles", "script", "tone", "sound", "prompt", "title", "workspace", "start"]; for (const o in DEFAULTS[k]) if (!keepThese.includes(o)) D[k][o] = DEFAULTS[k][o]; touched(); draw(); });
function clearBtn(k, what) { const b = ic("trash", `Clear ${what}`, () => { D[kindNow()][k] = ""; touched(); draw(); }); const f = () => b.disabled = !D[kindNow()][k]; f(); refreshers.push(f); return b; }
function saveBtn(k, name, title) { const b = ic("save", title, () => { const v = D[kindNow()][k]; keep(name, title, (k === "lyrics" && D[kindNow()].title) || v.replace(/\[[^\]]*\]/g, "").trim().split("\n")[0], v); }); const f = () => b.disabled = !D[kindNow()][k].trim(); f(); refreshers.push(f); return b; }
function ending() {
  const d = D[kindNow()], w = S.shelf.workspaces.map(x => x.title), t = el("input", { placeholder: "Title (optional)", value: d.title, maxLength: 120, aria: { label: "Title" } }); t.oninput = () => set("title", t.value);
  if (d.workspace && !w.includes(d.workspace)) d.workspace = "";
  const s = btn(d.workspace || "Select workspace", () => chooser(s, { list: () => S.shelf.workspaces, empty: "No workspaces yet. Make one to group songs, such as an album.", pick: x => { set("workspace", x.title); s.textContent = x.title; }, remove: x => api("shelf/workspaces/" + x.id, "DELETE"),
    extra: [action("plus", "New workspace", async () => { const n = await askName("New workspace", "", "Create"); if (n) act(async () => { await api("shelf/workspaces", "POST", { title: n }); set("workspace", n); s.textContent = n; }); }), d.workspace && action("folder", "No workspace", () => { set("workspace", ""); s.textContent = "Select workspace"; })].filter(Boolean) }), { className: "chip" });
  return el("section", { className: "card" }, el("div", { className: "line" }, icon("note"), t), el("div", { className: "line" }, icon("folder"), el("span", { className: "name" }, "Save to"), s));
}
const media = kinds => S.items.filter(i => kinds.includes(i.kind)).flatMap(i => i.takes.map(t => ({ ref: `${i.id}/${t.n}`, title: i.title, text: `${i.takes.length > 1 ? `Version ${t.n}. ` : ""}${i.about}`, saved: i.created, i, t })));
const nameOf = ref => media(["song", "audio", "sound", "image"]).find(x => x.ref === ref)?.title;
const songPick = (k, blank) => { const b = btn(nameOf(D[kindNow()][k]) || blank, () => chooser(b, { list: () => media(["song", "audio"]), empty: "Make or add a song first.", pick: x => { set(k, x.ref); draw(); } }), { className: "chip" }); return b; };

/* ---------------------------------------------------------------- the pages */
const POOL = ["soul", "hip hop beat", "melodic afro house", "kids song", "country trap", "gospel choir", "slap bass", "nylon guitar", "808 bass", "dreamy synths", "brushed drums", "lo-fi", "boom bap", "disco funk", "string quartet", "banjo", "four on the floor", "bossa nova", "worn baritone", "soft falsetto", "stacked harmonies", "raspy vocal", "live band", "1960s production", "wistful", "uplifting", "late night", "epic", "romantic", "reggae groove", "honky tonk piano", "horn section", "ambient pads", "distorted guitar", "acoustic folk", "r&b", "house", "latin pop", "blues", "synthwave"];
let chips = []; const shuffle = () => { chips = [...POOL].sort(() => Math.random() - 0.5).slice(0, 9); }; shuffle();
const words = s => s.split(/[,;\n]/).map(x => x.trim()).filter(Boolean);
const addStyles = (...more) => { const have = words(D[kindNow()].styles), low = have.map(x => x.toLowerCase()); for (const m of more) if (!low.includes(m.toLowerCase())) { have.push(m); low.push(m.toLowerCase()); } set("styles", have.join(", ")); draw(); };
const FILL = [[/hip hop|trap|boom bap|rap/, ["808 bass", "crisp drums", "head-nod groove"]], [/soul|r&b|gospel/, ["warm keys", "deep bass", "stacked harmonies"]], [/country|folk|americana/, ["acoustic guitar", "brushed drums", "storytelling vocal"]], [/house|techno|disco|dance|edm/, ["four on the floor", "bright synths", "danceable"]], [/rock|metal|punk/, ["electric guitar", "live drums", "driving"]], [/jazz|bossa|swing/, ["upright bass", "piano", "brushed drums"]], [/reggae|dancehall|afro/, ["offbeat guitar", "deep bass", "hand percussion"]], [/latin/, ["congas", "nylon guitar", "danceable"]], [/lullaby|ambient|dream/, ["soft pads", "gentle", "slow"]]];
function complete() { const s = D[kindNow()].styles.toLowerCase(), hit = FILL.find(([r]) => r.test(s)) || [0, ["piano", "bass", "drums"]]; addStyles(...hit[1], ...(/tempo|slow|fast|bpm/.test(s + hit[1].join()) ? [] : ["mid tempo"])); }
function taste() { const n = {}; for (const i of S.items) if (i.starred && i.kind === "song") for (const t of words(i.settings.styles || "")) { const k = t.toLowerCase(); n[k] = (n[k] || 0) + 1; } return Object.entries(n).sort((a, b) => b[1] - a[1]).slice(0, 3).map(x => x[0]); }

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
    const d = D.song; if (V.simple) return [engines(), idea(), stylesCard(), lyricsCard(), ending()];
    const mine = taste(), fast = d.model === "ace", online = d.model === "online", composer = d.model === "yue" || online, classic = d.model === "song", most = fast ? 480 : 240; if (d.seconds > most) d.seconds = most;
    return [engines(),
      el("div", { className: "trio" },
        btn([icon("plus"), "Audio"], e => pop(e.currentTarget, el("p", {}, "Adds your own audio to the library, to clean, split, turn into MIDI, master, remake, borrow the sound of, or put under speech and video."), action("file", "Upload audio", () => upload("audio/*,.wav,.flac,.mp3,.aif,.aiff,.ogg,.m4a")), action("mic", "Record audio", record))),
        btn([icon("plus"), d.voice ? "Voice on" : "Voice"], e => shelf(e.currentTarget, "voices", "Describe a voice once, then use it on any song.", x => { set("voice", x.text); draw(); }, [el("p", {}, "A saved description, such as \"raspy low alto, laid back\". It guides the singer. It doesn't copy a real person's voice."), action("plus", "New voice", () => describe("voices", "voice", "New voice", "raspy low alto, laid back")), d.voice && action("trash", "Stop using this voice", () => { set("voice", ""); draw(); })].filter(Boolean))),
        btn([icon("plus"), "Inspo"], e => chooser(e.currentTarget, { list: () => media(["song"]).filter(x => x.t.n === x.i.takes[0].n && x.i.settings.styles), empty: "Your finished songs show up here. Pick one to borrow its styles.", pick: x => addStyles(...words(x.i.settings.styles)) }))),
      idea(), lyricsCard(), stylesCard(), composer && scoreCard(),
      card("more", "More options", [reset()], el("div", { className: "opts" },
        el("div", { className: "opt" }, line("exclude", "Exclude styles"), about("Takes these out of everything sent to the model, including Voice, Inspo and Personalize. The model has no way to be told to avoid a sound it adds by itself.")),
        d.voice && opt("Voice", "", btn(d.voice, () => { set("voice", ""); draw(); }, { className: "chip", title: "Click to stop using it" })),
        opt("Vocal gender", "Asks for a male or female singer. Click again to leave it open.", seg("gender", [["male", "Male", 1], ["female", "Female", 1]])),
        opt("Language", "Auto works it out from the words.", pickList("language", [["", "Auto"], ...Object.entries(S.languages)], "Language")),
        !classic && !(composer && d.score) && el("div", { className: "two" }, opt("BPM", composer ? "Asks for this tempo when the score is written. The score itself says what it became." : "The tempo to aim for. Auto lets the engine choose.", num("bpm", "Auto", "BPM")), opt("Key", "The key to aim for.", pickList("key", [["", "Auto"], ...S.keys.map(k => [k, k])], "Key"))),
        fast && opt("Sound like", "Borrows the sound and mood of one of your songs or recordings, not its tune. To keep the tune, use Remake.", songPick("reference", "Choose audio"), d.reference && ic("trash", "Stop borrowing its sound", () => { set("reference", ""); draw(); })),
        composer ? opt("Composing", "Melody and chords gives you the most to edit. Melody only leaves the backing free. No score is the least predictable, and leaves nothing to edit.", pickList("composing", [["full", "Melody and chords"], ["melody", "Melody only"], ["off", "No score"]], "Composing")) :
        opt("Duration", fast ? "Auto lets the engine choose a length that suits the words." : "Auto lets the song end when it's done, up to 4 minutes. Custom sets the longest it may be.", d.custom && slider("seconds", 30, most, 10, clock, "Longest duration"), seg("custom", [[true, "Custom"], [false, "Auto"]], true)),
        composer && !online && opt("Turbo", "Performs all versions together instead of one after another, about a third faster in its makers' tests. It needs a card with 24 GB of memory and Variety and Style influence at their defaults. Otherwise versions are made one by one.", seg("turbo", [[false, "Off"], [true, "On"]])),
        !composer && opt("Max mode", fast ? "Uses the larger, slower model: about six times as many steps, for more detail." : "Spends three times as many steps turning the song into audio. Slower, for cleaner sound.", seg("max_mode", [[false, "Off"], [true, "On"]])),
        !online && opt("Weirdness", "Low plays it safe. High takes more chances, and more of them go wrong.", slider("weirdness", 0, 100, 5, v => v + "%", "Weirdness")),
        !online && opt("Style influence", "How closely to follow your words and styles. Very high can sound harsh.", slider("influence", 0, 100, 5, v => v + "%", "Style influence")),
        !online && opt("Variety", "Makes each version more different from the one before.", pickList("variety", [["off", "Off"], ["low", "Low"], ["normal", "Normal"], ["high", "High"]], "Variety")),
        opt("Personalize", "Adds the styles you use most in songs you marked as favorites.", seg("personalize", [[false, "Off"], [true, "On"]]), el("span", { className: "hint" }, mine.length ? "My taste: " + mine.join(", ") : "Mark some songs as favorites to build your taste.")),
        finishing(), !online && versions(), !online && seed()), () => [d.gender, d.custom && !composer && clock(d.seconds), d.finish && "Finish after", d.max_mode && "Max", d.exclude && "Exclusions"].filter(Boolean).join(", ")),
      ending()];
  },
  speech() {
    const d = D.speech;
    const online = d.model === "online";
    return [where("speech", "Noiz speaks it on its own computers, for a fee. It can use your own voice and add feeling. Your script and voice sample are sent there."),
      online && voiceCard(),
      card("script", "Script", [online && ic("file", "Open a text or subtitle file", () => { const i = el("input", { type: "file", accept: ".txt,.srt" }); i.onchange = async () => { if (i.files[0]) { set("script", (await i.files[0].text()).slice(0, 60000)); draw(); } }; i.click(); }), clearBtn("script", "script")],
        [text("script", "script", online ? "Write or paste your speech. Subtitles in SRT format are spoken at their own times." : "Write or paste your speech, in English", 9, online ? 60000 : 6000),
          online && el("div", { className: "chips" }, ["Hmm...", "Ah...", "Uh...", "Hehe", "Haha", "Aww...", "Oh?", "Pfft", "Whew...", "~"].map(w => btn(w, () => { const t = $("script"), i = t.selectionStart; t.setRangeText(w === "~" ? "~" : (/\S$/.test(t.value.slice(0, i)) ? " " : "") + w + " ", i, t.selectionEnd, "end"); t.focus(); set("script", t.value); }, { className: "chip", title: "Adds this where the cursor is" })))]),
      online && feelingCard(),
      !online && !V.simple && card("tone", "Tone", [clearBtn("tone", "tone")], text("tone", "tone", "Describe the delivery: warm, slow, whispered, excited, in a large hall", 4, 600)),
      !V.simple && card("speech-more", "Advanced", [reset()], el("div", { className: "opts" },
        !online && opt("Vocal gender", "Click again to let it choose.", seg("gender", [["male", "Male", 1], ["female", "Female", 1]])),
        opt("Background music", "Plays one of your songs quietly under the voice.", seg("background", [[false, "Off"], [true, "On"]], true)),
        d.background && opt("Song", "", songPick("music", "Choose a song")), d.background && opt("Music level", "", slider("music_level", 0, 100, 5, v => v + "%", "Music level")),
        !online && opt("Variety", "Low is steady and even. High is more expressive.", pickList("variety", [["low", "Low"], ["normal", "Normal"], ["high", "High"]], "Variety")), online ? opt("Versions", "Each one is made, and paid for, separately.", seg("versions", [1, 2, 3, 4].map(n => [n, n]))) : [versions(), seed()])),
      ending()];
  },
  sound() {
    const d = D.sound;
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
/* ---- voices: a sample of yours, ready-made ones, and new ones from a description */
const MOODS = { goodnight: ["Good night", 20, 70, 0, 0, 85], morning: ["Good morning", 60, 30, 0, 0, 100], comfort: ["Comfort", 0, 80, 30, 0, 80], celebrate: ["Celebration", 90, 0, 0, 70, 110], chat: ["Just chatting", 40, 20, 0, 0, 100], plain: ["Plain", 0, 0, 0, 0, 100] };
function voiceCard() {
  const d = D.speech, talk = () => media(["audio", "speech"]).filter(x => !x.i.settings.description), mine = d.sample && talk().find(x => x.ref === d.sample); if (d.sample && !mine) d.sample = "";
  const use = ref => { Object.assign(d, { sample: ref, sample_from: "", allowed: false }); touched(); draw(); }, own = f => async () => { const i = await f(); if (i) use(i.id + "/1"); };
  const made = media(["speech"]).filter(x => x.t.voice);
  const b = btn(mine ? mine.title : "Use my own voice", e => chooser(e.currentTarget, { list: talk, empty: "Record or upload 10 to 30 seconds of clear talking, with no music.", pick: x => use(x.ref), extra: [action("mic", "Record a voice", own(record)), action("file", "Upload a voice", own(() => upload("audio/*,.wav,.flac,.mp3,.m4a,.ogg"))), d.sample && action("trash", "Stop using this voice", () => use(""))].filter(Boolean) }), { className: "chip" });
  const pick = btn([icon("again"), d.voice_name || S.voices?.[d.voice] || "Choose a voice"], browse, { className: "chip", disabled: !S.setup.engines.online.installed });
  const save = btn([icon("save"), "Save this voice"], async () => { if (!d.allowed) return note("Tick the box first: it's your voice, or you have permission.", true); const name = await askName("Name this voice", mine.title); if (!name) return; note("Saving the voice"); try { const v = await api("online/voices", "POST", { source: d.sample, start: +d.sample_from || 0, name, denoise: d.denoise, allowed: true }); Object.assign(d, { voice: v.id, voice_name: v.title, sample: "" }); touched(); draw(); note(`Saved ${v.title} to your Noiz account.`); } catch (e) { note(e.message, true); } }, { className: "chip", title: "Keeps it in your Noiz account, so you can use it again without the recording" });
  const ok = el("input", { type: "checkbox", checked: d.allowed }); ok.onchange = () => set("allowed", ok.checked);
  const w = el("textarea", { rows: 2, maxLength: 1000, value: d.wanted, placeholder: "A woman around 60 with a low, smoky voice, slow and kind, slight Southern accent", aria: { label: "Describe a voice" } }), go = btn([icon("wand"), "Design voices"], async () => { go.disabled = true; try { await api("create/voice", "POST", { description: d.wanted, workspace: d.workspace }); note("Designing voices. Listen in your library, then choose Use this voice."); await poll(); } catch (e) { note(e.message, true); } f(); }, { className: "chip" });
  const f = () => go.disabled = d.wanted.trim().length < 20 || !S.setup.engines.online.installed; w.oninput = () => set("wanted", w.value); f(); refreshers.push(f);
  return card("voice", "Voice", [], [el("div", { className: "opts flat" },
    opt("My voice", "Copies the voice in a recording. Use 10 to 30 seconds of one person talking clearly.", b),
    mine && opt("Start the sample at (seconds)", "Up to 30 seconds are sent, from here.", num("sample_from", "0", "Start the sample at")),
    mine && opt("Reduce noise", "Cleans up the recording when you save the voice.", seg("denoise", [[false, "Off"], [true, "On"]])),
    mine ? [el("label", { className: "check" }, ok, el("span", {}, "This is my voice, or I have this person's permission to copy it")), el("div", { className: "chips" }, save)] : opt("Voice", "Search Noiz's voices and the ones you saved, and listen before you choose.", pick)),
    !mine && el("div", {}, el("p", { className: "why" }, "Or describe a new voice, and choose from a few. It's a made-up voice, not a copy of a real person."), w, el("div", { className: "chips" }, go, made.length > 0 && btn("My designed voices", e => chooser(e.currentTarget, { list: () => made, empty: "", pick: x => useVoice(x.i, x.t) }), { className: "chip" })))]);
}
function useVoice(s, t) { Object.assign(D.speech, { model: "online", voice: t.voice, voice_name: `${s.title.replace(/^Voice: /, "").slice(0, 60)} (${t.n})`, sample: "", allowed: false }); V.tab = "Speech"; saveView(); touched(); draw(); $("panel").scrollTop = 0; }
function browse() {
  let mine = false, page = 0, asked = 0, timer2; const d = D.speech, box = el("div", { className: "voices" }), says = el("p", { className: "sub", aria: { role: "status" } }), q = el("input", { className: "field", type: "search", placeholder: "Search by name, accent or mood", maxLength: 80, aria: { label: "Search voices" } }), sound = new Audio();
  const more = btn("Show more", () => { page++; load(true); }, { className: "chip", hidden: true });
  const kinds = [["Noiz voices", false], ["My saved voices", true]].map(([t, v]) => btn(t, () => { mine = v; kinds.forEach((k, i) => k.setAttribute("aria-pressed", !!i === v)); page = 0; load(); }, { aria: { pressed: !v } }));
  async function load(add) {
    const id = ++asked; says.textContent = "Loading voices"; if (!add) box.replaceChildren(); more.hidden = true;
    try {
      const r = await api(`online/voices?mine=${mine}&find=${encodeURIComponent(q.value)}&page=${page}`); if (id !== asked) return;
      box.append(...r.voices.map(v => { const row = el("div", { className: "entry" }, v.plays && ic("play", `Listen to ${v.title}`, async () => { audio.pause(); sound.src = `/api/online/voices/${v.id}/sample`; says.textContent = `Loading ${v.title}`; try { await sound.play(); says.textContent = `Playing ${v.title}`; } catch (e) { if (e.name !== "AbortError") says.textContent = "This voice has no sample to play."; } }), el("button", { type: "button", className: "pick", onclick() { Object.assign(d, { voice: v.id, voice_name: v.title }); touched(); $("dialog").close(""); draw(); } }, el("strong", {}, v.title), v.text && el("span", {}, v.text)),
        mine && ic("trash", `Delete ${v.title}`, async e => { const b = e.currentTarget; if (b.dataset.sure) { try { await api(`online/voices/${v.id}`, "DELETE"); row.remove(); if (d.voice === v.id) { Object.assign(d, { voice: DEFAULTS.speech.voice, voice_name: "" }); touched(); } says.textContent = `Deleted ${v.title}.`; } catch (x) { says.textContent = x.message; } } else { b.dataset.sure = 1; says.textContent = `Click again to delete ${v.title} from your Noiz account.`; } })); return row; }));
      more.hidden = !r.voices.length || box.children.length >= r.total; says.textContent = box.children.length ? "" : mine ? "You haven't saved a voice yet." : "No voices match.";
    } catch (e) { if (id === asked) says.textContent = e.message; }
  }
  q.oninput = () => { clearTimeout(timer2); timer2 = setTimeout(() => { page = 0; load(); }, 400); }; q.onkeydown = e => { if (e.key === "Enter") e.preventDefault(); };
  dialog(true, el("h2", {}, "Find a voice"), el("div", { className: "seg", aria: { role: "group" } }, kinds), q, says, box, more, ends("Close", "")).then(() => { asked++; sound.pause(); draw(); }); load();
}
function feelingCard() {
  const d = D.speech, now = Object.entries(MOODS).find(([, m]) => ["joy", "tenderness", "sadness", "excitement", "speed"].every((k, i) => d[k] === m[i + 1]))?.[0], pc = v => v + "%";
  return card("feeling", "Feeling", [], [el("div", { className: "chips wrap" }, Object.entries(MOODS).map(([k, m]) => btn(m[0], () => { ["joy", "tenderness", "sadness", "excitement", "speed"].forEach((x, i) => d[x] = m[i + 1]); touched(); draw(); }, { className: "chip", aria: { pressed: now === k } }))),
    !V.simple && el("div", { className: "opts flat" }, [["joy", "Joy"], ["tenderness", "Tenderness"], ["sadness", "Sadness"], ["excitement", "Excitement"]].map(([k, n]) => opt(n, "", slider(k, 0, 100, 10, pc, n))), opt("Speed", "", slider("speed", 50, 150, 5, pc, "Speed")),
      opt("Add feeling by itself", "Noiz reads the script and marks where the feeling changes. It can change small things in the wording.", seg("enhance", [[false, "Off"], [true, "On"]])))]);
}

/* ---- engines, ideas, scores and remakes */
const MODELS = { ace: ["Fast", "The quickest. Aims for a tempo and key, borrows the sound of your audio, and makes up to 8 minutes."], yue: ["Composer", "Writes a score first. Edit it, keep it as MIDI, or play the same tune again in another style."], song: ["Classic", "Follows your lyrics and style tags, up to 4 minutes."], online: ["Online", "Needs no graphics card. Noiz makes two versions on its own computers, for a fee, and your words are sent there. At its listed prices, a 3-minute song is about 2,700 credits or 3 cents."] };
const engines = () => el("div", { className: "models" }, seg("model", Object.entries(MODELS).map(([k, [n]]) => [k, n]), true), el("p", {}, MODELS[D.song.model][1]), D.song.model === "online" && dropKey());
const dropKey = () => S.setup?.engines.online.installed && el("p", {}, btn("Remove my Noiz key", async () => { if (await ask("Remove your key?", "The Online choices stop working until you add one again.", "Remove")) act(async () => { await api("online", "DELETE"); }).then(draw); }, { className: "chip" }));
const where = (offline, online) => el("div", { className: "models" }, seg("model", [[offline, "Offline"], ["online", "Online"]], true), el("p", {}, D[kindNow()].model === "online" ? online : "Made on this computer. Nothing is sent anywhere."), D[kindNow()].model === "online" && dropKey());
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
  return card("idea", "Start from an idea", [], [t, d.model === "online" ? el("p", { className: "why" }, "If you leave the lyrics empty, they're written from this idea.") : el("div", { className: "chips" }, go), d.model !== "online" && !canHelp() && el("p", { className: "why" }, "Writing help comes with the Fast engine."), helpBusy() && S.assist.task === "write" && helpLine()]);
}

let sheet = null, sheetTimer, sheetAsk = 0;             // the score on the page, as the program reads it
async function readScore(body = {}) {
  const d = D.song, mine = ++sheetAsk; if (!d.score.trim()) { sheet = null; return; }
  try { const x = await api("score", "POST", { text: d.score, before: d.scored, ...body }); if (mine !== sheetAsk) return; sheet = { ...x, for: x.text }; if (body.do) { d.score = x.text; touched(); draw(); } }
  catch (e) { if (mine !== sheetAsk) return; if (body.do) return tell("That didn't work", e.message); sheet = { for: d.score, wrong: e.message }; }
}
function scoreCard() {
  const d = D.song, t = el("textarea", { id: "score", className: "abc", rows: 8, maxLength: 60000, value: d.score, spellcheck: false, placeholder: "A score is written by itself. To edit one, choose Edit score on a finished Composer song.", aria: { label: "Score" } });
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

const MODES = { cover: ["New style", "Same song, played another way. Change the styles, the words, or both."], section: ["Redo a part", "Drag over the part to make again. The rest stays as it is. In the lyrics, keep the whole song and change only that part's words."], extend: ["Make it longer", "Carries the song on past its end, or adds an opening."], add: ["Add an instrument", "Plays one new part that fits your audio."], band: ["Add a band", "Builds a backing around a voice, a guitar or any single part."] };
const sourceOf = ref => media(["song", "audio", "sound"]).find(x => x.ref === ref);
function takeSource(ref) { const x = sourceOf(ref), d = D.remake, was = x?.i.settings || {}; d.source = ref; d.start = 0; d.end = x ? Math.min(10, x.t.seconds) : 0; if ("lyrics" in was) Object.assign(d, { lyrics: was.lyrics, styles: was.styles, gender: was.gender || "", language: was.language || "" }); if (x) d.title = ""; touched(); }
function goRemake(s, t) { takeSource(`${s.id}/${t.n}`); V.tab = "Remake"; saveView(); draw(); $("panel").scrollTop = 0; }
function region(x) {
  const d = D.remake, c = el("canvas", { className: "region", aria: { label: "The part to make again. Set it below, or drag here." } }), L = x.t.seconds, two = v => Math.round(Math.max(0, Math.min(L, v)) * 10) / 10;
  const box = k => { const i = el("input", { type: "number", className: "num", min: 0, max: Math.ceil(L), step: 0.1, value: d[k], aria: { label: k === "start" ? "From, in seconds" : "To, in seconds" } }); i.oninput = () => { set(k, two(+i.value || 0)); paint(); }; return i; }, from = box("start"), to = box("end");
  const paint = () => { const w = c.clientWidth, h = c.clientHeight; if (!w) return; wave(c, x.t.peaks, 0, "", "#77747d"); const g = c.getContext("2d"), a = d.start / L * w, b = d.end / L * w; g.fillStyle = "rgb(255 145 77/.28)"; g.fillRect(a, 0, Math.max(2, b - a), h); g.fillStyle = "#ff914d"; g.fillRect(a, 0, 2, h); g.fillRect(b - 2, 0, 2, h); };
  let at = null; const here = e => two((e.clientX - c.getBoundingClientRect().left) / c.clientWidth * L), move = e => { if (at == null) return; const v = here(e); d.start = Math.min(at, v); d.end = Math.max(at, v); from.value = d.start; to.value = d.end; paint(); };
  c.onpointerdown = e => { c.setPointerCapture(e.pointerId); at = here(e); }; c.onpointermove = move; c.onpointerup = e => { move(e); at = null; touched(); }; requestAnimationFrame(paint); refreshers.push(paint);
  return el("div", {}, c, el("div", { className: "two" }, opt("From (s)", "", from), opt("To (s)", "", to)), el("div", { className: "chips" }, btn([icon("play"), "Hear this part"], () => { play(x.i, x.t, d.start / L); until = d.end; }, { className: "chip" })));
}
PAGES.remake = () => {
  const d = D.remake, x = sourceOf(d.source); if (d.source && !x) d.source = "";
  const own = f => async () => { const i = await f(); if (i) { takeSource(i.id + "/1"); draw(); } };
  const pick = btn(x ? "Change" : "Choose a song", e => chooser(e.currentTarget, { list: () => media(["song", "audio", "sound"]), empty: "Nothing in your library yet. Upload a song to start.", pick: v => { takeSource(v.ref); draw(); }, extra: [action("file", "Upload audio", own(() => upload("audio/*,.wav,.flac,.mp3,.aif,.aiff,.ogg,.m4a"))), action("mic", "Record audio", own(record))] }), { className: "chip" });
  const from = el("section", { className: "card from" }, el("div", { className: "line" }, icon("note"), el("span", { className: "name" }, x ? x.title : "Start with a song or recording", x && el("small", {}, `Version ${x.t.n}, ${clock(x.t.seconds)}`)), x && ic("play", "Play the original", () => same(x.i, x.t) ? toggle() : play(x.i, x.t)), pick),
    !x && el("p", { className: "why" }, "Use your own music, or music you have permission to change."));
  if (!x) return [from];
  const online = engineNow() === "online"; const sing = d.mode !== "add" || /vocals/.test(d.instrument), tuned = ["cover", "section", "extend"].includes(d.mode);
  const listen = el("div", { className: "chips" }, btn([icon("ear"), "Write down its words and style"], async () => {
    if ((d.lyrics.trim() || d.styles.trim()) && !await ask("Replace the lyrics and styles?", (online ? "The lyrics will be replaced by what's heard in the original. " : "They'll be replaced by what the engine hears in the original. ") + "Check them after: it can mishear words.", "Replace")) return;
    if (online && !await ask("Send this song to Noiz?", "It writes down the words online, and charges about 100 credits if it hears singing.", "Send it")) return; help({ task: "listen", source: d.source, model: online ? "online" : "ace" }, r => { d.lyrics = r.lyrics; if (r.styles) d.styles = r.styles.replace(/\s*\n+\s*/g, " ").slice(0, 480); d.language = r.language in S.languages ? r.language : ""; touched(); });
  }, { className: "chip", disabled: helpBusy() || !(online ? S.setup.engines.online.installed : canHelp()) }));
  return [from,
    el("div", { className: "modes", aria: { role: "group", label: "How to remake it" } }, Object.entries(MODES).map(([k, [n]]) => btn(n, () => { set("mode", k); draw(); }, { aria: { pressed: d.mode === k } })), el("p", {}, MODES[d.mode][1])),
    d.mode === "cover" && where("ace", "Noiz remakes it on its own computers, for a fee. Your song and words are sent there, and two versions come back."),
    d.mode === "section" && region(x),
    el("div", { className: "opts flat" },
      online && opt("Keep the original", "The tune is kept either way.", seg("keep", [["high", "Tune and chords"], ["main_melody", "Tune only"]])), d.mode === "cover" && !online && opt("Keep the original", "High stays close to the original's tune and rhythm. Low keeps only a hint of it.", slider("closeness", 0, 100, 5, v => v + "%", "Keep the original")),
      d.mode === "section" && opt("How different", "Low is a light touch-up. High makes something new there.", slider("change", 0, 100, 5, v => v + "%", "How different")),
      d.mode === "extend" && opt("Add music", "", seg("where", [["end", "After the end"], ["start", "Before the start"]])), d.mode === "extend" && opt("How much longer", "", slider("longer", 5, 120, 5, clock, "How much longer")),
      d.mode === "add" && opt("Instrument", "", (() => { const p = pickList("instrument", Object.entries(S.instruments), "Instrument"), c = p.onchange; p.onchange = () => { c(); draw(); }; return p; })()),
      d.mode === "band" && el("div", { className: "opt" }, el("div", { className: "chips wrap" }, Object.entries(S.instruments).map(([k, n]) => btn(n, () => { set("band", d.band.includes(k) ? d.band.filter(b => b !== k) : [...d.band, k]); draw(); }, { className: "chip", aria: { pressed: d.band.includes(k) } })))),
      !tuned && opt("Result", "New part only gives you a separate track to mix yourself.", seg("mix", [[true, "Mixed together"], [false, "New part only"]]))),
    stylesCard(), listen, helpBusy() && S.assist.task === "listen" && helpLine(), sing && lyricsCard(),
    card("remake-more", "More options", [reset()], el("div", { className: "opts" }, el("div", { className: "opt" }, line("exclude", "Exclude styles"), about("Takes these words out of your styles.")),
      sing && opt("Vocal gender", "Click again to leave it open.", seg("gender", [["male", "Male", 1], ["female", "Female", 1]])), sing && opt("Language", "Auto works it out from the words.", pickList("language", [["", "Auto"], ...Object.entries(S.languages)], "Language")),
      tuned && !online && opt("Max mode", "Uses the larger, slower model: about six times as many steps, for more detail.", seg("max_mode", [[false, "Off"], [true, "On"]])), finishing(), !online && versions(), !online && seed())), ending()];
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
let S = { items: [], shelf: { lyrics: [], styles: [], voices: [], characters: [], workspaces: [] }, keys: [], setup: null };
const note = (t, bad) => { $("note").textContent = t; $("note").className = bad ? "bad" : ""; };
function drawBar() {
  const k = kindNow(), e = S.setup?.engines, two = (a, b, on, fn) => el("div", { className: "seg", aria: { role: "group" } }, [a, b].map((t, i) => btn(t, () => { fn(!i); saveView(); draw(); }, { aria: { pressed: on === !i } })));
  const model = btn([el("span", { className: "dot " + (S.now ? "busy" : e?.[engineNow()].installed ? "on" : "") }), "Engine", icon("down")], () => pop(model, el("p", {}, "Each kind has its own engine. They run on this computer, except Online."), ...Object.entries(S.setup.engines).map(([key, x]) => el("div", { className: "entry" }, el("button", { type: "button", className: "pick", onclick() { shut(); if (key === "image" || key === "video") { V.visual = key; V.tab = "Visuals"; } else if (MODELS[key]) { if (key !== "online" || V.tab !== "Speech") V.tab = "Songs"; else D.speech.model = key; if (V.tab === "Songs") D.song.model = key; touched(); } else V.tab = { speech: "Speech", sound: "Sounds" }[key]; saveView(); draw(); } }, el("strong", {}, x.label), el("span", {}, key === "online" ? (x.installed ? "Your Noiz key is added. Uses the internet" : "Optional, paid. Needs a Noiz key") : x.installed ? "Installed, works offline" : S.setup.installing === key ? "Installing" : `Not installed. About ${x.gb} GB`))))), { className: "pill push" });
  $("bar").replaceChildren(...[V.tab === "Visuals" ? two("Image", "Video", V.visual === "image", i => V.visual = i ? "image" : "video") : V.tab === "Sounds" || V.tab === "Remake" ? null : two("Simple", "Advanced", V.simple, s => V.simple = s), engineNow() === "online" ? el("span", { className: "pill", title: "Noiz charges your account for each one" }, icon("note"), "Paid online") : el("span", { className: "pill", title: "It runs on your computer, so there's nothing to pay per song" }, icon("note"), "No credits"), model].filter(Boolean));
}
const ENGINE = { online: "Online", ace: "Fast", yue: "Composer", song: "Classic", speech: "speech", sound: "sound", image: "image", video: "video" };
let setupBox = null;
function setupCard() {
  const k = engineNow(), s = S.setup, e = s.engines[k], here = s.installing === k, failed = s.failed === k, box = el("div", { className: "setup" });
  if (k === "online") { box.append(el("h3", {}, "Add your Noiz key to use Online"), el("p", {}, "Noiz is a separate paid service. Get a key at developers.noiz.ai/api-keys. What you make here, including your words, songs and voice samples, is sent to noiz.ai. The key is kept on this computer."), btn("Add my key", addKey)); return box; }
  if (here) { const pre = el("pre", {}, s.log.join("\n") || "Starting"); box.append(el("h3", {}, `Installing the ${ENGINE[k]} engine`), el("p", {}, "This can take an hour or more, depending on your connection. Keep the program open. You can write while you wait."), pre); requestAnimationFrame(() => pre.scrollTop = pre.scrollHeight); }
  else box.append(el("h3", {}, failed ? "The install didn't finish" : `Install the ${ENGINE[k]} engine once, then work offline`), el("p", {}, failed ? "Try again to carry on from where it stopped. The last messages:" : `It needs about ${e.gb} GB of disk space, and is made for an NVIDIA graphics card with ${e.vram} GB of memory or more.`), ...(failed ? [el("pre", {}, s.log.join("\n"))] : []), s.installing ? el("p", {}, `Another engine is installing now (${ENGINE[s.installing]}). Start this one after it.`) : btn(failed ? "Try again" : `Install ${ENGINE[k]} engine`, async () => { if (e.terms && !await agree(e.terms)) return; act(() => api(`engine/${k}/install` + (e.terms ? "?agree=true" : ""), "POST")); }));
  return box;
}
async function addKey() {
  const i = el("input", { className: "field", type: "password", autocomplete: "off", required: true, maxLength: 500, placeholder: "Noiz key", aria: { label: "Noiz key" } });
  if (await dialog(false, el("h2", {}, "Your Noiz key"), el("p", {}, "It's checked with Noiz, then saved for your user account on this computer. Every song, remake and voice made online is charged to your Noiz account."), i, el("div", { className: "end" }, btn("Cancel", () => $("dialog").close("")), el("button", { value: "ok", className: "main" }, "Save key"))) === "ok") { await act(() => api("online", "POST", { key: i.value })); draw(); }
}
async function agree(terms) {
  const i = el("input", { type: "checkbox", required: true });
  return await dialog(false, el("h2", {}, "Before you install the Composer"), el("p", {}, terms), el("label", { className: "check" }, i, el("span", {}, "I've read this, and it fits how I'll use it")), ends("Accept and install")) === "ok";
}
let setupKey = "";
function drawSetup() {
  if (!S.setup) return; const k = engineNow(), e = S.setup.engines[k], key = k + JSON.stringify(e.installed ? 1 : S.setup);
  $("make").disabled = !e.installed; if (key === setupKey && (e.installed || setupBox?.isConnected)) return; setupKey = key; setupBox?.remove(); setupBox = null;
  if (!e.installed) { setupBox = setupCard(); $("panel").prepend(setupBox); }
}
const NAMES = { song: "Create song", remake: "Create remake", speech: "Create speech", sound: "Create sound", image: "Create image", video: "Create clip" };
function draw() {
  const k = kindNow(), at = $("panel").scrollTop; refreshers = []; drawn = k;
  $("tabs").replaceChildren(...["Songs", "Remake", "Speech", "Sounds", "Visuals"].map(t => btn(t, () => { V.tab = t; saveView(); note(""); $("panel").scrollTop = 0; draw(); [...$("tabs").children].find(b => b.textContent === t).focus(); }, { aria: { role: "tab", selected: V.tab === t } })));
  drawBar(); $("panel").replaceChildren(...PAGES[k]().filter(Boolean)); setupKey = ""; drawSetup(); $("panel").scrollTop = at;
  const label = () => $("make").replaceChildren(icon("note"), k === "video" ? `Create ${D.video.seconds}s clip` : NAMES[k] + (D[k].versions > 1 && k !== "speech" ? "s" : "")); label(); refreshers.push(label);
}
$("make").onclick = async () => {
  const k = kindNow(), d = { ...D[k] }, n = s => s === "" || s == null ? null : +s; d.seed = n(d.seed);
  if (k === "song") { if (V.simple) for (const o of OPTIONS.song) d[o] = DEFAULTS.song[o] === "" ? (o === "seed" ? null : "") : DEFAULTS.song[o]; d.taste = d.personalize ? taste().join(", ") : ""; d.seconds = d.custom && !["yue", "online"].includes(d.model) ? d.seconds : 0; d.bpm = n(d.bpm) || 0; if (!["yue", "online"].includes(d.model)) d.score = ""; else if (d.score) { d.bpm = 0; d.key = ""; } if (d.model !== "ace") d.reference = ""; if (d.model !== "online") d.idea = ""; for (const o of ["personalize", "custom", "scored"]) delete d[o]; }
  if (k === "remake" && !d.source) return note("Choose a song to remake first.", true); if (k === "remake") d.model = engineNow();
  if (k === "speech") { if (V.simple) Object.assign(d, { tone: "", gender: "", variety: "normal", versions: 1, seed: null }), d.background = false; if (!d.background) d.music = ""; else if (!d.music) return note("Choose a song for the background, or turn background music off.", true); delete d.background; d.sample_from = n(d.sample_from) || 0; if (d.model === "online" && !d.voice) return note("Choose a voice first.", true); }
  if (k === "sound") d.bpm = n(d.bpm) || 0; if (k === "video") d.music_from = n(d.music_from) || 0;
  $("make").disabled = true; try { await api("create/" + k, "POST", d); note("Added to your library. You can keep working while it's made."); await poll(); } catch (e) { note(e.message, true); } drawSetup(); $("make").disabled = !S.setup?.engines[engineOf(kindNow())].installed;
};

/* ---------------------------------------------------------------- the library */
const KINDS = { song: "Songs", speech: "Speech", sound: "Sounds", image: "Images", video: "Video", audio: "Your audio" };
let onlyStars = false, cur = null, editing = false; const url = (s, t) => `/api/items/${s.id}/takes/${t.n}/file`, dl = (s, t, k) => `/api/items/${s.id}/takes/${t.n}/download/${k}`;
const busyNow = x => ["queued", "working"].includes(x?.status), same = (s, t) => cur && cur.s.id === s.id && cur.t.n === t.n, link = (t, href) => el("a", { href, download: "" }, t);
async function act(fn) { try { await fn(); await poll(); } catch (e) { tell("That didn't work", e.message); } }
function wave(c, peaks, done, on, rest) {
  const w = c.clientWidth, h = c.clientHeight, r = devicePixelRatio || 1; if (!w) return; if (c.width !== Math.round(w * r) || c.height !== Math.round(h * r)) { c.width = Math.round(w * r); c.height = Math.round(h * r); }
  const g = c.getContext("2d"); g.setTransform(r, 0, 0, r, 0, 0); g.clearRect(0, 0, w, h); const n = Math.floor(w / 4);
  for (let i = 0; i < n; i++) { const a = Math.floor(i * peaks.length / n), b = Math.max(a + 1, Math.floor((i + 1) * peaks.length / n)), v = Math.max(2, Math.max(...peaks.slice(a, b)) * h); g.fillStyle = i / n < done ? on : rest; g.fillRect(i * 4, (h - v) / 2, 2.5, v); }
}
function progress(s, t) { const p = el("div", { className: "prog" }, el("p", { className: "sub" }), el("div", { className: "pbar" }, el("i"))); p.dataset.id = s.id; p.dataset.n = t ? t.n : 0; return p; }
function drawProgress() {
  for (const box of document.querySelectorAll(".prog")) {
    const n = +box.dataset.n, w = S.now?.song === box.dataset.id && (S.now.kind === "finish" ? S.now.take === n : !n) ? S.now : null; let t = "Waiting for its turn";
    if (w) { const s = S.items.find(x => x.id === w.song); t = w.stage; if (w.kind === "make" && s?.settings.versions > 1 && w.progress) t += `, version ${w.take} of ${s.settings.versions}`; const gone = Date.now() / 1000 - w.started; if (w.progress > 0.03 && gone > 5) t += `, up to ${Math.max(1, Math.ceil(gone / w.progress * (1 - w.progress) / 60))} min left`; if (w.device === "cpu") t += ". No supported graphics card found, so this will be very slow"; }
    box.firstChild.textContent = t; box.querySelector("i").style.width = (w ? Math.round(w.progress * 100) : 0) + "%";
  }
}
function sounding(s, t) {
  const c = el("canvas", { onclick: e => play(s, t, e.offsetX / c.clientWidth) }), f = t.finish || {}, can = ["song", "audio"].includes(s.kind), from = s.settings.source && sourceOf(s.settings.source); c._p = t.peaks;
  const tools = el("div", { className: "tools" }, link("WAV", dl(s, t, "wav")), S.ffmpeg && link("MP3", dl(s, t, "mp3")), f.master && link("Master", dl(s, t, "master")), f.zip && link(f.split ? "Stems and MIDI" : "Finished track", dl(s, t, "zip")), t.voice && btn("Use this voice", () => useVoice(s, t)), t.score && link("Score MIDI", dl(s, t, "mid")), t.score && btn("Edit score", () => editScore(s, t)), s.kind !== "speech" && btn("Remake", () => goRemake(s, t)), from && btn("Compare", () => compare(s, t, from), { title: `Switch between this and "${from.title}" at the same spot` }), can && !busyNow(f) && btn(f.status === "done" ? "Finish again" : "Finish", () => finish(s, t)), s.kind === "song" && btn("Cover art", () => { Object.assign(D.image, { prompt: `Album cover for "${s.title}": ${s.settings.styles || s.about}`, aspect: "1:1", title: s.title + " cover", workspace: s.workspace }); goVisual("image"); }), can && btn("Video", () => { D.video.music = `${s.id}/${t.n}`; goVisual("video"); }));
  const r = el("div", { className: "take" }, btn(icon("play"), () => same(s, t) ? toggle() : play(s, t), { className: "pp", aria: { label: `Play ${s.title}, version ${t.n}` } }), c, el("span", { className: "len" }, clock(t.seconds)), tools); r._s = s; r._t = t; c._r = r;
  if (busyNow(f)) { const p = progress(s, t); p.classList.add("wide"); r.append(p); } if (f.status === "failed") r.append(el("p", { className: "msg wide" }, "Finishing failed: " + f.message)); return r;
}
const goVisual = k => { V.tab = "Visuals"; V.visual = k; saveView(); touched(); draw(); $("panel").scrollTop = 0; $("prompt").focus(); };
function compare(s, t, x) { const at = cur ? audio.currentTime : 0; if (same(s, t)) play(x.i, x.t, Math.min(1, at / x.t.seconds)); else play(s, t, same(x.i, x.t) ? Math.min(1, at / t.seconds) : 0); }
async function editScore(s, t) {
  if (!await ask("Open this score?", `The Songs page will be filled with everything used for "${s.title}". Change the score, the words or the style, then create it again.`, "Open")) return;
  act(async () => { const { text } = await api(`items/${s.id}/takes/${t.n}/score`); reuse(s); Object.assign(D.song, { model: D.song.model === "online" ? "online" : "yue", score: text, scored: text, composing: D.song.composing === "off" ? "full" : D.song.composing }); V.closed.score = false; touched(); draw(); $("score").scrollIntoView({ block: "center" }); });
}
const seeing = (s, t) => s.kind === "video" ? el("div", {}, el("video", { src: url(s, t), controls: true, loop: true, preload: "metadata" }), el("div", { className: "tools" }, link("MP4", dl(s, t, "mp4")))) : el("div", {}, el("img", { src: url(s, t), alt: s.title, loading: "lazy" }), el("div", { className: "tools" }, link("PNG", dl(s, t, "png")), btn("Animate", () => { D.video.start = `${s.id}/${t.n}`; V.tab = "Visuals"; V.visual = "video"; saveView(); touched(); draw(); $("prompt").focus(); })));
function reuse(s) {                                    // put everything that made it back on the page
  if (s.settings.description) { Object.assign(D.speech, { model: "online", sample: "", wanted: s.settings.description }); V.tab = "Speech"; saveView(); touched(); return draw(); }
  const k = s.settings.mode ? "remake" : s.kind, d = structuredClone(DEFAULTS[k]); for (const o in s.settings) if (o in d) d[o] = s.settings[o];
  if (k === "song") { d.model = s.settings.model || "song"; d.custom = !!s.settings.seconds; d.seconds = s.settings.seconds || 180; d.scored = d.score; } if (k === "speech") { d.background = !!d.music; d.allowed = false; if (!d.sample_from) d.sample_from = ""; }
  if (!d.bpm && "bpm" in d) d.bpm = ""; if ("music_from" in d && !d.music_from) d.music_from = ""; d.title = s.title; d.workspace = s.workspace; D[k] = d;
  V.tab = { song: "Songs", remake: "Remake", speech: "Speech", sound: "Sounds" }[k] || "Visuals"; if (V.tab === "Visuals") V.visual = k; V.simple = false; saveView(); touched(); draw(); $("panel").scrollTop = 0;
}
function item(s) {
  const h = el("h3", {}, s.title), a = el("article", {}, el("div", { className: "row" }, h, ic("star", "Favorite", () => act(() => api("items/" + s.id, "PATCH", { starred: !s.starred })), { className: "ic star", aria: { label: "Favorite", pressed: s.starred } })), el("p", { className: "sub" }, [KINDS[s.kind].replace(/s$/, ""), s.workspace, s.about, s.cost && `${s.cost.toLocaleString()} credits`].filter(Boolean).join(" · ")));
  if (busyNow(s)) a.append(progress(s)); if (s.message) a.append(el("p", { className: "msg" }, s.message));
  if (["image", "video"].includes(s.kind)) a.append(el("div", { className: "pics" }, s.takes.map(t => seeing(s, t)))); else a.append(...s.takes.map(t => sounding(s, t)));
  const again = () => reuse(s), page = s.settings.mode ? "remake" : s.kind;
  a.append(el("div", { className: "tools" },
    page in DEFAULTS && Object.keys(s.settings).length > 0 && btn("Use again", async () => { if (await ask("Replace what's on the page?", `The page will be filled with everything used for "${s.title}".`, "Replace")) again(); }),
    btn("Rename", () => { const i = el("input", { value: s.title, maxLength: 120, className: "rename", aria: { label: "New title" } }); let over = false; const end = ok => { if (over) return; over = true; editing = false; const v = i.value.trim(); if (ok && v && v !== s.title) act(() => api("items/" + s.id, "PATCH", { title: v })); else i.replaceWith(h); }; editing = true; h.replaceWith(i); i.select(); i.onblur = () => end(true); i.onkeydown = e => { if (e.key === "Enter") end(true); if (e.key === "Escape") end(false); }; }),
    btn("Move", e => chooser(e.currentTarget, { list: () => [{ title: "No workspace", text: "" }, ...S.shelf.workspaces], empty: "", pick: x => act(() => api("items/" + s.id, "PATCH", { workspace: x.id ? x.title : "" })) })),
    busyNow(s) ? btn("Stop", () => act(() => api(`items/${s.id}/stop`, "POST"))) : btn("Delete", async () => { if (await ask("Delete this?", `"${s.title}" and everything made from it will be deleted from this computer. This can't be undone.`, "Delete")) act(async () => { await api("items/" + s.id, "DELETE"); if (cur?.s.id === s.id) unload(); }); })));
  return a;
}
function options(sel, list) { const v = sel.value; sel.replaceChildren(...list.map(([a, b]) => el("option", { value: a }, b))); sel.value = list.some(x => x[0] === v) ? v : ""; }
function drawItems() {
  if (editing || [...document.querySelectorAll("#items video")].some(v => !v.paused)) return;
  options($("kind"), [["", "Everything"], ...Object.entries(KINDS)]); options($("space"), [["", "All workspaces"], ...S.shelf.workspaces.map(w => [w.title, w.title])]);
  const q = $("search").value.toLowerCase().trim(), k = $("kind").value, w = $("space").value;
  const show = S.items.filter(s => (!onlyStars || s.starred) && (!k || s.kind === k) && (!w || s.workspace === w) && (!q || [s.title, s.about, s.settings.lyrics, s.settings.script].join(" ").toLowerCase().includes(q)));
  $("items").replaceChildren(...show.map(item)); if (!show.length) $("items").append(el("p", { className: "empty" }, S.items.length ? "Nothing matches." : "Nothing here yet. What you make shows up here, ready to play and download.")); drawProgress(); drawWaves();
}
function drawWaves() {
  const at = cur ? audio.currentTime / (cur.t.seconds || 1) : 0;
  for (const c of document.querySelectorAll(".take canvas")) { const r = c._r, on = same(r._s, r._t); wave(c, c._p, on ? at : 0, "#ff914d", "#77747d"); r.classList.toggle("cur", !!on); const p = r.querySelector(".pp path"), d = on && !audio.paused ? P.pause : P.play; if (p.getAttribute("d") !== d) p.setAttribute("d", d); }
}

/* ---------------------------------------------------------------- player */
const audio = $("audio"); $("play").append(icon("play")); audio.volume = store.get("volume", 1); $("volume").value = audio.volume;
let until = 0; function play(s, t, at) { until = 0; if (!same(s, t)) { cur = { s, t }; audio.src = url(s, t); $("player").hidden = false; $("p-title").textContent = s.title; $("p-take").textContent = "Version " + t.n; } if (at != null) audio.currentTime = at * t.seconds; audio.play().catch(() => {}); tick(); }
const toggle = () => audio.paused ? audio.play() : audio.pause(); function unload() { audio.pause(); audio.removeAttribute("src"); cur = null; $("player").hidden = true; }
function tick() {
  if (until && audio.currentTime >= until) { until = 0; audio.pause(); }
  if (cur) { const d = cur.t.seconds, at = audio.currentTime, w = $("wave"); wave(w, cur.t.peaks, at / d, "#1a1110", "#b9602f"); $("time").textContent = `${clock(at)} / ${clock(d)}`; w.setAttribute("aria-valuemax", d); w.setAttribute("aria-valuenow", Math.round(at)); w.setAttribute("aria-valuetext", clock(at)); $("play").querySelector("path").setAttribute("d", audio.paused ? P.play : P.pause); $("play").setAttribute("aria-label", audio.paused ? "Play" : "Pause"); }
  drawWaves();
}
for (const e of ["timeupdate", "play", "pause", "seeked", "ended"]) audio.addEventListener(e, tick);
$("play").onclick = toggle; $("wave").onclick = e => { audio.currentTime = e.offsetX / $("wave").clientWidth * cur.t.seconds; }; $("wave").onkeydown = e => { const d = { ArrowLeft: -5, ArrowRight: 5 }[e.key]; if (d) { e.preventDefault(); audio.currentTime = Math.max(0, audio.currentTime + d); } };
$("volume").oninput = e => { audio.volume = +e.target.value; store.set("volume", audio.volume); };
addEventListener("keydown", e => { if (e.code === "Space" && cur && !e.target.closest("input,textarea,button,a,select,summary,dialog,video")) { e.preventDefault(); toggle(); } }); addEventListener("resize", () => { tick(); refresh(); });

/* ---------------------------------------------------------------- finish, about, quit */
async function finish(s, t) {
  const c = (on, name, info, disabled) => el("label", { className: "check" }, el("input", { type: "checkbox", checked: on, disabled }), el("span", {}, name, el("small", {}, info)));
  const split = c(S.can_split, "Split into stems", S.can_split ? "Vocals, drums, bass and other, as separate tracks." : "Stem splitting isn't installed.", !S.can_split), midi = c(true, "Make MIDI", "Notes for each track, to use with your own instruments."), master = c(true, "Mix and master", S.ffmpeg ? "One finished song at streaming loudness." : "FFmpeg isn't installed, so this only evens out the level.");
  const v = el("output", { className: "val" }, "40%"), r = el("input", { type: "range", className: "ticks", min: 0, max: 100, step: 5, value: 40, aria: { label: "Cleanup strength" } }); r.oninput = () => v.textContent = r.value + "%"; const on = x => x.querySelector("input").checked;
  if (await dialog(false, el("h2", {}, `Finish "${s.title}"`), el("p", {}, "It's cleaned up first, then:"), split, midi, master, opt("Cleanup strength", "", r, v), ends("Finish it")) === "ok") act(() => api(`items/${s.id}/takes/${t.n}/finish`, "POST", { split: on(split), midi: on(midi), master: on(master), strength: +r.value }));
}
let gone = false;
$("menu").append(icon("dots")); $("menu").onclick = e => pop(e.currentTarget, action("info", "About", () => { const pre = el("pre"); const d = el("details", {}, el("summary", {}, "Open source licenses"), pre); d.ontoggle = async () => { if (!pre.textContent) pre.textContent = (await api("licenses")).text; }; dialog(false, el("h2", {}, "Hyphenated Music Studio"), el("p", {}, `Version ${S.version}. Runs on this computer only.`), el("p", {}, "Everything is saved in ", el("code", {}, S.folder)), d, ends("Close", "")); }), action("pause", "Quit", async () => {
  if (!await ask("Quit Hyphenated Music Studio?", S.now || S.setup?.installing ? "Work in progress will stop. Finished work is safe." : "Everything is saved. Open it again from the desktop icon.", "Quit")) return;
  gone = true; unload(); await api("quit", "POST").catch(() => {}); window.close(); document.querySelector("main").replaceChildren(el("p", { className: "empty" }, "The program has closed. You can close this window."));
}));
for (const i of ["search", "kind", "space"]) $(i).oninput = drawItems; $("stars").onclick = () => { onlyStars = !onlyStars; $("stars").setAttribute("aria-pressed", onlyStars); drawItems(); };

/* ---------------------------------------------------------------- keep up with the server */
let timer, first = true;
async function poll() {
  clearTimeout(timer); if (gone) return;
  try {
    const d = await api("state?rev=" + (S.rev || 0)); if (!d.items) d.items = S.items; const fresh = d.rev !== S.rev, had = JSON.stringify([S.now?.song, S.setup?.installing]); S = d;
    if (first) { first = false; draw(); } else { drawSetup(); if (had !== JSON.stringify([S.now?.song, S.setup.installing])) drawBar(); }
    helped(); fresh ? drawItems() : drawProgress(); if ($("note").textContent.startsWith("Lost")) note("");
  } catch (e) { if (e instanceof TypeError && !/fetch|network/i.test(e.message)) console.error(e); note("Lost contact with the program. Start it again from the desktop icon.", true); }
  clearTimeout(timer); timer = setTimeout(poll, S.now || S.setup?.installing ? 1000 : 3000);
}
poll();
}
