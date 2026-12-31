#!/usr/bin/env python3
"""Regenerate README.md and assets/*.svg from live GitHub data (needs `gh`). `--check` runs the self-check."""
import hashlib, json, math, subprocess, sys, textwrap
import xml.dom.minidom as minidom
from datetime import datetime
from html import escape
from pathlib import Path

USER, NAME = "Horn2208", "Lenny"
SITE = "https://lenny-portfolio-omega.vercel.app/entwurf-4/"
REPOS = ["DropShelf", "tod-app", "ilias-sync-unimannheim", "git-from-scratch"]  # public only
OVERRIDES = {  # repos without a GitHub description
    "tod-app": "SwiftUI prototype for iOS: groups share songs, rate them and compete on a leaderboard. Runs on demo data.",
    "ilias-sync-unimannheim": "Unofficial Python script that downloads the files of your own ILIAS courses into local folders.",
    "git-from-scratch": "Git rebuilt in Java to learn how it works: SHA-1 commits, branches and checkout.",
}
SUBTITLE = ["Small tools, built in public: a drag-and-drop", "shelf for macOS, a song game for iOS, a course", "file sync and a Git rebuilt in Java."]
ROOT = Path(__file__).parent
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"

# Palettes, read from each project (ilias-sync has no branding: its colours are a choice).
DS = {"top": "#262a30", "bottom": "#15181c", "blue": "#2871ed", "sky": "#36b5f7", "button": "#1f62d6", "tray": "#c6d0dd", "tray2": "#9eacc0", "paper": "#f3f1eb"}  # AppIcon, dmg background
TOD = {"bg": "#121014", "surface": "#1c1a20", "surface2": "#262129", "line": "#37313b", "text": "#f4efe6", "dim": "#a99fac", "plum": "#b3527a", "gold": "#e0b64a", "good": "#5ad1a0"}  # Color+Tokens.swift
IL = {"bg": "#0a0f0c", "panel": "#111814", "line": "#2a3a30", "text": "#e6f2ea", "dim": "#9db5a6", "green": "#4ade80"}  # chosen
PF = {"bg": "#fafaf9", "white": "#ffffff", "ink": "#1c1917", "dim": "#57534e", "stone": "#a8a29e", "line": "#e7e5e4", "blue": "#2563eb"}  # live portfolio CSS
GIT = {"top": "#3a160b", "bottom": "#1c0b06", "accent": "#ff5a36", "node": "#b83a1c", "cream": "#fbeee3", "dim": "#d9b3a0", "line": "#7a3a28"}  # chosen
TEXT_PAIRS = [(GIT["cream"], GIT["top"]), (GIT["dim"], GIT["top"]), (GIT["dim"], GIT["bottom"]), (GIT["bottom"], GIT["accent"]), (GIT["bottom"], GIT["cream"]), ("#ffffff", GIT["node"]),
              (DS["paper"], DS["top"]), (DS["tray2"], DS["top"]), ("#ffffff", DS["button"]), (DS["bottom"], DS["paper"]),
              (TOD["text"], TOD["bg"]), (TOD["text"], TOD["surface2"]), (TOD["dim"], TOD["surface"]), (TOD["dim"], TOD["bg"]), (TOD["bg"], TOD["gold"]),
              (IL["text"], IL["panel"]), (IL["dim"], IL["panel"]), (IL["text"], IL["bg"]),
              (PF["ink"], PF["bg"]), (PF["dim"], PF["bg"]), ("#ffffff", PF["ink"]), (PF["ink"], IL["green"]), ("#ffffff", "#a8486f"), ("#ffffff", DS["bottom"])]


def squircle(x, y, w, h, r):
    """Path for a rectangle with continuous (Apple-icon style) corners."""
    e = 1.528665
    r = min(r, w / (2 * e), h / (2 * e))
    # one corner as (distance back along incoming edge, distance along outgoing edge) in units of r
    pts = [(e, 0), (1.088493, 0), (.868407, 0), (.631494, .074911), (.372824, .16906),
           (.16906, .372824), (.074911, .631494), (0, .868407), (0, 1.088493), (0, e)]
    corners = [((x + w, y), (1, 0), (0, 1)), ((x + w, y + h), (0, 1), (-1, 0)),
               ((x, y + h), (-1, 0), (0, -1)), ((x, y), (0, -1), (1, 0))]
    d = ""
    for (cx, cy), (ix, iy), (ox, oy) in corners:
        p = [f"{cx - ix * a * r + ox * b * r:.2f} {cy - iy * a * r + oy * b * r:.2f}" for a, b in pts]
        d += f"{'L' if d else 'M'}{p[0]}C{' '.join(p[1:4])}C{' '.join(p[4:7])}C{' '.join(p[7:])}"
    return d + "Z"


def rect(x, y, w, h, r, fill, extra=""):
    return f'<path d="{squircle(x, y, w, h, r)}" fill="{fill}" {extra}/>'


def text(x, y, s, size, fill="#fff", weight=400, extra="", font=SANS):
    return f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" fill="{fill}" {extra}>{escape(s)}</text>'


def wrap(s, width, lines):
    return textwrap.wrap(s, width, max_lines=lines, placeholder=" …")


def svg(w, h, label, body, css=""):
    # every animation's base state is the complete picture, so "no animation" loses nothing
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(label)}">'
            f'<style>{css}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>{body}</svg>')


def anim(cls, rule, frames, name=None):
    name = name or cls
    return f".{cls}{{animation:{name} {rule}}}@keyframes {name}{{{frames}}}"


def group(cls, body, delay=None):
    style = "" if delay is None else f' style="animation-delay:{delay:.2f}s"'
    return f'<g class="{cls}"{style}>{body}</g>'


