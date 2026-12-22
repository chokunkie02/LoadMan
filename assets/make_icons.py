"""Render LoadMan (B: 3D box) and LuemPlian (A: gradient tile, on/paused) logos to PNG + ICO.
Uses headless Edge to rasterise SVG at 1024px, Pillow to downscale and pack .ico."""
import pathlib, subprocess, sys
from PIL import Image

OUT = pathlib.Path(__file__).parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
NAVY = "#1F3B57"
TH = "font-family:'Leelawadee UI';font-weight:700"
EN = "font-family:'Segoe UI Variable Display','Segoe UI';font-weight:700"

DEFS = """<defs>
<filter id="sh" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="2.5" stdDeviation="2.5" flood-color="#000" flood-opacity=".28"/></filter>
<filter id="sh2" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="3" stdDeviation="3.5" flood-color="#0b2a1f" flood-opacity=".35"/></filter>
<linearGradient id="gloss" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".35"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient>
<linearGradient id="green2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5BF0B0"/><stop offset="1" stop-color="#0E9F67"/></linearGradient>
<linearGradient id="boxf" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFC27A"/><stop offset="1" stop-color="#F0812E"/></linearGradient>
<linearGradient id="boxb" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#C9631E"/><stop offset="1" stop-color="#A44E14"/></linearGradient>
<linearGradient id="boxl" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#FFD39E"/><stop offset="1" stop-color="#F6A55C"/></linearGradient>
<linearGradient id="yellow" x1="0" y1="0" x2=".4" y2="1"><stop offset="0" stop-color="#FFD84D"/><stop offset="1" stop-color="#F59E0B"/></linearGradient>
<linearGradient id="gray" x1="0" y1="0" x2=".4" y2="1"><stop offset="0" stop-color="#C9CFD6"/><stop offset="1" stop-color="#7E8892"/></linearGradient>
</defs>"""

ARROW = "M-11,-30h22a4,4 0 0 1 4,4v20h13a3,3 0 0 1 2.2,5l-26,28a5,5 0 0 1 -7.4,0l-26,-28a3,3 0 0 1 2.2,-5h13v-20a4,4 0 0 1 4,-4z"

# LoadMan (แบบ B): กล่องพัสดุส้ม 3 มิติ + ลูกศรเขียวพุ่งลง ไม่มีกรอบ
LOADMAN = (
    '<g filter="url(#sh2)" transform="translate(60,59) scale(1.05) translate(-60,-57.4)">'
    '<path d="M20,58l40,-12 40,12 -40,12z" fill="url(#boxb)"/>'
    f'<path transform="translate(60,40) scale(1.05)" d="{ARROW}" fill="url(#green2)" stroke="#fff" stroke-width="3.5" stroke-linejoin="round"/>'
    '<path d="M20,58l40,12v38l-36,-11a6,6 0 0 1 -4,-6z" fill="url(#boxl)"/>'
    '<path d="M100,58l-40,12v38l36,-11a6,6 0 0 0 4,-6z" fill="url(#boxf)"/>'
    '<path d="M20,58l40,12 -10,13 -40,-12z" fill="#FFE0B8"/>'
    '<path d="M100,58l-40,12 10,13 40,-12z" fill="#FFB86E"/>'
    '</g>')

SWAP = ('<path d="M74,26a30,30 0 0 1 20,24" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round"/>'
        '<path d="M86,49l8,7 6,-10" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M46,94a30,30 0 0 1 -20,-24" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round"/>'
        '<path d="M34,71l-8,-7 -6,10" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>')


def luem(on):
    """ลืมเปลี่ยน (แบบ A): ไอคอนเหลี่ยมไล่สีเหลือง (หยุดอยู่ = เทา) + ก ↔ A สีขาว"""
    fill = "yellow" if on else "gray"
    return (f'<rect x="8" y="8" width="104" height="104" rx="28" fill="url(#{fill})"/>'
            '<rect x="8" y="8" width="104" height="104" rx="28" fill="url(#gloss)"/>'
            '<rect x="8.75" y="8.75" width="102.5" height="102.5" rx="27.3" fill="none" stroke="#fff" stroke-opacity=".25" stroke-width="1.5"/>'
            '<g filter="url(#sh)">'
            f'<text x="44" y="64" text-anchor="middle" style="{TH};font-size:46px;fill:#fff">ก</text>'
            f'<text x="77" y="98" text-anchor="middle" style="{EN};font-size:40px;fill:#fff">A</text>'
            + SWAP + '</g>')

