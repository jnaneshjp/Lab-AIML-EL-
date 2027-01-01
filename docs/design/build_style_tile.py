"""Build docs/design/style_tile.html (phase U0): `python docs/design/build_style_tile.py --fonts <folder>`.

Why a script and not a hand-written page: rule 1 says no number on screen may be typed by hand. The decision
badges, stone counts and slot rings below come from running the real pipeline on three committed-recipe sample
cases, and the chart reads results/train_stage2_standard.json. Fonts and images are embedded, so the page
works offline. `--fonts` holds the three @fontsource-variable woff2 files.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
from pathlib import Path

import cv2

from jewelinspect.inspect.factory import build_inspector
from jewelinspect.synth.cases import make_case

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RESULT_FILE = "results/train_stage2_standard.json"
FONTS = {"Space Grotesk": "space-grotesk", "Inter": "inter", "JetBrains Mono": "jetbrains-mono"}
ICON = {  # tiny inline icons: colour is never the only signal
    "PASS": "<path d='M5 13l4 4L19 7'/>",
    "REVIEW": "<path d='M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z'/><circle cx='12' cy='12' r='3'/>",
    "REWORK": "<path d='M4 4v6h6M20 20v-6h-6'/><path d='M20 10a8 8 0 0 0-15-3M4 14a8 8 0 0 0 15 3'/>",
    "REJECT": "<path d='M6 6l12 12M18 6L6 18'/>",
}
# slot colour, short code and plain name. Rings are always drawn with the code next to them.
SLOTS = {"ok": ("#4BD07A", "OK", "ok"), "missing": ("#FF5A5A", "MISS", "missing"),
         "misaligned": ("#FF9A3C", "OFF", "misaligned"), "wrong_stone": ("#C084F5", "WRONG", "wrong stone"),
         "tilted": ("#FFE14D", "TILT", "tilted"), "prong_defect": ("#FF6BDA", "PRONG", "prong"),
         "unverified": ("#C4CAD2", "?", "unverified")}
MODELS = {"logreg": "Logistic regression", "random_forest": "Random forest", "svm_rbf": "SVM (RBF)",
          "hist_gb": "Gradient boosting"}


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def icon(name: str) -> str:
    return f"<svg class='ic' viewBox='0 0 24 24' aria-hidden='true'>{ICON[name]}</svg>"


def badge(decision: str, big: bool = False) -> str:
    return f"<span class='badge {decision}{' big' if big else ''}'>{icon(decision)}{decision}</span>"


def inspect_cases(names: list[str]) -> dict:
    """Run the real pipeline; keep the result and a crop around the stones."""
    insp = build_inspector("HALO-01")
    if insp.warnings:
        raise SystemExit(f"models incomplete, refusing to build: {insp.warnings}")
    out = {}
    for name in names:
        img, _ = make_case(name, "HALO-01")
        res, _ = insp.inspect_full(img, data_source="synthetic")
        if insp.warnings:
            raise SystemExit(f"a model failed during inspection, refusing to build: {insp.warnings}")
        cx, cy = next(s.expected_xy for s in res.slots if s.slot_id == "C01")
        x0, y0 = int(cx - 85), int(cy - 85)
        crop = cv2.resize(img[y0:y0 + 170, x0:x0 + 170], (510, 510), interpolation=cv2.INTER_CUBIC)
        jpg = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes()
        out[name] = {"res": res, "jpg": b64(jpg), "origin": (x0, y0)}
    return out


def photo(case: dict) -> str:
    """Crop with slot rings. Good slots get a thin ring; only findings and doubts get a text label."""
    x0, y0 = case["origin"]
    marks, labels = [], []  # labels go last so no ring is drawn over the text
    for s in case["res"].slots:
        x, y, r = (s.expected_xy[0] - x0) * 3, (s.expected_xy[1] - y0) * 3, s.expected_diameter * 1.5 + 4
        # an uncertain slot is drawn in the colour of the status it might be, with a dashed ring
        status = s.uncertain_alt_status if s.uncertain and s.uncertain_alt_status else s.status
        colour, code, _ = SLOTS[status]
        loud = status != "ok"
        dash = "stroke-dasharray='9 6'" if s.uncertain else ""
        marks.append(f"<circle cx='{x:.0f}' cy='{y:.0f}' r='{r:.0f}' stroke='{colour}' "
                     f"stroke-width='{5 if loud else 2.5}' {dash}/>")
        if loud:
            label = f"{s.slot_id} {code}{'?' if s.uncertain else ''}"
            w = 13 * len(label) + 18
            lx, ly = min(x + r * 0.7, 500 - w), min(y + r + 10, 462)
            labels.append(f"<rect x='{lx:.0f}' y='{ly:.0f}' width='{w}' height='34' rx='6' fill='#151E2C' stroke='{colour}' "
                          f"stroke-width='2'/><text x='{lx + 9:.0f}' y='{ly + 24:.0f}'>{label}</text>")
    return (f"<svg class='photo' viewBox='0 0 510 510' role='img' aria-label='HALO-01 sample with slot rings'>"
            f"<image href='data:image/jpeg;base64,{case['jpg']}' width='510' height='510'/>{''.join(marks + labels)}</svg>")


def result_card(title: str, case: dict) -> str:
    r = case["res"]
    differ = r.uncertainty.decision_if_defect != r.uncertainty.decision_if_not_defect
    twice = (f"<div class='twice'><div><small>If the doubt is a defect</small>{badge(r.uncertainty.decision_if_defect)}</div>"
             f"<div><small>If it is not</small>{badge(r.uncertainty.decision_if_not_defect)}</div></div>") if differ else ""
    return (f"<article class='card res'>{photo(case)}<div class='pad'><small>{title}</small>{badge(r.decision, True)}"
            f"<dl><div><dt>Quality score</dt><dd>{r.quality_score:.0f}</dd></div>"
            f"<div><dt>Stones found</dt><dd>{r.found_count}/{r.expected_count}</dd></div></dl>{twice}"
            f"<span class='src'>synthetic</span></div></article>")


def chart() -> str:
    d = json.loads((ROOT / RESULT_FILE).read_text(encoding="utf-8"))
    rows = [(label, d["classical"][k]["val"]["macro_f1"]) for k, label in MODELS.items()]
    rows += [("MobileNetV3", d["cnn"]["val"]["macro_f1"]), ("Fusion (used)", d["fusion"]["val"]["macro_f1"])]
    rows.sort(key=lambda t: t[1])
    bars = "".join(f"<div class='bar{' hi' if 'used' in n else ''}' tabindex='0' title='{html.escape(n)}: {v:.3f} · {RESULT_FILE}'>"
                   f"<span>{html.escape(n)}</span><i><b style='width:{v * 100:.1f}%'></b></i><em>{v:.2f}</em></div>" for n, v in rows)
    return (f"<article class='card pad'><h3>Fusion beats every single stage-2 model</h3>"
            f"<p class='sub'>Macro-F1 on the validation split, scale 0 to 1</p>{bars}"
            f"<footer><span class='src'>{d['data_source']}</span><code>{RESULT_FILE}</code></footer></article>")


def panel(theme: str, cases: dict) -> str:
    names = [("ground", "--bg"), ("card", "--card"), ("text", "--ink"), ("quiet text", "--mute"), ("line", "--line"),
             ("gold accent", "--gold"), ("gold for text", "--goldt")]
    sw = "".join(f"<li><i style='background:var({v})'></i>{n}<code data-v='{v}'></code></li>" for n, v in names)
    slot = "".join(f"<li><i class='ring' style='border-color:{c}'></i><b>{code}</b>{name}</li>" for c, code, name in SLOTS.values())
    return f"""<section class="{theme}"><div class="in">