FB = "transform-box:fill-box;transform-origin:center;"
GROW = "transform-box:fill-box;transform-origin:0 50%;"


# --- the shared material: entrance, film grain, a light source and a light running along the edge
def entrance(delay):
    return f".in{{transform-origin:50% 50%;animation:in .7s cubic-bezier(.2,.8,.2,1) {delay}s backwards}}@keyframes in{{from{{opacity:.25;transform:scale(.95)}}}}"


def grain(w, h, opacity=.09, rgb=1, freq=".85"):
    return (f'<filter id="gr" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency="{freq}" numOctaves="2" stitchTiles="stitch"/>'
            f'<feColorMatrix values="0 0 0 0 {rgb} 0 0 0 0 {rgb} 0 0 0 0 {rgb} 2.2 0 0 0 -.9"/></filter><rect width="{w}" height="{h}" filter="url(#gr)" opacity="{opacity}"/>')


def glow(ident, cx, cy, rx, ry, color, opacity, cls=""):
    return (f'<radialGradient id="{ident}"><stop stop-color="{color}" stop-opacity="{opacity}"/><stop offset="1" stop-color="{color}" stop-opacity="0"/></radialGradient>'
            f'<ellipse class="{cls}" cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="url(#{ident})"/>')


def rim(shape, color):
    """Light travelling along the card's edge."""
    return "".join(f'<path class="rim" d="{shape}" pathLength="100" fill="none" stroke="{color}" stroke-width="{w}" stroke-opacity="{o}" stroke-linecap="round" stroke-dasharray="16 84"/>'
                   for w, o in [(7, .22), (2.2, 1)])


RIM = ".rim{animation:rim 7s linear infinite}@keyframes rim{to{stroke-dashoffset:-100}}"


def header():
    dots = ""
    for i in range(30):
        x, t = 390 + i * 15, i / 29
        tone = PF["blue"] if i % 7 == 3 else PF["line"] if i % 7 < 3 else PF["stone"]
        col = "".join(f'<circle cx="{x}" cy="{-4 + j * 15 + (i % 2) * 7}" r="{(.5 + 5.2 * t ** 1.5) * (.66 + .34 * math.sin(i * .5 + j * .62)):.2f}"/>' for j in range(22))
        dots += f'<g fill="{tone}" opacity="{.05 + .8 * t:.2f}">' + group("d", col, i * .2 - 8) + "</g>"
    shape = squircle(1, 1, 828, 298, 30)
    body = (f'<clipPath id="c"><path d="{shape}"/></clipPath><g clip-path="url(#c)"><rect width="830" height="300" fill="{PF["ink"]}"/>'
            + glow("a", 760, 40, 330, 250, PF["blue"], .55, "br") + dots + grain(830, 300, .07) + "</g>"
            + text(44, 120, NAME, 92, weight=800, extra='letter-spacing="-2"')
            + "".join(text(46, 180 + i * 40, line, 27, PF["line"]) for i, line in enumerate(SUBTITLE))
            + f'<path d="{shape}" fill="none" stroke="{PF["dim"]}" stroke-width="1.5"/>' + rim(shape, PF["blue"]))
    css = (entrance(0) + RIM + anim("d", "4s ease-in-out infinite", "0%,100%{transform:translateY(-13px);opacity:1}50%{transform:translateY(13px);opacity:.3}")
           + ".br{" + FB + "animation:br 5s ease-in-out infinite}@keyframes br{50%{transform:scale(.7)}}")
    return svg(830, 300, f"{NAME}. {' '.join(SUBTITLE)}", group("in", body), css)


def link_row():
    shape = squircle(1, 1, 828, 68, 22)
    body = (f'<path d="{shape}" fill="{PF["bg"]}" stroke="{PF["stone"]}" stroke-width="1.5"/>' + text(34, 45, SITE.split("/")[2], 28, PF["ink"], 600)
            + group("a", f'<path d="M756 35h38m-13-13l13 13-13 13" fill="none" stroke="{PF["blue"]}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>')
            + rim(shape, PF["blue"]))
    css = entrance(.08) + RIM + anim("a", "1.6s ease-in-out infinite", "50%{transform:translateX(16px)}")
    return svg(830, 70, f"Website: {SITE}", group("in", body), css)


def stars(n):
    return f"{n} star" + ("" if n == 1 else "s") if n else ""


def file_item(kind):
    """A draggable thing drawn around (0,0): document, image or link, with a soft shadow and a pointer."""
    if kind == 0:
        art = (f'<path d="M-30 -40h42l18 18v62h-60z" fill="{DS["paper"]}"/><path d="M12 -40v18h18z" fill="{DS["tray2"]}"/>'
               + "".join(f'<rect x="-20" y="{y}" width="{w}" height="6" rx="3" fill="{DS["blue"]}"/>' for y, w in [(-10, 40), (6, 40), (22, 26)]))
    elif kind == 1:
        art = (rect(-44, -34, 88, 68, 16, "url(#bl)") + f'<circle cx="18" cy="-12" r="9" fill="{DS["paper"]}"/>'
               + f'<path d="M-40 28l26-34 18 22 12-13 24 25z" fill="{DS["bottom"]}" opacity=".55"/>')
    else:
        art = (rect(-48, -24, 96, 48, 20, "url(#sv)")
               + f'<g fill="none" stroke="{DS["blue"]}" stroke-width="6" stroke-linecap="round"><rect x="-28" y="-9" width="32" height="18" rx="9"/><rect x="-4" y="-9" width="32" height="18" rx="9"/></g>')
    shadow = f'<ellipse cy="48" rx="50" ry="10" fill="#000" opacity=".45" filter="url(#so)"/>'
    pointer = group("pt", f'<path d="M14 14v30l8-7 6 13 7-3-6-13h11z" fill="#fff" stroke="{DS["bottom"]}" stroke-width="2"/>')
    return shadow + art + pointer


