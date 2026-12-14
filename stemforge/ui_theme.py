"""The look of the web app: black background, neon cyan / magenta / lime accents.

Fonts are the ones already on your computer (no web fonts), so opening the app loads nothing from the internet.
The theme is the same in the browser's light and dark mode.
"""

from __future__ import annotations

import gradio as gr

BLACK = "#04040a"
PANEL = "#0b0b16"
PANEL_2 = "#11111f"
LINE = "rgba(0, 240, 255, 0.16)"
TEXT = "#ecebff"
MUTED = "#9a9ac0"
CYAN = "#00f0ff"
MAGENTA = "#ff2bd6"
LIME = "#39ff14"
VIOLET = "#a855ff"
AMBER = "#ffb000"

NEON_CYAN = gr.themes.Color(c50="#e6feff", c100="#c2fcff", c200="#8af8ff", c300="#4ff4ff", c400="#1af1ff",
                            c500=CYAN, c600="#00c4d1", c700="#0097a1", c800="#006a71", c900="#003e42",
                            c950="#001f21", name="neon_cyan")
NEON_MAGENTA = gr.themes.Color(c50="#fff0fc", c100="#ffd1f6", c200="#ffa3ee", c300="#ff75e5", c400="#ff4cdd",
                               c500=MAGENTA, c600="#d91fb4", c700="#a8188c", c800="#771163", c900="#460a3a",
                               c950="#23051d", name="neon_magenta")
NIGHT = gr.themes.Color(c50=TEXT, c100="#d4d4ee", c200="#b8b8dc", c300=MUTED, c400="#7272a0", c500="#4f4f78",
                        c600="#33334f", c700="#22223a", c800=PANEL_2, c900=PANEL, c950=BLACK, name="night")

FONT = ["Inter", "Segoe UI", "SF Pro Text", "Helvetica Neue", "ui-sans-serif", "system-ui", "sans-serif"]
MONO = ["JetBrains Mono", "SF Mono", "Cascadia Code", "Consolas", "ui-monospace", "monospace"]

GRADIENT = f"linear-gradient(90deg, {CYAN} 0%, {VIOLET} 50%, {MAGENTA} 100%)"

_VARS = dict(
    body_background_fill=BLACK,
    body_text_color=TEXT,
    body_text_color_subdued=MUTED,
    background_fill_primary=PANEL,
    background_fill_secondary=PANEL_2,
    border_color_primary=LINE,
    border_color_accent=CYAN,
    border_color_accent_subdued="rgba(0, 240, 255, 0.35)",
    color_accent=CYAN,
    color_accent_soft="rgba(0, 240, 255, 0.10)",
    link_text_color=CYAN,
    link_text_color_hover=MAGENTA,
    link_text_color_visited=VIOLET,
    link_text_color_active=MAGENTA,
    code_background_fill=PANEL_2,
    block_background_fill=PANEL,
    block_border_color=LINE,
    block_border_width="1px",
    block_radius="16px",
    block_shadow="0 0 0 1px rgba(0,240,255,0.04), 0 8px 30px rgba(0,0,0,0.55)",
    block_label_background_fill="rgba(0, 240, 255, 0.08)",
    block_label_border_color="rgba(0, 240, 255, 0.25)",
    block_label_text_color=CYAN,
    block_title_text_color=CYAN,
    block_info_text_color=MUTED,
    panel_background_fill=PANEL,
    panel_border_color=LINE,
    accordion_text_color=TEXT,
    input_background_fill="#070710",
    input_background_fill_focus="#0a0a18",
    input_background_fill_hover="#0a0a16",
    input_border_color="rgba(168, 85, 255, 0.30)",
    input_border_color_hover="rgba(0, 240, 255, 0.55)",
    input_border_color_focus=CYAN,
    input_shadow_focus=f"0 0 0 1px {CYAN}, 0 0 18px rgba(0,240,255,0.35)",
    input_placeholder_color="#5c5c85",
    button_primary_background_fill=GRADIENT,
    button_primary_background_fill_hover=f"linear-gradient(90deg, {MAGENTA} 0%, {VIOLET} 50%, {CYAN} 100%)",
    button_primary_text_color="#05050b",
    button_primary_text_color_hover="#05050b",
    button_primary_border_color="transparent",
    button_primary_shadow="0 0 18px rgba(0,240,255,0.45), 0 0 36px rgba(255,43,214,0.25)",
    button_primary_shadow_hover="0 0 26px rgba(255,43,214,0.6), 0 0 48px rgba(0,240,255,0.35)",
    button_secondary_background_fill="rgba(0, 240, 255, 0.06)",
    button_secondary_background_fill_hover="rgba(0, 240, 255, 0.14)",
    button_secondary_text_color=CYAN,
    button_secondary_text_color_hover=TEXT,
    button_secondary_border_color="rgba(0, 240, 255, 0.45)",
    button_secondary_border_color_hover=CYAN,
    button_secondary_shadow_hover="0 0 18px rgba(0,240,255,0.35)",
    checkbox_background_color="#070710",
    checkbox_background_color_selected=MAGENTA,
    checkbox_border_color="rgba(168, 85, 255, 0.55)",
    checkbox_border_color_selected=MAGENTA,
    checkbox_border_color_focus=CYAN,
    checkbox_label_background_fill="#0a0a16",
    checkbox_label_background_fill_hover="#11111f",
    checkbox_label_background_fill_selected="rgba(255, 43, 214, 0.14)",
    checkbox_label_border_color="rgba(168, 85, 255, 0.25)",
    checkbox_label_border_color_selected=MAGENTA,
    checkbox_label_text_color=TEXT,
    checkbox_label_text_color_selected=TEXT,
    slider_color=CYAN,
    table_border_color="rgba(0, 240, 255, 0.18)",
    table_even_background_fill=PANEL,
    table_odd_background_fill="#0e0e1b",
    table_text_color=TEXT,
    loader_color=MAGENTA,
    stat_background_fill=GRADIENT,
    error_background_fill="rgba(255, 43, 214, 0.08)",
    error_border_color=MAGENTA,
    error_text_color="#ff8ae9",
    shadow_drop="0 0 12px rgba(0,240,255,0.15)",
)


