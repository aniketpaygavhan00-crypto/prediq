"""Generates the PREDIQ logo files (SVG, wordmark converted to outlines).  Needs: pip install fonttools"""
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

FONT = "/usr/share/fonts/opentype/inter/InterDisplay-ExtraBold.otf"
OUT = Path(__file__).parent
MARK = """
  <rect width="64" height="64" rx="16" fill="url(#g)"/>
  <path d="M30 14 L52 25 L30 36 L8 25 Z" fill="#fff"/>
  <path d="M17 31 V40 Q17 45.5 30 47.5 Q43 45.5 43 40 V31 L30 37.5 Z" fill="#fff" fill-opacity=".86"/>
  <path d="M54 48 V36.5" fill="none" stroke="#fbbf24" stroke-width="3.2" stroke-linecap="round"/>
  <path d="M49.3 41 L54 36 L58.7 41" fill="none" stroke="#fbbf24" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>"""
DEFS = ('<linearGradient id="g" x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse">'
        '<stop offset="0" stop-color="#4f46e5"/><stop offset="1" stop-color="#06b6d4"/></linearGradient>')


def outline(text, size, x0, base, tracking=0.2):
    font = TTFont(FONT)
    gs, cmap, hmtx = font.getGlyphSet(), font.getBestCmap(), font["hmtx"]
    k, x, d = size / font["head"].unitsPerEm, x0, []
    for ch in text:
        n = cmap[ord(ch)]
        pen = SVGPathPen(gs)
        gs[n].draw(TransformPen(pen, (k, 0, 0, -k, x, base)))
        d.append(pen.getCommands())
        x += hmtx[n][0] * k + tracking
    return " ".join(d), x - tracking


def svg(w, body, defs=DEFS):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} 64" width="{w}" height="64" role="img" '
            f'aria-label="PREDIQ"><title>PREDIQ</title><defs>{defs}</defs>{body}</svg>\n')


(OUT / "prediq-icon.svg").write_text(svg(64, MARK))
(OUT / "favicon.svg").write_text(svg(64, MARK))
pred, x1 = outline("PRED", 40, 78, 45)
iq, x2 = outline("IQ", 40, x1, 45)
grad = (f'<linearGradient id="ge" x1="{x1:.0f}" y1="10" x2="{x2:.0f}" y2="50" gradientUnits="userSpaceOnUse">'
        '<stop offset="0" stop-color="#4f46e5"/><stop offset="1" stop-color="#06b6d4"/></linearGradient>')
(OUT / "prediq-logo.svg").write_text(svg(int(x2 + 6), f'{MARK}<path d="{pred}" fill="#0f1430"/><path d="{iq}" fill="url(#ge)"/>', DEFS + grad))