def vgrad(ident, top, bottom, a=1, b=1):
    return f'<linearGradient id="{ident}" x1="0" y1="0" x2="0" y2="1"><stop stop-color="{top}" stop-opacity="{a}"/><stop offset="1" stop-color="{bottom}" stop-opacity="{b}"/></linearGradient>'


def feature(r):
    shape = squircle(2, 2, 826, 416, 34)
    css = entrance(.16) + RIM
    body = (f'<defs>{vgrad("g", DS["top"], DS["bottom"])}{vgrad("bl", DS["sky"], DS["blue"])}{vgrad("sv", DS["tray"], DS["tray2"])}{vgrad("gl", "#fff", "#fff", .17, .03)}'
            '<filter id="so" x="-60%" y="-200%" width="220%" height="500%"><feGaussianBlur stdDeviation="7"/></filter></defs>'
            f'<clipPath id="c"><path d="{shape}"/></clipPath><g clip-path="url(#c)"><rect width="830" height="420" fill="url(#g)"/>'
            # brushed metal, as on the app icon: noise stretched along x
            + grain(830, 420, .08, 1, ".006 .7") + glow("a", 590, 330, 330, 170, DS["blue"], .7, "br") + "</g>")
    body += text(40, 90, r["name"], 58, DS["paper"], 800, 'textLength="290" lengthAdjust="spacingAndGlyphs"')
    body += text(42, 134, " · ".join(filter(None, ["macOS", stars(r["stars"])])), 25, DS["tray2"], 600)
    x = 40
    for lang in r["languages"][:3]:
        w = len(lang) * 13 + 30
        body += rect(x, 166, w, 44, 14, DS["paper"]) + text(x + w / 2, 195, lang, 22, DS["bottom"], 700, 'text-anchor="middle"')
        x += w + 10
    body += rect(40, 318, 260, 62, 20, DS["button"]) + text(170, 358, "View on GitHub", 26, weight=700, extra='text-anchor="middle"')
    for i, line in enumerate(wrap(r["description"], 34, 4)):
        y = 58 + i * 38
        body += f'<clipPath id="t{i}"><rect class="t" style="animation-delay:{.2 + i * .6:.1f}s" x="370" y="{y - 26}" width="450" height="36"/></clipPath>'
        body += text(372, y, line, 24, DS["paper"], 500, f'clip-path="url(#t{i})"')
    css += ".t{transform-box:fill-box;transform-origin:0 50%;animation:ty .6s steps(28) backwards}@keyframes ty{from{transform:scaleX(0)}}"
    # the floating glass shelf with three slots and the things dragged onto it
    glass = squircle(366, 232, 432, 156, 40)
    shelf = (f'<ellipse cx="582" cy="402" rx="200" ry="14" fill="#000" opacity=".5" filter="url(#so)"/>'
             f'<path d="{glass}" fill="url(#gl)" stroke="{DS["tray2"]}" stroke-opacity=".7" stroke-width="1.5"/>')
    shelf += "".join(rect(x - 56, 258, 112, 104, 26, DS["bottom"], f'fill-opacity=".35" stroke="{DS["tray2"]}" stroke-width="2" stroke-dasharray="6 8" stroke-opacity=".6"') for x in (446, 582, 718))
    items = "".join(f'<g transform="translate({x} 310)">' + group("it", file_item(i), -i * 2) + "</g>" for i, x in enumerate((446, 582, 718)))
    body += f'<g clip-path="url(#c)">{group("fl", shelf + items)}</g>'
    body += f'<path d="{shape}" fill="none" stroke="{DS["tray2"]}" stroke-opacity=".35" stroke-width="1.5"/>' + rim(shape, DS["sky"])
    # things fly in on an arc; the shelf reaches up for each one and dips as it swallows it
    css += anim("fl", "2s ease-in-out infinite", "0%,55%{transform:translateY(-5px)}78%{transform:translateY(9px)}90%{transform:translateY(-10px)}100%{transform:translateY(-5px)}")
    css += anim("it", "6s cubic-bezier(.45,0,.2,1) infinite",
                "0%{transform:translate(-40px,170px) rotate(-22deg);opacity:0}6%{opacity:1}14%{transform:translate(-30px,-8px) rotate(-10deg) scale(1.1)}"
                "20%{transform:translate(-8px,-58px) scale(1.12)}26%{transform:translate(0,5px) scale(.9)}31%,68%{transform:none}"
                "74%{transform:translate(0,-16px) scale(1.08);opacity:1}92%,100%{transform:translate(40px,180px) rotate(18deg);opacity:0}")
    css += ".pt{opacity:0}" + anim("pt", "6s infinite", "0%,30%{opacity:1}34%,66%{opacity:0}70%,100%{opacity:1}")
    css += ".br{" + FB + "animation:br 2s ease-in-out infinite}@keyframes br{50%{transform:scale(.82)}75%{transform:scale(1.06)}}"
    return svg(830, 420, f"{r['name']}: {r['description']}", group("in", body), css)


def card(title, desc, art, theme, action, meta, css, delay=0):
    bg, panel, ink, dim, line, light = theme
    shape = squircle(2, 2, 396, 446, 28)
    body = f'<clipPath id="c"><path d="{shape}"/></clipPath>'
    body += f'<g clip-path="url(#c)"><rect width="400" height="450" fill="{panel}"/><rect width="400" height="260" fill="{bg}"/>{art}</g>'
    size = 26 if len(title) < 20 else 23
    body += text(24, 302, title, size, ink, 700)
    body += "".join(text(24, 334 + i * 24, l, 16.5, dim) for i, l in enumerate(wrap(desc, 41, 3)))
    body += text(24, 424, action + " →", 17, ink, 700) + text(376, 424, meta, 17, dim, extra='text-anchor="end"')
    body += f'<path d="{shape}" fill="none" stroke="{line}" stroke-width="1.5"/>' + rim(shape, light)
    return svg(400, 450, f"{title}: {desc}", group("in", body), entrance(delay) + RIM + css)


