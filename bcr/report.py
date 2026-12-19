"""A one-page English handoff. The browser can append a ledger of review decisions."""

from base64 import b64encode
from html import escape
from io import BytesIO

from PIL import Image, ImageDraw


def image_tag(pic):
    b = BytesIO()
    pic.convert("RGB").save(b, format="JPEG", quality=92)
    return (
        '<img alt="Study area or patch evidence" src="data:image/jpeg;base64,'
        + b64encode(b.getvalue()).decode()
        + '">'
    )


def crop(pic, d, h, w):
    k = pic.width / w
    left, t, r, b = d["bounds"]
    size = min(max(h, w), max(16, r - left + 6, b - t + 6))
    x = min(max(0, (left + r - size) / 2), max(0, w - size))
    y = min(max(0, (t + b - size) / 2), max(0, h - size))
    out = pic.crop(
        (round(k * x), round(k * y), round(k * (x + size)), round(k * (y + size)))
    ).resize((460, 460), Image.Resampling.NEAREST)
    brush = ImageDraw.Draw(out)
    for ring in d["rings"]:
        pts = [((i - x) * 460 / size, (j - y) * 460 / size) for i, j in ring]
        brush.line(pts, fill="#173335", width=6)
        brush.line(pts, fill="#59ffff", width=3)
    return image_tag(out)