<h2>{theme.capitalize()} theme</h2>
<div class="results">{result_card("Nothing wrong", cases["pass"])}{result_card("Centre stone missing", cases["missing_centre"])}{result_card("Uncertain accent seat", cases["missing_accent"])}</div>
<div class="two">{chart()}
<article class="card pad"><h3>Controls and states</h3>
<div class="row"><button class="pri">Inspect a piece</button><button>Send to review</button><button class="quiet">Download PDF</button><button disabled>Save</button></div>
<div class="row"><button class="focus">Keyboard focus</button><span class="nav on">Inspect</span><span class="nav">Batch</span></div>
<h3>Decisions</h3><div class="row">{''.join(badge(d) for d in ICON)}</div>
<h3>Data-source labels</h3><div class="row"><span class="src">synthetic</span><span class="src sim">simulated-demo</span><span class="src real">real</span></div>
<h3>No result yet</h3><p class="none">Test-split confusion matrix: not yet measured</p>
<div class="skel" aria-label="Loading placeholder"><i></i><i></i><i></i></div></article></div>
<div class="two"><article class="card pad"><h3>Palette</h3><ul class="sw">{sw}</ul></article>
<article class="card pad"><h3>Slot rings, always with their code</h3><ul class="sw slots">{slot}</ul><p class="sub">Drawn on the photo, so the same in both themes. A dashed ring means the finding is uncertain.</p></article></div>
<div class="card pad type"><div><span class="d1">Every seat, checked</span><small>Space Grotesk 500, headings</small></div>
<div><p>The piece goes to a person only when the doubt could change the decision.</p><small>Inter 400, body text at 16 px</small></div>
<div><span class="mono">0123456789</span><small>JetBrains Mono, metrics with equal-width digits</small></div></div>
</div></section>"""


CSS = """
*{box-sizing:border-box;min-width:0}body{margin:0;font:16px/1.5 Inter,system-ui,sans-serif;overflow-x:clip;background:#F5F2EA}
section{background:var(--bg);color:var(--ink);padding:40px max(4vw,16px)}.in{max-width:1240px;margin:auto;display:grid;gap:24px}
section{--gold:#C9A24A}
.light{color-scheme:light;--bg:#F5F2EA;--card:#FFFFFF;--ink:#151E2C;--mute:#5A6473;--line:#E2DCCD;--goldt:#7A5D16;--sh:0 1px 2px #151e2c14,0 6px 20px #151e2c0f;--bar:#8C95A3;
--P:#1E7B34;--V:#F2B233;--W:#1F62B5;--J:#C22B2B;--on:#fff}
.dark{color-scheme:dark;--bg:#151E2C;--card:#222F43;--ink:#F1EDE4;--mute:#A9B4C4;--line:#3A4A62;--goldt:#C9A24A;--sh:0 1px 2px #0006;--bar:#7788A0;
--P:#5BC27A;--V:#F2B233;--W:#7DB0F2;--J:#F2837B;--on:#151E2C}
h1,h2,h3,.d1{font-family:'Space Grotesk',system-ui,sans-serif;font-weight:500;line-height:1.15;margin:0}
h2{font-size:36px}h3{font-size:18px}h3:not(:first-child){margin-top:20px}p{margin:0}
.sub,small{color:var(--mute);font-size:14px}small{display:block}code{font:13px 'JetBrains Mono',monospace;color:var(--mute);overflow-wrap:anywhere}
.card{background:var(--card);border-radius:12px;box-shadow:var(--sh)}.pad{padding:24px}
.results{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px}.two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px}
.res{overflow:hidden}.photo{display:block;width:100%;background:#3a3538}.photo circle{fill:none}.photo text{font:600 21px 'JetBrains Mono',monospace;fill:#fff}
.badge{display:inline-flex;align-items:center;gap:6px;padding:4px 12px;border-radius:8px;font:600 14px 'Space Grotesk',sans-serif;color:var(--on);width:max-content}
.big{font-size:28px;padding:8px 18px;margin:6px 0 16px;border-radius:12px}.ic{width:1.15em;height:1.15em;fill:none;stroke:currentColor;stroke-width:2.6;stroke-linecap:round;stroke-linejoin:round}
.PASS{background:var(--P)}.REVIEW{background:var(--V);color:#151E2C}.REWORK{background:var(--W)}.REJECT{background:var(--J)}
dl{display:flex;gap:32px;margin:0 0 16px}dt{font-size:14px;color:var(--mute)}dd,.mono{margin:0;font:500 28px 'JetBrains Mono',monospace;font-variant-numeric:tabular-nums}
.twice{display:grid;grid-template-columns:1fr 1fr;gap:12px;border-top:1px solid var(--line);padding:12px 0 16px}.twice small{margin-bottom:6px}
.src{display:inline-block;border:1px solid var(--mute);color:var(--mute);border-radius:99px;padding:1px 10px;font-size:13px}.sim{border-style:dashed}.real{background:var(--ink);color:var(--card)}
.bar{display:grid;grid-template-columns:150px 1fr 44px;gap:12px;align-items:center;padding:6px 0;font-size:14px}.bar i{height:14px}.bar b{display:block;height:100%;background:var(--bar);border-radius:0 4px 4px 0}
.hi b{background:var(--gold)}.hi span,.hi em{font-weight:600}.bar em{font:14px 'JetBrains Mono',monospace;text-align:right}.bar:first-of-type{margin-top:16px}
footer{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-top:16px}
.row{display:flex;flex-wrap:wrap;gap:12px;margin-top:12px;align-items:center}button{font:500 15px Inter,sans-serif;min-height:44px;padding:0 18px;border-radius:8px;border:1px solid var(--mute);background:transparent;color:var(--ink);cursor:pointer}
.pri{background:var(--gold);border-color:var(--gold);color:#151E2C;font-weight:600}.quiet{border-color:transparent;text-decoration:underline;text-underline-offset:4px}button:disabled{opacity:.45;cursor:default}
.focus,button:focus-visible,.bar:focus-visible{outline:3px solid var(--goldt);outline-offset:2px}.nav{padding:10px 16px;border-radius:8px;color:var(--mute)}.on{color:var(--ink);font-weight:600;box-shadow:inset 0 -3px var(--gold);background:var(--bg)}
.none{margin-top:8px;padding:12px 16px;border:1px dashed var(--mute);border-radius:8px;color:var(--mute)}
.skel{display:grid;gap:8px;margin-top:20px}.skel i{height:12px;border-radius:6px;background:var(--line)}.skel i:nth-child(2){width:80%}.skel i:nth-child(3){width:55%}
.sw{list-style:none;margin:16px 0 0;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:12px;font-size:14px}.sw li{display:flex;align-items:center;gap:10px}.sw i{width:36px;height:36px;border-radius:8px;border:1px solid var(--mute);flex:none}
.sw .ring{border-radius:50%;border:4px solid;background:#3a3538}.slots{margin-bottom:16px;grid-template-columns:repeat(auto-fill,minmax(150px,1fr))}.slots b{font:600 13px 'JetBrains Mono',monospace}
.type{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:32px;align-items:end}.d1{display:block;font-size:40px}
@media(max-width:860px){.results,.two,.type{grid-template-columns:minmax(0,1fr)}.bar{grid-template-columns:120px 1fr 40px}}
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fonts", type=Path, required=True)
    fonts = ap.parse_args().fonts
    faces = "".join(f"@font-face{{font-family:'{fam}';font-weight:100 900;src:url(data:font/woff2;base64,"
                    f"{b64(next(fonts.rglob(f'{slug}-latin-wght-normal.woff2')).read_bytes())}) format('woff2')}}"
                    for fam, slug in FONTS.items())
    cases = inspect_cases(["pass", "missing_centre", "missing_accent"])
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>JewelInspect style tile</title>
<meta name="claude:search" content="Style tile for the JewelInspect jewellery inspection app. Shows colours, type, buttons, cards, decision badges, slot rings and one chart, first in the light theme and then in the dark theme.">
<meta name="viewport" content="width=device-width,initial-scale=1"><style>{faces}{CSS}</style></head><body>
{panel("light", cases)}{panel("dark", cases)}
<script>{{for(const c of document.querySelectorAll('[data-v]'))c.textContent=getComputedStyle(c).getPropertyValue(c.dataset.v).trim()}}</script></body></html>"""
    (HERE / "style_tile.html").write_text(page, encoding="utf-8")
    print({k: (v["res"].decision, v["res"].quality_score) for k, v in cases.items()})


if __name__ == "__main__":
    main()