def art_songs(r):
    words, n = [], 0
    for line in ["share songs.", "rate them.", "compare."]:
        spans = []
        for w in line.split():
            spans.append(f'<tspan class="w" style="animation-delay:{n * .5 - 5}s">{w}</tspan>')
            n += 1
        words.append(" ".join(spans))
    art = glow("a", 40, 130, 210, 170, TOD["plum"], .65, "br") + glow("b", 390, 40, 170, 130, TOD["gold"], .28, "br")
    art += grain(400, 260, .11)
    art += f'<text x="24" y="38" font-family="{SANS}" font-size="21" font-weight="800" fill="{TOD["text"]}" textLength="352" lengthAdjust="spacingAndGlyphs">{" ".join(words)}</text>'
    # the record: concentric rings of hard colour segments, turning against each other
    art += f'<circle cx="88" cy="115" r="62" fill="{TOD["surface"]}"/>'
    colors = [TOD["plum"], TOD["gold"], TOD["good"], TOD["text"], TOD["surface2"]]
    for k, radius in enumerate([52, 38, 24]):
        ring = "".join(f'<circle cx="88" cy="115" r="{radius}" fill="none" stroke="{colors[(k * 2 + i) % 5]}" stroke-width="13" pathLength="100" stroke-dasharray="{100 / 5} {100 - 100 / 5}" stroke-dashoffset="{-i * 20}"/>' for i in range(5))
        art += group(f"sp s{k}", ring)
    art += f'<circle cx="88" cy="115" r="13" fill="{TOD["gold"]}"/><circle cx="88" cy="115" r="3.5" fill="{TOD["bg"]}"/>'
    art += group("arm", f'<path d="M164 60L124 92" stroke="{TOD["text"]}" stroke-width="4.5" stroke-linecap="round"/><circle cx="164" cy="60" r="8" fill="{TOD["dim"]}"/><circle cx="124" cy="92" r="5" fill="{TOD["gold"]}"/>')

    # the waveform doubles as the progress bar: played part in colour, playhead on top
    def wave(color):
        return "".join(f'<rect class="b" style="animation-delay:-{(i * 7 % 11) / 9:.2f}s" x="{182 + i * 9}" y="{94 - h / 2}" width="5" height="{h}" rx="2.5" fill="{color}"/>'
                       for i, h in enumerate([12 + (i * 17 + 5) % 46 for i in range(22)]))
    art += wave(TOD["line"]) + f'<clipPath id="pl"><rect class="pg" x="182" y="55" width="196" height="80"/></clipPath><g clip-path="url(#pl)">{wave(TOD["gold"])}</g>'
    art += group("ph", f'<rect x="181" y="60" width="2.5" height="68" rx="1" fill="{TOD["text"]}"/>')
    # rating: five steps, the vote hops along
    art += "".join(f'<circle cx="{198 + i * 42}" cy="152" r="9" fill="{TOD["surface2"]}" stroke="{TOD["dim"]}" stroke-width="1.5"/>' for i in range(5))
    art += group("vt", f'<circle cx="198" cy="152" r="13" fill="{TOD["gold"]}"/><circle cx="198" cy="152" r="4.5" fill="{TOD["bg"]}"/>')
    # leaderboard: ranks stay, the climbing row (drawn last) passes over the others
    art += "".join(text(26, 200 + i * 24, str(i + 1), 14, TOD["dim"], 800) for i in range(3))
    for i, (who, color, w) in enumerate([("A", TOD["gold"], 250), ("B", TOD["good"], 200), ("C", TOD["plum"], 150)]):
        y = 184 + i * 24
        row = (rect(44, y, 332, 22, 7, TOD["surface2"], f'stroke="{color}" stroke-opacity=".35"') + f'<circle cx="60" cy="{y + 11}" r="8" fill="{color}"/>'
               + text(60, y + 15, who, 11, TOD["bg"], 800, 'text-anchor="middle"')
               + f'<rect class="sc" x="80" y="{y + 8}" width="{w}" height="6" rx="3" fill="{color}" style="animation-delay:-{i}s"/>')
        art += group(f"r{i}", row)
    spring = "6s cubic-bezier(.3,1.35,.5,1) infinite"
    css = (anim("w", "5s infinite", "0%,30%{fill-opacity:1}45%,70%{fill-opacity:.6}85%,100%{fill-opacity:1}", "lw")
           + ".br{" + FB + "animation:br 3s ease-in-out infinite}@keyframes br{50%{transform:scale(1.18)}}"
           + ".b{" + FB + "animation:v .9s ease-in-out infinite}@keyframes v{50%{transform:scaleY(.3)}}"
           + ".sp{transform-box:view-box;transform-origin:88px 115px}.s0{animation:spin 6s linear infinite}.s1{animation:spin 4s linear infinite reverse}.s2{animation:spin 3s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}"
           + ".arm{transform-box:view-box;transform-origin:164px 60px;animation:arm 3s ease-in-out infinite}@keyframes arm{50%{transform:rotate(-7deg)}}"
           + ".pg{" + GROW + "animation:pg 6s linear infinite}@keyframes pg{from{transform:scaleX(0)}}"
           + anim("ph", "6s linear infinite", "99.9%{transform:translateX(196px)}")
           + anim("vt", "6s cubic-bezier(.5,0,.2,1) infinite", "0%,12%{transform:none}20%,32%{transform:translateX(84px)}40%,52%{transform:translateX(126px)}60%,72%{transform:translateX(168px)}80%,90%{transform:translateX(42px)}100%{transform:none}")
           + ".sc{" + GROW + "animation:sc 3s ease-in-out infinite}@keyframes sc{50%{transform:scaleX(.65)}}"
           + anim("r0", spring, "0%,25%{transform:none}35%,60%{transform:translateY(24px)}70%,85%{transform:translateY(48px)}95%,100%{transform:none}")
           + anim("r1", spring, "0%,25%{transform:none}30%{transform:translate(14px,-12px)}35%,60%{transform:translateY(-24px)}70%,85%{transform:none}95%,100%{transform:none}")
           + anim("r2", spring, "0%,60%{transform:none}65%{transform:translate(14px,-24px)}70%,85%{transform:translateY(-48px)}95%,100%{transform:none}"))
    return art, (TOD["bg"], TOD["surface"], TOD["text"], TOD["dim"], TOD["line"], TOD["gold"]), css


