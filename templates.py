"""HTML-шаблони карток 1080×1080, перенесені з макетів Figma (Ro_Creo-2026, секція 20414:6).

Кожна функція отримує dict d і повертає вміст <body>:
  title, now, old, disc, gift (big, small, type) | None, sat, light, photo, packshot (bool),
  focus (0..1), a (шляхи до svg: logo, logo_white, O_big, O_small, R_big, R_small, corner_top, corner_left)
Розміри, шрифти й кольори — як у Figma; номер вузла вказано біля кожного шаблону.
"""
from html import escape as e

BASE_CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1080px;overflow:hidden}
body{font-family:'Google Sans',sans-serif;color:#191919;-webkit-font-smoothing:antialiased;position:relative;font-weight:400}
.abs{position:absolute}
.clamp{display:-webkit-box;-webkit-box-orient:vertical;overflow:hidden;word-break:break-word}
.strike{text-decoration:line-through;text-decoration-thickness:from-font}
.nw{white-space:nowrap}
.fit{width:100%;height:100%;object-fit:contain;display:block}
.cover{width:100%;height:100%;object-fit:cover;display:block}
.mul{mix-blend-mode:multiply}
.b{font-weight:700}
"""


def _img(d, blend=True):
    if d["packshot"]:
        return f'<img class="fit{" mul" if blend else ""}" src="{e(d["photo"])}">'
    return f'<img class="cover" style="object-position:50% {d["focus"] * 100:.0f}%" src="{e(d["photo"])}">'


def _fs(text, base, limit, small):
    """Зменшує великий шрифт ціни, якщо рядок довший за макетний."""
    return base if len(text) <= limit else small


def _letters(a, pos):
    """Контурні літери O/R з макета (SVG з Figma, біла заливка з градієнтом прозорості)."""
    (ox, oy), (r1x, r1y), (r2x, r2y), (o2x, o2y) = pos
    return f"""
<img class="abs" src="{a['O_big']}" style="left:{ox}px;top:{oy}px;width:747px;height:745px">
<div class="abs" style="left:{r1x}px;top:{r1y}px;width:500.658px;height:646.146px;display:flex;align-items:center;justify-content:center">
  <img src="{a['R_big']}" style="width:365.305px;height:571.057px;transform:rotate(15deg);flex:none"></div>
<div class="abs" style="left:{r2x}px;top:{r2y}px;width:507.593px;height:571.104px;display:flex;align-items:center;justify-content:center">
  <img src="{a['R_small']}" style="width:308.072px;height:481.588px;transform:rotate(-30deg);flex:none"></div>
<img class="abs" src="{a['O_small']}" style="left:{o2x}px;top:{o2y}px;width:423px;height:423px">"""


def _bg(d):
    # Figma: низ — світлий колір, зверху накладено насичений колір з маскою «білий → прозорий» згори донизу
    return f"background:linear-gradient(180deg,{d['sat']} 0%,{d['light']} 100%)"


# ---------- A, монопродукт: вертикальний спліт (Figma 20422:2) ----------
def split(d):
    a = d["a"]
    pill = ""
    if d["disc"]:
        pill = (f'<div class="nw b" style="background:#191919;color:#f5f5f5;border-radius:100px;padding:14px 40px 18px;'
                f'font-size:92px;line-height:1;letter-spacing:-2.76px">−{d["disc"]}%</div>')
    old = (f'<div class="strike nw" style="font-size:38px;line-height:1.08;letter-spacing:-.76px;opacity:.55">{e(d["old"])}</div>'
           if d["old"] else "")
    fs = _fs(d["now"], 96, 9, 80)
    return f"""
<div class="abs" style="left:0;top:0;width:560px;height:1080px;background:#fff;padding:48px 36px;overflow:hidden">{_img(d)}</div>
<div class="abs" style="left:560px;top:0;width:520px;height:1080px;overflow:hidden;{_bg(d)}">
  {_letters(a, ((-120, -140), (152.2, 80), (-60, 605.96), (260, 700)))}
  <div class="abs" style="inset:0;padding:64px 48px 56px;display:flex;flex-direction:column;justify-content:space-between">
    <div style="display:flex;flex-direction:column;gap:40px;align-items:flex-start">
      <img src="{a['logo']}" style="width:200px;height:32px;display:block">{pill}
    </div>
    <div style="display:flex;flex-direction:column;gap:22px">
      <div class="clamp" style="-webkit-line-clamp:4;font-size:44px;line-height:1.08;letter-spacing:-.88px">{e(d['title'])}</div>
      <div style="height:4px;background:#191919"></div>
      <div>{old}<div class="nw b" style="font-size:{fs}px;line-height:1;letter-spacing:-{fs * .03:.2f}px">{e(d['now'])}</div></div>
    </div>
  </div>
</div>"""


# ---------- A, набір: фото на все + картка, коло знижки, банер подарунка (Figma 20386:2 / 20389:2) ----------
def photo_card(d):
    a = d["a"]
    circle = ""
    if d["disc"]:
        circle = (f'<div class="abs b nw" style="left:762px;top:48px;width:270px;height:270px;border-radius:135px;background:#e8d087;'
                  f'box-shadow:0 8px 32px rgba(0,0,0,.12);display:flex;align-items:center;justify-content:center;'
                  f'font-size:96px;line-height:1;letter-spacing:-2.88px;color:#181818">−{d["disc"]}%</div>')
    banner = ""
    if d["gift"]:
        banner = (f'<div class="nw" style="background:#181818;border-radius:28px 28px 0 0;padding:14px 28px 18px;display:flex;gap:12px;'
                  f'align-items:baseline;max-width:984px">'
                  f'<span class="b" style="font-size:44px;letter-spacing:-.88px;color:#ffedb5">{e(d["gift"][0])}</span>'
                  f'<span style="font-size:28px;color:#fff">{e(d["gift"][1])}</span></div>')
    radius = "0 0 28px 28px" if d["gift"] else "28px"
    old = (f'<span class="strike nw" style="font-size:34px;letter-spacing:-.68px;color:rgba(24,24,24,.5)">{e(d["old"])}</span>'
           if d["old"] else "")
    bg = "" if not d["packshot"] else "background:#f1f2f5;padding:130px 80px 300px;"
    return f"""
<div class="abs" style="inset:0;{bg}">{_img(d)}</div>
<img class="abs" src="{a['logo_white'] if d.get('dark_corner') else a['logo']}" style="left:56px;top:60px;width:220px;height:34.8px">
{circle}
<div class="abs" style="left:48px;bottom:48px;display:flex;flex-direction:column;align-items:stretch;min-width:520px;max-width:984px">
  {banner}
  <div style="background:rgba(255,255,255,.97);border-radius:{radius};box-shadow:0 8px 32px rgba(0,0,0,.12);
    padding:{'20px 28px 24px' if d['gift'] else '24px 28px'};display:flex;flex-direction:column;gap:14px;{'' if d['gift'] else 'width:520px'}">
    <div class="clamp" style="-webkit-line-clamp:2;font-size:32px;font-weight:500;line-height:1.08;letter-spacing:-.64px;color:#181818">{e(d['title'])}</div>
    <div style="height:5px;border-radius:3px;background:#e8d087"></div>
    <div style="display:flex;flex-direction:column;gap:4px">
      <div style="display:flex;gap:14px;align-items:baseline">
        <span class="b nw" style="font-size:72px;line-height:1;letter-spacing:-2.16px;color:#181818">{e(d['now'])}</span>{old}</div>
      <div class="nw" style="font-size:22px;color:rgba(24,24,24,.62)">{e(d['delivery'])}</div>
    </div>
  </div>
</div>"""


# ---------- B, монопродукт: Insta-стиль (Figma 20383:2) ----------
def insta(d):
    a = d["a"]
    pill = ""
    if d["disc"]:
        pill = (f'<div class="abs b nw" style="right:56px;top:48px;background:#191919;color:#f5f5f5;border-radius:100px;'
                f'padding:16px 44px 20px;font-size:88px;line-height:1;letter-spacing:-1.76px">−{d["disc"]}%</div>')
    old = (f'<span class="strike nw" style="font-size:34px;letter-spacing:-.68px">{e(d["old"])}</span>' if d["old"] else "")
    return f"""
<div class="abs" style="inset:0;{_bg(d)}"></div>
{_letters(a, ((-152, -141), (664.2, 69), (-292, 591.96), (329, 748)))}
<div class="abs" style="left:566px;top:170px;width:450px;height:850px">{_img(d)}</div>
<img class="abs" src="{a['logo']}" style="left:64px;top:68px;width:230px;height:36.8px">
{pill}
<div class="abs" style="left:0;top:778px;display:flex;flex-direction:column;gap:22px">
  <div class="clamp" style="margin-left:64px;width:470px;-webkit-line-clamp:3;font-size:40px;line-height:1.04;letter-spacing:-.8px">{e(d['title'])}</div>
  <div style="width:558px;height:4px;background:#191919"></div>
  <div style="padding-left:64px;display:flex;gap:18px;align-items:baseline">
    <span class="b nw" style="font-size:72px;line-height:1;letter-spacing:-1.44px">{e(d['now'])}</span>{old}</div>
</div>"""


# ---------- B, набір: червоний «переможець» (Figma 20391:2 / 20396:2) ----------
def winner(d):
    g = d["gift"]
    offer = g and g[2] == "big"           # 2=4, 1+1 — великим текстом
    tag = g and g[2] == "tag"             # + косметичка — плашка згори
    big = g[0] if offer else (f"−{d['disc']}%" if d["disc"] else "")
    caption = g[1] if offer else ""
    tag_html = ""
    if tag:
        tag_html = (f'<div class="abs nw" style="left:50%;top:0;transform:translateX(-50%);background:#8c0829;color:#fff;'
                    f'padding:16px 32px 16px 56px;display:flex;gap:14px;align-items:baseline;line-height:1.1">'
                    f'<span class="b" style="font-size:44px;letter-spacing:-.66px;text-transform:uppercase">{e(g[0])}</span>'
                    f'<span style="font-size:34px;letter-spacing:-.51px">{e(g[1])}</span></div>')
    old = (f'<div class="strike nw" style="font-size:40px;line-height:1.1;letter-spacing:-.6px;color:rgba(255,255,255,.7)">{e(d["old"])}</div>'
           if d["old"] else "")
    cap = (f'<div class="b nw" style="font-size:24.81px;line-height:1.26;letter-spacing:-.27px">{e(caption)}</div>' if caption else "")
    photo = _img(d, blend=False) if not d["packshot"] else f'<div style="width:100%;height:100%;background:#fff;padding:60px 80px 30px">{_img(d)}</div>'
    return f"""
<div style="display:flex;flex-direction:column;width:1080px;height:1080px;background:#fff">
  <div style="flex:1 0 0;min-height:0;position:relative;overflow:hidden">{photo}</div>
  <div style="flex:none;background:linear-gradient(180deg,#aa0d35 0%,#430015 91.4%);color:#fff;padding:30px 56px 36px;display:flex;flex-direction:column;gap:12px">
    <div class="clamp b" style="-webkit-line-clamp:2;font-size:42px;line-height:1.12;text-transform:uppercase">{e(d['title'])}</div>
    <div style="display:flex;align-items:center;justify-content:space-between;gap:24px">
      <div class="b nw" style="font-size:{180 if len(big) <= 4 else 150}px;line-height:1;letter-spacing:-3.96px">{e(big)}</div>
      <div style="display:flex;flex-direction:column;gap:2px">{cap}
        <div class="b nw" style="font-size:88px;line-height:1;letter-spacing:-1.76px">{e(d['now'])}</div>{old}</div>
    </div>
  </div>
</div>{tag_html}"""


# ---------- C, усі товари: чорна рамка з табами (Figma 20374:5712 / 20401:2) ----------
def black_frame(d):
    a = d["a"]
    tab = ""
    if d["disc"]:
        tab = f"""
<div class="abs b nw" style="right:0;top:0;width:360px;background:#0b0b0d;color:#fff;border-bottom-left-radius:44px;
  padding:24px 40px 30px 44px;display:flex;justify-content:center;font-size:108px;line-height:1;letter-spacing:-3.24px">−{d['disc']}%</div>
<img class="abs" src="{a['corner_top']}" style="right:360px;top:0;width:32px;height:32px">
<img class="abs" src="{a['corner_top']}" style="right:0;top:162px;width:32px;height:32px">"""
    gift = ""
    if d["gift"]:
        gift = f"""
<div class="abs nw" style="left:0;bottom:0;width:480px;background:#0b0b0d;color:#fff;border-top-right-radius:44px;
  padding:26px 44px 22px 36px;display:flex;flex-direction:column;gap:2px">
  <div class="b" style="font-size:46px;line-height:1.05;letter-spacing:-.92px;text-transform:uppercase">{e(d['gift'][0])}</div>
  <div style="font-size:32px;line-height:1.1">{e(d['gift'][1])}</div></div>
<img class="abs" src="{a['corner_left']}" style="left:0;bottom:133px;width:32px;height:32px">
<img class="abs" src="{a['corner_left']}" style="left:480px;bottom:0;width:32px;height:32px">"""
    inner = (f'<div class="abs" style="inset:0;padding:70px 150px 40px">{_img(d)}</div>' if d["packshot"]
             else f'<div class="abs" style="inset:0">{_img(d, blend=False)}</div>')
    old = (f'<div class="strike nw" style="font-size:38px;color:#9c9ca6">{e(d["old"])}</div>' if d["old"] else "")
    return f"""
<div style="width:1080px;height:1080px;background:#0b0b0d;padding:24px 24px 0;display:flex;flex-direction:column">
  <div style="flex:1 0 0;min-height:0;position:relative;overflow:hidden;border-radius:32px;background:#f1f2f5">
    {inner}
    <img class="abs" src="{a['logo_white'] if d.get('dark_corner') else a['logo']}" style="left:44px;top:44px;width:227.5px;height:36px">
    {tab}{gift}
  </div>
  <div style="flex:none;padding:28px 0 32px 8px;display:flex;gap:32px;align-items:center;color:#fff">
    <div class="clamp b" style="flex:1;-webkit-line-clamp:2;font-size:30px;line-height:1.18;text-transform:uppercase">{e(d['title'])}</div>
    <div style="padding-right:28px;display:flex;flex-direction:column;gap:2px;align-items:flex-end">{old}
      <div class="b nw" style="font-size:72px;line-height:1;letter-spacing:-1.44px">{e(d['now'])}</div></div>
  </div>
</div>"""


TEMPLATES = {"split": split, "photo_card": photo_card, "insta": insta, "winner": winner, "black_frame": black_frame}


def page(body, font_css):
    return (f'<!DOCTYPE html><html lang="uk"><head><meta charset="utf-8"><style>{font_css}{BASE_CSS}</style></head>'
            f'<body>{body}</body></html>')