def theme() -> gr.themes.Base:
    t = gr.themes.Base(primary_hue=NEON_CYAN, secondary_hue=NEON_MAGENTA, neutral_hue=NIGHT,
                       radius_size=gr.themes.sizes.radius_lg, font=FONT, font_mono=MONO)
    both = {}
    for k, v in _VARS.items():
        both[k] = v
        if hasattr(t, f"{k}_dark"):               # same look whatever the browser's light/dark setting
            both[f"{k}_dark"] = v
    return t.set(**both)


CSS = f"""
/* ---------- page */
body, .gradio-container {{ background: {BLACK} !important; }}
.gradio-container {{
  background:
    radial-gradient(1200px 600px at 8% -10%, rgba(0,240,255,0.13), transparent 60%),
    radial-gradient(900px 500px at 100% 0%, rgba(255,43,214,0.12), transparent 60%),
    radial-gradient(900px 700px at 50% 110%, rgba(168,85,255,0.10), transparent 60%),
    {BLACK} !important;
  max-width: 1440px !important;
}}
.gradio-container::before {{       /* faint scanline grid */
  content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 0;
  background-image: linear-gradient(rgba(0,240,255,0.035) 1px, transparent 1px),
                    linear-gradient(90deg, rgba(0,240,255,0.035) 1px, transparent 1px);
  background-size: 44px 44px;
  mask-image: radial-gradient(ellipse at 50% 0%, black 30%, transparent 75%);
}}
footer {{ opacity: .45; }}

/* ---------- title */
#title h1 {{
  margin-bottom: 0; font-size: 2.6rem !important; font-weight: 800; letter-spacing: -0.02em;
  background: linear-gradient(90deg, {CYAN}, {VIOLET} 45%, {MAGENTA} 75%, {LIME});
  -webkit-background-clip: text; background-clip: text; color: transparent !important;
  filter: drop-shadow(0 0 18px rgba(0,240,255,0.35)) drop-shadow(0 0 28px rgba(255,43,214,0.25));
}}
#title p {{ margin-top: .3rem; color: {MUTED}; }}
#chips {{ font-size: .88rem; }}
#chips p {{ color: {MUTED}; }}
.st-ok {{ color: {LIME}; text-shadow: 0 0 10px rgba(57,255,20,0.55); font-weight: 600; }}
.st-off {{ color: {AMBER}; text-shadow: 0 0 10px rgba(255,176,0,0.45); font-weight: 600; }}
#title h1::before {{               /* neon equalizer logo */
  content: ""; display: inline-block; width: .95em; height: .82em; margin-right: .32em; vertical-align: -0.04em;
  background:
    linear-gradient({CYAN}, {CYAN}) 0% 100% / 19% 55% no-repeat,
    linear-gradient({VIOLET}, {VIOLET}) 33% 100% / 19% 100% no-repeat,
    linear-gradient({MAGENTA}, {MAGENTA}) 66% 100% / 19% 70% no-repeat,
    linear-gradient({LIME}, {LIME}) 100% 100% / 19% 40% no-repeat;
  animation: eq 1.6s ease-in-out infinite alternate;
}}
@keyframes eq {{
  0%   {{ background-size: 19% 55%, 19% 100%, 19% 70%, 19% 40%; }}
  33%  {{ background-size: 19% 90%, 19% 45%, 19% 100%, 19% 65%; }}
  66%  {{ background-size: 19% 35%, 19% 80%, 19% 50%, 19% 100%; }}
  100% {{ background-size: 19% 75%, 19% 60%, 19% 85%, 19% 30%; }}
}}
@media (prefers-reduced-motion: reduce) {{ #title h1::before, #dropzone {{ animation: none; }} }}

/* ---------- drop zone */
#dropzone {{
  position: relative; border-radius: 20px !important; padding: 14px 16px 10px !important; margin: 8px 0 18px;
  background: linear-gradient({PANEL}, {PANEL}) padding-box,
              linear-gradient(120deg, {CYAN}, {VIOLET}, {MAGENTA}, {LIME}, {CYAN}) border-box !important;
  border: 2px dashed transparent !important;
  box-shadow: 0 0 24px rgba(0,240,255,0.18), 0 0 48px rgba(255,43,214,0.10), inset 0 0 30px rgba(0,240,255,0.05);
  animation: neonpulse 4s ease-in-out infinite;
}}
#dropzone:hover {{ box-shadow: 0 0 34px rgba(0,240,255,0.35), 0 0 70px rgba(255,43,214,0.22); }}
@keyframes neonpulse {{
  0%, 100% {{ box-shadow: 0 0 22px rgba(0,240,255,0.18), 0 0 44px rgba(255,43,214,0.10); }}
  50%      {{ box-shadow: 0 0 30px rgba(255,43,214,0.24), 0 0 60px rgba(0,240,255,0.14); }}
}}
#drop-title h3 {{
  margin: 0 4px 8px !important; font-size: 1.25rem !important; letter-spacing: .02em; color: {TEXT} !important;
  text-shadow: 0 0 12px rgba(0,240,255,0.55);
}}
#dropzone .wrap, #dropzone [data-testid="file-upload"] {{ color: {CYAN} !important; }}
#dropzone > div {{ background: transparent !important; }}

/* ---------- tabs */
button[role="tab"] {{ font-size: 1rem !important; color: {MUTED} !important; letter-spacing: .02em; }}
button[role="tab"][aria-selected="true"] {{
  color: {CYAN} !important; text-shadow: 0 0 12px rgba(0,240,255,0.7);
  border-bottom: 2px solid {CYAN} !important; box-shadow: 0 6px 16px -8px rgba(0,240,255,0.9);
}}

/* ---------- blocks and labels */
.block {{ backdrop-filter: blur(6px); }}
label span, .block-title, [data-testid="block-info"] {{ letter-spacing: .01em; }}
.prose, .prose p, .prose li {{ color: {TEXT}; }}
.prose strong {{ color: #ffffff; }}
.prose h1, .prose h2, .prose h3, .prose h4 {{ color: {CYAN} !important; text-shadow: 0 0 10px rgba(0,240,255,0.35); }}
.prose code {{ color: {LIME}; background: rgba(57,255,20,0.08); }}
.prose table th {{ color: {MAGENTA} !important; background: rgba(255,43,214,0.06); }}
input[type="range"] {{ accent-color: {CYAN}; }}

/* ---------- buttons */
.big-btn, #go {{
  font-size: 1.15rem !important; font-weight: 800 !important; min-height: 56px; letter-spacing: .04em;
  text-transform: uppercase; border-radius: 14px !important;
}}
.big-btn:hover {{ transform: translateY(-1px); }}

/* ---------- notes, status */
.small-note {{ opacity: .9; font-size: .9rem; }}
.step-note {{ color: {MUTED}; font-size: .92rem; margin: -.25rem 0 .5rem; border-left: 2px solid {MAGENTA};
             padding-left: .6rem; display: block; }}

/* ---------- info buttons */
.info-btn {{ border: none !important; box-shadow: none !important; background: transparent !important; }}
.info-btn > button {{ font-size: .88rem; color: {LIME} !important; padding: 4px 8px !important; opacity: .9; }}
.info-btn > button:hover {{ text-shadow: 0 0 10px rgba(57,255,20,0.8); opacity: 1; }}
.info-btn td, .info-btn th, .prose td, .prose th {{
  word-break: normal !important; overflow-wrap: normal !important; hyphens: none !important;
}}
.info-btn td:first-child, .prose td:first-child {{ min-width: 8.5em; }}

/* ---------- audio */
.waveform-container, [data-testid="waveform-Audio"] {{ filter: drop-shadow(0 0 6px rgba(0,240,255,0.35)); }}

/* ---------- AI detector cards */
.det-card {{ border: 1px solid {LINE}; border-radius: 18px; padding: 16px 18px; margin: 0 0 16px;
            background: linear-gradient(160deg, rgba(0,240,255,0.05), rgba(255,43,214,0.04)), {PANEL}; }}
.det-card.ai {{ box-shadow: 0 0 26px rgba(255,43,214,0.28); border-color: rgba(255,43,214,0.55); }}
.det-card.human {{ box-shadow: 0 0 26px rgba(57,255,20,0.22); border-color: rgba(57,255,20,0.5); }}
.det-card.unsure {{ box-shadow: 0 0 26px rgba(255,176,0,0.22); border-color: rgba(255,176,0,0.5); }}
.det-head {{ display: flex; justify-content: space-between; align-items: baseline; gap: 12px; margin-bottom: 10px; }}
.det-file {{ color: {TEXT}; font-weight: 700; font-size: 1.05rem; word-break: break-all; }}
.det-verdict {{ font-weight: 800; letter-spacing: .03em; text-transform: uppercase; font-size: .95rem; white-space: nowrap; }}
.det-card.ai .det-verdict {{ color: {MAGENTA}; text-shadow: 0 0 12px rgba(255,43,214,0.7); }}
.det-card.human .det-verdict {{ color: {LIME}; text-shadow: 0 0 12px rgba(57,255,20,0.6); }}
.det-card.unsure .det-verdict {{ color: {AMBER}; text-shadow: 0 0 12px rgba(255,176,0,0.6); }}
.det-agree {{ color: {MUTED}; font-size: .88rem; margin: 6px 0 12px; }}
.det-bar {{ position: relative; height: 14px; border-radius: 8px; background: #15152a; overflow: visible; }}
.det-bar.big {{ height: 22px; }}
.det-bar span {{ position: absolute; right: 8px; top: 50%; transform: translateY(-50%); font-size: .75rem; color: {TEXT};
                font-weight: 700; text-shadow: 0 0 6px #000; }}
.det-bar.big span {{ font-size: .95rem; }}
.det-bar.off {{ background: repeating-linear-gradient(45deg, #101020 0 6px, #0b0b16 6px 12px); }}
.det-bar.off span {{ color: {MUTED}; font-weight: 400; }}
.det-fill {{ height: 100%; border-radius: 8px; background: linear-gradient(90deg, {LIME}, {AMBER} 50%, {MAGENTA});
             box-shadow: 0 0 12px rgba(255,43,214,0.35); }}
.det-mark {{ position: absolute; top: -3px; bottom: -3px; width: 3px; background: #fff; border-radius: 2px;
             box-shadow: 0 0 8px #fff; transform: translateX(-1px); }}
.det-row {{ display: grid; grid-template-columns: minmax(180px, 38%) 1fr; gap: 12px; align-items: center; margin: 8px 0; }}
.det-name {{ color: {TEXT}; font-size: .9rem; }}
.det-name small {{ display: block; color: {MUTED}; font-size: .75rem; }}

/* ---------- scrollbars */
::-webkit-scrollbar {{ width: 10px; height: 10px; }}
::-webkit-scrollbar-track {{ background: {BLACK}; }}
::-webkit-scrollbar-thumb {{ background: linear-gradient({CYAN}, {MAGENTA}); border-radius: 10px; }}
"""