GLYPHS = {"I": "111 010 010 010 010 010 111", "L": "1000 1000 1000 1000 1000 1000 1111", "A": "01110 10001 10001 11111 10001 10001 10001",
          "S": "01111 10000 10000 01110 00001 00001 11110", "Y": "10001 10001 01010 00100 00100 00100 00100",
          "N": "10001 11001 10101 10101 10011 10001 10001", "C": "01111 10000 10000 10000 10000 10000 01111",
          " ": "00 00 00 00 00 00 00"}


def dot_word(word, y, pitch=7):
    """Dot-matrix title: unlit grid, a static blurred copy as phosphor glow, and the lit columns that flicker in steps."""
    cols = []
    for ch in word:
        rows = GLYPHS[ch].split()
        cols += [[row[c] for row in rows] for c in range(len(rows[0]))] + [["0"] * 7]
    cols.pop()
    x0 = 200 - (len(cols) - 1) * pitch / 2

    def dots(i, col, want):
        return "".join(f'<circle cx="{x0 + i * pitch:.1f}" cy="{y + j * pitch}" r="2.9"/>' for j, on in enumerate(col) if on == want)
    off = "".join(dots(i, c, "0") for i, c in enumerate(cols))
    halo = "".join(dots(i, c, "1") for i, c in enumerate(cols))
    lit = "".join(group("p", dots(i, c, "1"), i * .05 - 4) for i, c in enumerate(cols))
    return (f'<g fill="#1a2b20">{off}</g><filter id="ph" x="-20%" y="-60%" width="140%" height="220%"><feGaussianBlur stdDeviation="4"/></filter>'
            f'<g fill="{IL["green"]}" filter="url(#ph)">{halo}</g><g fill="#b9f8cf">{lit}</g>')


def art_clone(r):
    cmd = f"gh repo clone {USER}/{r['name']}"
    art = glow("a", 200, 190, 230, 130, IL["green"], .3, "br") + grain(400, 260, .06)
    art += f'<pattern id="sl" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="1.5" fill="#000"/></pattern><rect width="400" height="260" fill="url(#sl)" opacity=".5"/>'
    art += dot_word("ILIAS SYNC", 24)
    art += rect(16, 84, 368, 40, 14, IL["panel"], f'stroke="{IL["line"]}"')
    art += text(28, 109, "$", 13, IL["green"], 700, font=MONO)
    art += '<clipPath id="ty"><rect class="cv" x="44" y="90" width="334" height="28"/></clipPath>'
    art += text(46, 109, cmd, 12, IL["text"], extra='textLength="324" lengthAdjust="spacingAndGlyphs" clip-path="url(#ty)"', font=MONO)
    # files drop from the terminal into a local folder
    folder = '<path d="M150 174h34l10 11h56v49h-100z" fill="#1f6f43"/>'
    front = f'<path d="M150 196h100v38q0 6-6 6h-88q-6 0-6-6z" fill="{IL["green"]}" fill-opacity=".92"/>'
    doc = f'<path d="M188 128h17l8 8v24h-25z" fill="{IL["text"]}"/><path d="M193 143h15m-15 7h15" stroke="#1f6f43" stroke-width="2.5"/>'
    art += folder + "".join(group("fi", doc, -i) for i in range(2)) + front
    # what the script does, one step at a time
    art += group("stp", rect(268, 176, 112, 24, 8, IL["panel"], f'stroke="{IL["green"]}"'))
    art += "".join(f'<circle cx="280" cy="{188 + i * 24}" r="4" fill="{IL["green"]}"/>' + text(292, 193 + i * 24, w, 14, IL["text"], font=MONO) for i, w in enumerate(["login", "courses", "files"]))
    art += f'<rect x="24" y="247" width="352" height="6" rx="3" fill="{IL["line"]}"/><rect class="pg" x="24" y="247" width="352" height="6" rx="3" fill="{IL["green"]}"/>'
    css = (anim("p", "2s steps(1) infinite", "0%,100%{opacity:1}70%{opacity:.35}80%{opacity:.65}90%{opacity:1}", "pw")
           + ".br{" + FB + "animation:br 2s ease-in-out infinite}@keyframes br{50%{transform:scale(1.2)}}"
           + ".cv{transform-box:fill-box;transform-origin:0 50%;animation:ty 6s infinite}@keyframes ty{0%{transform:scaleX(0);animation-timing-function:steps(40)}30%,100%{transform:scaleX(1)}}"
           + anim("fi", "2s cubic-bezier(.4,0,.7,1) infinite", "0%{transform:translateY(-2px);opacity:0}15%{opacity:1}85%{opacity:1}100%{transform:translateY(72px);opacity:.6}")
           + anim("stp", "6s cubic-bezier(.6,0,.2,1) infinite", "0%,27%{transform:none}33%,60%{transform:translateY(24px)}66%,93%{transform:translateY(48px)}100%{transform:none}")
           + ".pg{" + GROW + "animation:pg 6s linear infinite}@keyframes pg{0%{transform:scaleX(0)}90%,100%{transform:scaleX(1)}}")
    return art, (IL["bg"], IL["panel"], IL["text"], IL["dim"], IL["line"], IL["green"]), css