def report(m, rows, details, layers, pics):
    s = m["summary"]
    years = m["years"]
    y0, y1, y2 = years
    h, w = m["shape"]
    meta = m["meta"]
    source = escape(meta["kind"])
    name = escape(m["name"])
    priority = sorted(
        rows,
        key=lambda r: (
            not r["unknown_px"],
            not r["reversed_px"],
            -r["pixels"],
            r["patch_id"],
        ),
    )
    view = (pics or layers)[1].copy()
    view.thumbnail((720, 720))
    draw = ImageDraw.Draw(view)
    for row in reversed(priority):
        x, y = details[row["patch_id"]]["point"]
        x *= view.width / w
        y *= view.height / h
        color = "#ff894b" if row["flag"] != "REPEATED" else "#d6ff6a"
        r = 6 if row == priority[0] else 3
        draw.ellipse((x - r, y - r, x + r, y + r), fill=color, outline="#153737", width=1)
    targets = ", ".join(map(str, m["targets"]))
    lead = f"{s['candidate_px']:,} cells entered the target class set. {s['loss_px']:,} cells left. The net mapped change was {s['net_ha']:+.3f} ha."
    flagged = s["patches"] - s["flags"]["REPEATED"]
    evidence = ""
    if rows:
        first = priority[0]
        pid = first["patch_id"]
        img = pics or layers
        dates = meta.get("dates", years)
        strip = "".join(
            f"<figure>{crop(im, details[pid], h, w)}<figcaption>{date}</figcaption></figure>"
            for im, date in zip(img, dates, strict=False)
        )
        source_name = "Sentinel-2 RGB" if pics else "Classification maps"
        evidence = f"""<h2>First inspection · {pid} &nbsp; / &nbsp; {first["flag"].replace("_", " ").title()}</h2>
        <p>{first["area_ha"]:.3f} ha · {first["repeated_px"]} repeated, {first["reversed_px"]} reversed, {first["unknown_px"]} unknown.
        Cyan outlines the same candidate on each {source_name} view.</p><div class="strip">{strip}</div>"""
    else:
        evidence = "<h2>No candidate gains</h2><p>Check coverage and class definitions before interpreting an empty list.</p>"
    details_text = (
        f"Grid EPSG:{m['epsg']} · {m['resolution']:g} m · targets {targets} · four-neighbour connectivity. "
        f"{s['excluded_pair']:,} cells excluded from the first pair, {s['unknown_px']:,} candidate cells unavailable in {y2}."
    )
    if meta.get("versions"):
        details_text += " Product versions in order " + ", ".join(meta["versions"]) + "."
    if meta.get("method"):
        details_text += " " + meta["method"]
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{name} | Change screening</title>
<style>
*{{box-sizing:border-box}}body{{margin:0 auto;padding:30px;max-width:850px;font:15px/1.45 Arial,sans-serif;color:#163832;background:#fff}}
header,footer,.strip,.summary,.stats{{display:flex;align-items:center;justify-content:space-between;gap:16px}}
header{{color:#00695e;border-bottom:2px solid #177364;padding-bottom:12px;font-size:12px;font-weight:bold;letter-spacing:1.1px}}
h1{{font-size:31px;line-height:1.1;margin:20px 0 7px;overflow-wrap:anywhere}}h2{{font-size:19px;line-height:1.3;margin:13px 0 5px}}
p{{margin:5px 0 10px}}.stats{{background:#edf5ef;border-radius:9px;padding:15px;margin:16px 0}}.stats div{{flex:1}}.stats b{{display:block;font-size:24px}}small,footer,figcaption{{color:#45635b;font-size:12px}}
.summary{{align-items:start}}.summary img{{width:200px;height:184px;border-radius:7px;object-fit:contain;background:#203835}}
.strip{{align-items:start;gap:12px;margin-bottom:13px}}figure{{margin:0;flex:1}}figure img{{width:100%;height:auto;display:block;border-radius:7px}}figcaption{{padding:4px 0}}
footer{{display:block;border-top:1px solid #adc7bc;padding-top:10px;overflow-wrap:anywhere}}.ledger{{break-before:page}}td,th{{text-align:left;padding:7px;border-bottom:1px solid #c9dcd8;overflow-wrap:anywhere}}table{{border-collapse:collapse;width:100%;table-layout:fixed}}tr{{break-inside:avoid}}
@page{{size:A4;margin:13mm}}@media print{{body{{padding:0;font-size:13px}}.stats{{print-color-adjust:exact}}.summary img{{width:184px;height:170px}}h1{{font-size:28px}}}}
@media screen and (max-width:600px){{body{{padding:14px}}.stats{{display:grid;grid-template-columns:1fr 1fr}}.summary{{display:block}}.summary img{{width:100%;height:260px}}header{{font-size:10px}}}}
</style><header><span>BUILT-UP CHANGE REVIEW</span><span>SCREENING BRIEF &nbsp; / &nbsp; {source}</span></header>
<h1>{name} · {y0}–{y2}</h1>
<p>{source} entries from {y0} to {y1} with a {y2} follow-up. {lead}</p>
<div class="stats"><div><b>{s["patches"]:,}</b>Candidate patches</div><div><b>{s["area_ha"]:,.3f}</b>Gross entry, ha</div><div><b>{flagged}</b>Need closer review</div><div><b>{s["valid_pair"]:,}</b>Valid pair cells</div></div>
<div class="summary">{image_tag(view)}<section><h2>Review priorities</h2>
<p>{s["flags"]["REPEATED"]} patches retained the target throughout their footprint. {s["flags"]["REVERSED"]} fully reverted, {s["flags"]["MIXED"]} had mixed evidence and {s["flags"]["NO_FOLLOWUP"]} lacked follow-up coverage.</p>
<p>Inspect gaps and reversals first. Excluding the {s["singles"]} single-cell patches would hide {s["singles"] * s["cell_ha"]:.3f} ha. Check dated imagery before confirming construction.</p>
<small>Orange marks exceptions. Lime marks repeated entries. Markers show location only.</small></section></div>
{evidence}
<footer><p><b>Interpretation.</b> This brief measures map transitions. The third year shares the source product. Confirmation requires independent evidence. {escape(details_text)}</p>
<p>{escape(meta["credit"])}</p>Built-up Change Review {m["version"]} &nbsp; / &nbsp; {m["run_id"]}</footer>
<!--REVIEW_LEDGER--></html>"""