def luem_small(on):
    """ขนาด 16–24px (ถาดข้างนาฬิกา): ตัวอักษรใหญ่ ลูกศรเดียว ไม่งั้นเบียดจนอ่านไม่ออก"""
    fill = "yellow" if on else "gray"
    return (f'<rect x="4" y="4" width="112" height="112" rx="28" fill="url(#{fill})"/>'
            '<rect x="4" y="4" width="112" height="112" rx="28" fill="url(#gloss)"/>'
            '<g filter="url(#sh)">'
            f'<text x="38" y="66" text-anchor="middle" style="{TH};font-size:64px;fill:#fff">ก</text>'
            f'<text x="84" y="108" text-anchor="middle" style="{EN};font-size:56px;fill:#fff">A</text>'
            '<path d="M72,18a32,32 0 0 1 26,22" fill="none" stroke="#fff" stroke-width="9" stroke-linecap="round"/>'
            '<path d="M86,40l12,6 6,-14" fill="none" stroke="#fff" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>'
            '</g>')


DESIGNS = {"loadman": LOADMAN, "luemplian-on": luem(True), "luemplian-paused": luem(False)}
SMALL = {"luemplian-on": luem_small(True), "luemplian-paused": luem_small(False)}
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]
SMALL_SIZES = (16, 20, 24)


def render(name, body, small=None):
    big = raster(name, body)
    imgs = [big.resize((s, s), Image.LANCZOS) for s in SIZES]
    if small:
        sm = raster(name + "-small", small)
        imgs = [sm.resize((s, s), Image.LANCZOS) if s in SMALL_SIZES else im for s, im in zip(SIZES, imgs)]
    for s, im in zip(SIZES, imgs):
        im.save(OUT / f"{name}-{s}.png")
    imgs[-1].save(OUT / f"{name}.ico", sizes=[(s, s) for s in SIZES], append_images=imgs[:-1])
    return name


def raster(name, body):
    svg =f'<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 120 120">{DEFS}{body}</svg>'
    (OUT / f"{name}.svg").write_text(svg, encoding="utf-8")
    html = OUT / f"{name}.html"
    html.write_text(f'<!doctype html><meta charset="utf-8"><style>html,body{{margin:0;background:transparent}}svg{{display:block}}</style>{svg}', encoding="utf-8")
    png = OUT / f"{name}-1024.png"
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    f"--user-data-dir={OUT / 'edge-profile'}", "--default-background-color=00000000",
                    "--window-size=1024,1024", f"--screenshot={png}", html.as_uri()],
                   check=True, capture_output=True, timeout=60)
    big = Image.open(png).convert("RGBA")
    assert big.size == (1024, 1024), big.size
    return big

if __name__ == "__main__":
    for n, b in DESIGNS.items():
        print("rendered", render(n, b, SMALL.get(n)))
    # preview sheet: each design at 256, 48, 32, 24, 16 on light and dark strips
    rows = []
    for n in DESIGNS:
        for bg in ((245, 245, 245, 255), (32, 32, 32, 255)):
            strip = Image.new("RGBA", (256 + 48 + 32 + 24 + 16 + 6 * 16, 272), bg)
            x = 16
            for s in (256, 48, 32, 24, 16):
                im = Image.open(OUT / f"{n}-{s}.png")
                strip.alpha_composite(im, (x, (272 - s) // 2))
                x += s + 16
            rows.append(strip)
    sheet = Image.new("RGBA", (rows[0].width, sum(r.height for r in rows)), (0, 0, 0, 0))
    y = 0
    for r in rows:
        sheet.alpha_composite(r, (0, y)); y += r.height
    sheet.save(OUT / "preview.png")
    print("preview", OUT / "preview.png")