def art_hash(msg, x, y, start):
    """A 7-character hash whose digits roll like a counter and settle when its commit appears."""
    digest = hashlib.sha1(msg.encode()).hexdigest()
    body, css = "", ""
    for i, final in enumerate(digest[:7]):
        roll = [final] + [digest[(i * 5 + k * 3 + 7) % 40] for k in range(5)] + [final]
        cx = x - 28.8 + i * 9.6
        body += f'<g class="h{msg}" style="animation-delay:{i * .07 - 4.6:.2f}s">' + "".join(
            text(f"{cx:.1f}", y + k * 22, c, 16, GIT["cream"], 600, 'text-anchor="middle"', MONO) for k, c in enumerate(roll)) + "</g>"
    css = (f".h{msg}{{animation:h{msg} 8s infinite}}@keyframes h{msg}{{0%,{start}%{{transform:none;animation-timing-function:cubic-bezier(.2,.7,.2,1)}}"
           f"{start + 16}%,100%{{transform:translateY(-132px)}}}}")
    return f'<clipPath id="k{msg}"><rect x="{x - 36}" y="{y - 15}" width="72" height="20"/></clipPath><g clip-path="url(#k{msg})">{body}</g>', css


def git_card(r):
    """Full-width card: the commit graph from the repo's demo (A, B on main, C on feature, checkout moves HEAD)."""
    shape = squircle(2, 2, 826, 256, 28)
    css = entrance(.45) + RIM
    body = (f'<defs>{vgrad("g", GIT["top"], GIT["bottom"])}<filter id="so" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="6"/></filter></defs>'
            f'<clipPath id="c"><path d="{shape}"/></clipPath><g clip-path="url(#c)"><rect width="830" height="260" fill="url(#g)"/>'
            + glow("a", 620, 130, 300, 200, GIT["accent"], .42, "br") + grain(830, 260, .09) + "</g>")
    for i, line in enumerate([r["name"]]):
        body += text(34, 66, line, 30, GIT["cream"], 800, 'textLength="236" lengthAdjust="spacingAndGlyphs"')
    body += "".join(text(34, 104 + i * 25, l, 17, GIT["dim"]) for i, l in enumerate(wrap(r["description"], 30, 4)))
    body += text(34, 226, "View on GitHub →", 18, GIT["cream"], 700) + text(268, 226, stars(r["stars"]), 16, GIT["dim"], extra='text-anchor="end"')

    main, feature_path = "M390 170H530", "M530 170C595 170 595 80 660 80"
    art = f'<path d="M530 170H706M660 80H706" stroke="{GIT["line"]}" stroke-width="3" stroke-dasharray="3 9" class="fw"/>'
    for cls, d, color in [("e1", main, GIT["accent"]), ("e2", feature_path, GIT["cream"])]:
        art += (f'<path class="{cls}" d="{d}" pathLength="100" fill="none" stroke="{color}" stroke-width="10" stroke-opacity=".5" stroke-dasharray="100 100" filter="url(#so)"/>'
                f'<path class="{cls}" d="{d}" pathLength="100" fill="none" stroke="{color}" stroke-width="4" stroke-dasharray="100 100" stroke-linecap="round"/>')
    for cls, msg, x, y, color, start in [("n1", "A", 390, 170, GIT["accent"], 2), ("n2", "B", 530, 170, GIT["accent"], 17), ("n3", "C", 660, 80, GIT["cream"], 40)]:
        art += group(cls, f'<circle cx="{x}" cy="{y}" r="19" fill="{color}" stroke="{GIT["bottom"]}" stroke-width="4"/>' + text(x, y + 6, msg, 17, GIT["bottom"], 800, 'text-anchor="middle"'))
        digits, roll = art_hash(msg, x, y + 46, start)
        art += group("n" + cls[1], digits)
        css += roll
    for cls, name, y, color in [("bm", "main", 170, GIT["accent"]), ("bf", "feature", 80, GIT["cream"])]:
        art += rect(706, y - 17, 94, 34, 11, color) + text(753, y + 5, name, 15, GIT["bottom"], 800, 'text-anchor="middle"', MONO)
        art += f'<path class="{cls}" d="{squircle(701, y - 22, 104, 44, 15)}" fill="none" stroke="{color}" stroke-width="2"/>'
    head = (rect(722, 119, 62, 24, 8, GIT["bottom"], f'stroke="{GIT["cream"]}" stroke-width="1.5"') + text(753, 136, "HEAD", 13, GIT["cream"], 800, 'text-anchor="middle"', MONO)
            + f'<path d="M747 146h12l-6 7z" fill="{GIT["cream"]}"/>')
    # base position of HEAD is above main; on feature it sits above that pill
    art += group("hd", head)
    for cls, name in [("bm", "main"), ("bf", "feature")]:
        art += text(352, 46, f'checkout("{name}")', 16, GIT["cream"], 600, f'class="t{cls}"' + (' opacity="0"' if cls == "bf" else ""), MONO)
    body += f'<g clip-path="url(#c)">{art}</g>'
    body += f'<path d="{shape}" fill="none" stroke="{GIT["line"]}" stroke-width="1.5"/>' + rim(shape, GIT["accent"])

    # one 8s story, started mid-way (-4.6s) so the first frame shows the whole graph
    t = "8s infinite -4.6s"
    css += anim("e1", "8s ease-in-out -4.6s infinite", "0%,6%{stroke-dashoffset:100;opacity:0}7%{opacity:1}17%,94%{stroke-dashoffset:0;opacity:1}100%{stroke-dashoffset:0;opacity:0}")
    css += anim("e2", "8s ease-in-out -4.6s infinite", "0%,26%{stroke-dashoffset:100;opacity:0}27%{opacity:1}40%,94%{stroke-dashoffset:0;opacity:1}100%{stroke-dashoffset:0;opacity:0}")
    for cls, a in [("n1", 1), ("n2", 16), ("n3", 39)]:
        css += f".{cls}{{{FB}animation:{cls} {t}}}@keyframes {cls}{{0%,{a}%{{transform:scale(.2);opacity:0}}{a + 4}%{{transform:scale(1.2);opacity:1}}{a + 7}%,95%{{transform:none;opacity:1}}100%{{transform:none;opacity:0}}}}"
    on_feature, on_main = "0%,40%{opacity:0}46%,62%{opacity:1}68%,80%{opacity:0}86%,94%{opacity:1}100%{opacity:0}", "0%,40%{opacity:1}46%,62%{opacity:0}68%,80%{opacity:1}86%,94%{opacity:0}100%{opacity:1}"
    css += anim("hd", "8s cubic-bezier(.5,0,.2,1) -4.6s infinite", "0%,40%{transform:none}46%,62%{transform:translateY(-90px)}68%,80%{transform:none}86%,94%{transform:translateY(-90px)}100%{transform:none}")
    css += anim("bf", t, on_feature) + anim("tbf", "8s steps(1) infinite -4.6s", on_feature) + anim("bm", t, on_main) + anim("tbm", "8s steps(1) infinite -4.6s", on_main) + ".bf{opacity:0}"
    css += anim("fw", "1s linear infinite", "to{stroke-dashoffset:-24}")
    css += ".br{" + FB + "animation:br 2s ease-in-out infinite}@keyframes br{50%{transform:scale(1.2)}}"
    return svg(830, 260, f"{r['name']}: {r['description']}", group("in", body), css)


def hub(repos, about):
    """Full-width portfolio card: text on paper at the left, a constellation of the projects at the right."""
    hx, hy = 563, 130
    nodes = [(420, 62), (710, 64), (710, 198), (420, 198)]
    colors = [(DS["bottom"], "#fff", DS["blue"]), ("#a8486f", "#fff", TOD["gold"]), (IL["green"], PF["ink"], "#15803d"), (GIT["node"], "#fff", GIT["accent"])]
    shape = squircle(2, 2, 826, 256, 28)
    css = entrance(.55) + RIM
    art = glow("a", hx, hy, 270, 190, TOD["gold"], .22, "br") + glow("b", 790, 220, 190, 150, PF["blue"], .2, "br") + grain(830, 260, .16, 0)
    art += "".join(f'<circle class="rg" style="animation-delay:-{i}s" cx="{hx}" cy="{hy}" r="92" fill="none" stroke="{PF["stone"]}" stroke-width="1.2"/>' for i in range(3))
    for i, ((x, y), (nx, ny)) in enumerate(zip(nodes, nodes[1:] + nodes[:1])):
        art += f'<path class="ln" style="animation-delay:-{i}s" d="M{x} {y}Q{hx + (x + nx - 2 * hx) * .9:.0f} {hy + (y + ny - 2 * hy) * .9:.0f} {nx} {ny}" fill="none" stroke="{PF["ink"]}" stroke-width="1"/>'
    # small ink dots and four-point stars between the big shapes
    for i, (x, y) in enumerate([(326, 186), (482, 140), (642, 184), (790, 168), (640, 30), (330, 36), (800, 232), (600, 232)]):
        mark = (f'<path d="M{x} {y - 9}q1 8 9 9q-8 1-9 9q-1-8-9-9q8-1 9-9z" fill="{PF["ink"] if i % 4 else PF["blue"]}"/>' if i % 2
                else f'<circle cx="{x}" cy="{y}" r="{3 + i % 3}" fill="{PF["ink"]}"/>')
        art += f'<path d="M{x} {y}L{nodes[i % 4][0]} {nodes[i % 4][1]}" stroke="{PF["stone"]}" stroke-width=".8"/>' + group("sa", mark, -i * .7)
    for i, ((x, y), (_, _, pulse)) in enumerate(zip(nodes, colors)):
        art += f'<path d="M{hx} {hy}L{x} {y}" stroke="{PF["ink"]}" stroke-width="2.5"/><circle class="q{i}" cx="{hx}" cy="{hy}" r="7.5" fill="{pulse}"/>'
        css += f".q{i}{{animation:q{i} 2s ease-in-out -{i * .6}s infinite alternate}}@keyframes q{i}{{to{{transform:translate({x - hx}px,{y - hy}px)}}}}"
    for i, ((x, y), (fill, ink, edge), r) in enumerate(zip(nodes, colors, repos)):
        art += group("nd", rect(x - 82, y - 22, 164, 44, 16, fill, f'stroke="{edge}" stroke-width="3"')
                     + text(x, y + 6, r["name"].replace("-unimannheim", ""), 18, ink, 700, 'text-anchor="middle"'), -i * 1.2)
    art += group("h", f'<circle cx="{hx}" cy="{hy}" r="40" fill="{PF["ink"]}" stroke="{PF["blue"]}" stroke-width="4"/>' + text(hx, hy + 8, NAME, 21, weight=800, extra='text-anchor="middle"'))
    body = f'<clipPath id="c"><path d="{shape}"/></clipPath><g clip-path="url(#c)"><rect width="830" height="260" fill="{PF["bg"]}"/>{art}</g>'
    body += text(34, 100, "Portfolio", 40, PF["ink"], 800) + text(36, 138, about, 20, PF["dim"]) + text(36, 214, "Visit website →", 20, PF["ink"], 700)
    body += f'<path d="{shape}" fill="none" stroke="{PF["stone"]}" stroke-width="1.5"/>' + rim(shape, PF["blue"])
    css += anim("nd", "3.6s ease-in-out infinite", "0%,100%{transform:translateY(-6px)}50%{transform:translateY(6px)}")
    css += ".h{" + FB + "animation:u 2s ease-in-out infinite}@keyframes u{50%{transform:scale(1.09)}}"
    css += ".br{" + FB + "animation:br 4s ease-in-out infinite}@keyframes br{50%{transform:scale(1.2)}}"
    css += f".rg{{transform-origin:{hx}px {hy}px;animation:rg 3s linear infinite;opacity:.6}}@keyframes rg{{from{{transform:scale(.45);opacity:1}}to{{transform:scale(1.7);opacity:0}}}}"
    css += anim("ln", "3s ease-in-out infinite", "0%,100%{opacity:0}50%{opacity:.8}")
    css += ".sa{" + FB + "animation:sa 4s ease-in-out infinite}@keyframes sa{50%{transform:translate(12px,-9px) rotate(90deg)}}"
    return svg(830, 260, f"Portfolio: {about}", group("in", body), css)


def button(label):
    body = rect(1, 1, 198, 50, 17, PF["ink"], f'stroke="{PF["dim"]}" stroke-width="1.5"') + text(100, 33, label, 19, PF["bg"], 600, 'text-anchor="middle"')
    return svg(200, 52, label, body)


def fetch(name):
    def api(path):
        return json.loads(subprocess.check_output(["gh", "api", path], text=True))
    d = api(f"repos/{USER}/{name}")
    assert not d["private"], f"{name} is private, refusing to publish it"
    return {"name": d["name"], "url": d["html_url"], "description": OVERRIDES.get(name) or d["description"] or "",
            "stars": d["stargazers_count"], "forks": d["forks_count"], "homepage": d["homepage"],
            "pushed": datetime.fromisoformat(d["pushed_at"].replace("Z", "+00:00")).strftime("%-d %b %Y"),
            "languages": list(api(f"repos/{USER}/{name}/languages"))}


def img(src, href, alt, width):
    return f'<a href="{escape(href)}"><img src="assets/{src}.svg" width="{width}" alt="{escape(alt)}"></a>'


def build():
    repos = [fetch(n) for n in REPOS]
    drop, tod, ilias, gitr = repos
    cards = {}
    for key, r, art in [("tod-app", tod, art_songs), ("ilias-sync", ilias, art_clone)]:
        picture, theme, css = art(r)
        cards[key] = (card(r["name"], r["description"], picture, theme, "View on GitHub", stars(r["stars"]), css, .25 + len(cards) * .1),
                      r["url"], f"{r['name']}: {r['description']} View on GitHub{', ' * bool(r['stars'])}{stars(r['stars'])}.")
    about = "My portfolio website."
    buttons = [("button-website", "Website", SITE), ("button-repos", "All repositories", f"https://github.com/{USER}?tab=repositories")]
    files = {"header": header(), "link": link_row(), "dropshelf": feature(drop),
             **{k: v[0] for k, v in cards.items()}, "git-from-scratch": git_card(gitr), "portfolio": hub(repos, about), **{k: button(label) for k, label, _ in buttons}}
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    for name, content in files.items():
        minidom.parseString(content)  # never write broken XML
        (assets / f"{name}.svg").write_text(content, encoding="utf-8")
    grid = "\n".join(img(k, href, alt, 400) for k, (_, href, alt) in cards.items())
    foot = "\n".join(img(k, href, label, 180) for k, label, href in buttons)
    (ROOT / "README.md").write_text(f"""<p align="center">
{img("header", SITE, f"{NAME}. {' '.join(SUBTITLE)}", "100%")}
{img("link", SITE, "Visit the website: " + SITE.split("/")[2], "100%")}
</p>

## Projects

<p align="center">
{img("dropshelf", drop["url"], f"{drop['name']} for macOS: {drop['description']} {', '.join(drop['languages'])}. View on GitHub, {stars(drop['stars'])}.", "100%")}
</p>

<p align="center">
{grid}
</p>

<p align="center">
{img("git-from-scratch", gitr["url"], f"{gitr['name']}: {gitr['description']} View on GitHub{', ' * bool(gitr['stars'])}{stars(gitr['stars'])}.", "100%")}
</p>

<p align="center">
{img("portfolio", SITE, f"Portfolio website: {about}", "100%")}
</p>

<p align="center">
{foot}
</p>
""", encoding="utf-8")


def contrast(a, b):
    def lum(c):
        v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        return sum(k * (x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4) for k, x in zip((.2126, .7152, .0722), v))
    lo, hi = sorted((lum(a), lum(b)))
    return (hi + .05) / (lo + .05)


def check():
    bad = [(a, b, round(contrast(a, b), 2)) for a, b in TEXT_PAIRS if contrast(a, b) < 4.5]
    assert not bad, bad
    nasty = 'a <b> & "c" ' * 20
    lines = wrap(nasty, 20, 3)
    assert len(lines) == 3 and all(len(l) <= 20 for l in lines) and lines[-1].endswith("…")
    r = {"name": "x<&>", "description": nasty, "stars": 1, "languages": ["C<"]}
    for s in [header(), link_row(), feature(r), git_card(r), card("t<&", nasty, "", ("#000",) * 6, "a", "b", ""), button('<&"')]:
        minidom.parseString(s)
    assert squircle(0, 0, 100, 100, 999).count("C") == 12
    print("check ok")


if __name__ == "__main__":
    check()
    if "--check" not in sys.argv:
        build()
