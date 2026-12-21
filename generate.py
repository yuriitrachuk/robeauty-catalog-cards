#!/usr/bin/env python3
"""Картки ROBEAUTY з рамками для рекламних каталогів Meta.

Бере фід Tilda, для кожного товару і кожного варіанта (A, B, C) малює картку 1080×1080
з HTML-шаблону (templates.py) у headless Chrome і складає в site/:
  site/cards/<варіант>/<id>-<hash>.jpg
  site/feeds/<варіант>.csv        повний фід з image_link = картка (для окремого каталогу)
  site/feeds/<варіант>-supp.csv   лише id,image_link (додатковий фід)
  site/index.html                 перегляд усіх карток
Назва файлу картки залежить від її вмісту: змінилась ціна чи фото — нове посилання,
і Meta перезавантажує лише змінені картки.
"""
import argparse, csv, hashlib, html, io, json, os, re, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import numpy as np
import requests
import yaml
from PIL import Image, ImageDraw, ImageFilter

import templates as T

ROOT = os.path.dirname(os.path.abspath(__file__))
CFG = yaml.safe_load(open(os.path.join(ROOT, "config.yaml"), encoding="utf-8"))
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
http = requests.Session()
http.headers.update({"User-Agent": UA})


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ---------- фід ----------

def load_feed(path=None):
    if path:
        data = open(path, "rb").read()
    else:
        url = os.environ.get("FEED_URL") or CFG["feed_url"]
        for attempt in range(3):
            try:
                r = http.get(url, timeout=120)
                r.raise_for_status()
                data = r.content
                break
            except Exception as ex:
                log(f"фід не завантажився (спроба {attempt + 1}): {ex}")
                time.sleep(10)
        else:
            sys.exit("СТОП: не вдалося завантажити фід")
    text = data.decode("utf-8-sig")
    delim = csv.Sniffer().sniff(text[:4096], delimiters=",;\t").delimiter
    rd = csv.DictReader(io.StringIO(text), delimiter=delim)
    return list(rd.fieldnames or []), [dict(r) for r in rd], delim


def parse_price(s):
    m = re.search(r"\d[\d\s.,]*", s or "")
    if not m:
        return None
    v = re.sub(r"\s", "", m.group(0))
    if "," in v and "." not in v:
        v = v.replace(",", ".")
    try:
        return float(v.replace(",", ""))
    except ValueError:
        return None


def fmt_price(v):
    return f"{int(round(v)):,}".replace(",", "\u00a0") + "\u00a0" + CFG["currency"]


def rx(pattern, text):
    return re.search(pattern, text or "", re.I | re.U)


def is_set(it):
    o = (CFG.get("kind_overrides") or {}).get(it["id"])
    if o:
        return o == "set"
    hay = f"{it.get('title', '')} {it.get('product_type', '')}"
    return any(rx(p, hay) for p in CFG["set_patterns"])


def zone_of(it):
    o = (CFG.get("zone_overrides") or {}).get(it.get("id")) or (CFG.get("zone_overrides") or {}).get(it.get("item_group_id"))
    if o:
        return o
    m = re.search(r"Зона нанесення::\s*([^.;]+)", it.get("description") or "")
    return m.group(1).strip() if m else ""


def zone_allowed(it):
    zf = CFG.get("zone_filter") or {}
    keep = zf.get("keep") or []
    if not keep:
        return True
    z = zone_of(it)
    if z in keep:
        return True
    if is_set(it) and (zf.get("keep_all_sets") or (not z and zf.get("keep_sets_without_zone", True))):
        return True
    return False


def excluded(it):
    if any(rx(p, it.get("title")) for p in CFG.get("exclude_title_patterns") or []):
        return "назва у винятках"
    host = urlparse(it.get("image_link", "")).netloc
    if any(h in host for h in CFG.get("exclude_image_hosts") or []):
        return "фото додане вручну в Meta"
    if not it.get("image_link"):
        return "немає фото"
    return None


def color_for(it):
    name = (CFG.get("product_colors") or {}).get(it["id"])
    if not name:
        for r in CFG.get("color_rules") or []:
            if rx(r["pattern"], it["title"]):
                name = r["color"]
                break
    return CFG["palette"][name or CFG["default_color"]]


def gift_for(it):
    o = (CFG.get("offers") or {}).get(it["id"])
    if o:
        return (o.get("big", ""), o.get("small", ""), o.get("type", "big"))
    for r in CFG.get("offer_rules") or []:
        if rx(r["pattern"], it["title"]):
            return (r["big"], r.get("small", ""), r.get("type", "big"))
    return None


def short_title(it):
    t = (CFG.get("short_titles") or {}).get(it["id"]) or it["title"]
    t = re.sub(r"\s+", " ", t).strip()
    # прибираємо з назви те, що вже є на плашці подарунка
    for r in CFG.get("offer_rules") or []:
        if r.get("strip_from_title"):
            t = re.sub(r.get("title_regex", r["pattern"]), " ", t, flags=re.I | re.U)
    t = re.sub(r"\s+", " ", t).strip(" +")
    n = CFG.get("max_title_chars") or 999
    if len(t) > n:
        t = t[:n].rsplit(" ", 1)[0].rstrip(",.:;—-") + "…"
    return t


# ---------- фото ----------

def fetch(url, cache):
    key = hashlib.sha1(url.encode()).hexdigest()[:16]
    p = os.path.join(cache, key)
    if not os.path.exists(p):
        r = http.get(url, timeout=60)
        r.raise_for_status()
        n = r.headers.get("Content-Length")
        if n and int(n) != len(r.content):
            raise IOError("фото завантажилось не повністю")
        tmp = f"{p}.{os.getpid()}.{threading.get_ident()}"
        open(tmp, "wb").write(r.content)
        os.replace(tmp, p)  # атомарно: два товари з одним фото не зіпсують файл
    return p


_rembg = None
_lock = threading.Lock()


def _rembg_mask(im):
    """Маска товару нейромережею rembg (isnet-general-use). Якщо rembg не встановлено — None."""
    global _rembg
    try:
        from rembg import new_session, remove
    except ImportError:
        return None
    if _rembg is None:
        _rembg = new_session("isnet-general-use")
    with _lock:
        return np.asarray(remove(im, session=_rembg, only_mask=True)) > 24


def _flood_bg(mask_bg):
    """Пікселі mask_bg, з'єднані з краєм кадру."""
    near = Image.fromarray(np.where(mask_bg, 255, 0).astype(np.uint8)).copy()
    w, h = near.size
    seeds = [(x, y) for x in range(0, w, 8) for y in (0, h - 1)] + [(x, y) for y in range(0, h, 8) for x in (0, w - 1)]
    for sx, sy in seeds:
        if near.getpixel((sx, sy)) == 255:
            ImageDraw.floodfill(near, (sx, sy), 128)
    return np.asarray(near) == 128


def cutout(im, thr=244):
    """Прибирає білий фон пакшота. Товар = те, що бачить rembg, плюс усе, що не є білим фоном
    біля краю кадру; дірки всередині контуру заповнюються. Так білі флакони на білому
    не «з'їдаються», а скляні кришки не стають прозорими."""
    a = np.asarray(im)
    prod = ~_flood_bg(a.min(axis=2) >= thr)
    m = _rembg_mask(im)
    if m is not None:
        prod |= m
    prod = ~_flood_bg(~prod)  # заповнюємо дірки
    alpha = Image.fromarray(np.where(prod, 255, 0).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))
    out = im.convert("RGBA")
    out.putalpha(alpha)
    return out


def top_left_dark(path):
    """Чи темний лівий верхній кут фото (там лого) — тоді лого біле."""
    im = Image.open(path).convert("L")
    w, h = im.size
    return float(np.asarray(im.crop((0, 0, int(w * .35), int(h * .14)))).mean()) < 110


PREP_VERSION = 2  # збільшити, якщо змінилась обробка фото — тоді кеш перерахується


def analyze(path, out_dir):
    """Повертає (шлях до підготовленого фото, packshot?, ширина/висота).
    Пакшот на однотонному фоні обрізається по товару, білий фон прибирається."""
    out = os.path.join(out_dir, f"{os.path.basename(path)}.v{PREP_VERSION}.png")
    meta = out + ".json"
    if os.path.exists(out) and os.path.exists(meta):
        m = json.load(open(meta))
        return out, m["packshot"], m["aspect"]
    im = Image.open(path)
    im.load()
    src_alpha = None
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        if im.getextrema()[3][0] < 255:
            src_alpha = im.getchannel("A")  # готовий вирізаний PNG — беремо його прозорість
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        im = bg
    im = im.convert("RGB")
    if max(im.size) > 1600:
        im.thumbnail((1600, 1600))
        if src_alpha is not None:
            src_alpha = src_alpha.resize(im.size)
    a = np.asarray(im).astype(np.int16)
    edge = np.concatenate([a[:4].reshape(-1, 3), a[-4:].reshape(-1, 3), a[:, :4].reshape(-1, 3), a[:, -4:].reshape(-1, 3)])
    spread = float(edge.std(axis=0).mean())
    bgc = np.median(edge, axis=0)
    packshot = spread < CFG["lifestyle_threshold"] and bgc.min() > 225
    if packshot:
        diff = np.abs(a - bgc).max(axis=2) > 18
        ys, xs = np.where(diff)
        if len(xs):
            pad = int(0.03 * max(im.size))
            box = (max(xs.min() - pad, 0), max(ys.min() - pad, 0),
                   min(xs.max() + pad, im.width), min(ys.max() + pad, im.height))
            im = im.crop(box)
            if src_alpha is not None:
                src_alpha = src_alpha.crop(box)
        # фон доводимо до чистого білого, щоб «множення» на кольоровій плашці не давало сірих країв
        arr = np.asarray(im).astype(np.float32)
        k = 255.0 / np.maximum(bgc.astype(np.float32), 1)
        arr = np.clip(arr * k, 0, 255)
        arr[arr.min(axis=2) >= 246] = 255
        im = Image.fromarray(arr.astype(np.uint8))
        if src_alpha is not None:
            im = im.convert("RGBA")
            im.putalpha(src_alpha)
        else:
            im = cutout(im)
    im.save(out, optimize=False, compress_level=3)
    json.dump({"packshot": bool(packshot), "aspect": im.width / im.height}, open(meta, "w"))
    return out, packshot, im.width / im.height


# ---------- головне ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--feed-file")
    ap.add_argument("--limit", type=int, default=0, help="лише перші N товарів (для перевірки)")
    ap.add_argument("--out", default=os.path.join(ROOT, "site"))
    ap.add_argument("--chrome", default=os.environ.get("CHROME_PATH"))
    args = ap.parse_args()

    base = os.environ.get("PUBLIC_BASE_URL")
    if not base and os.environ.get("GITHUB_REPOSITORY"):
        owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
        base = f"https://{owner.lower()}.github.io/{repo}"
    base = (base or "http://localhost:8000").rstrip("/")

    fields, rows, delim = load_feed(args.feed_file)
    log(f"у фіді {len(rows)} товарів")
    if len(rows) < CFG["min_items"] and not args.limit:
        sys.exit(f"СТОП: у фіді лише {len(rows)} товарів, менше ніж {CFG['min_items']}")

    items, skipped = [], []
    for it in rows:
        it = {k: (v or "").strip() for k, v in it.items()}
        if (CFG.get("photo_overrides") or {}).get(it.get("id")):
            it["image_link"] = CFG["photo_overrides"][it["id"]]
        why = excluded(it)
        if CFG.get("skip_out_of_stock") and it.get("availability", "in stock") != "in stock":
            why = "немає в наявності"
        (skipped.append((it, why)) if why else items.append(it))

    # варіанти Tilda (editionuid) з тим самим фото і ціною виглядають однаково: лишаємо один
    dropped = set()
    # товари, яких не має бути в рекламних фідах узагалі (не лише без рамки)
    for it in rows:
        if any(rx(p, (it.get("title") or "").strip()) for p in CFG.get("remove_from_feed_patterns") or []):
            dropped.add((it.get("id") or "").strip())
    items = [it for it in items if it["id"] not in dropped]
    # реклама тільки по потрібних зонах (обличчя, очі...), решту прибираємо з фідів повністю
    if (CFG.get("zone_filter") or {}).get("keep"):
        keep = []
        for it in items:
            if zone_allowed(it):
                keep.append(it)
            else:
                dropped.add(it["id"])
                skipped.append((it, f"зона «{zone_of(it) or '?'}» не рекламуємо"))
        log(f"прибрано за зоною: {len(dropped)}")
        items = keep
        for it in rows:  # винятки (сертифікати тощо) з інших зон теж не потрібні у фіді
            it2 = {k: (v or "").strip() for k, v in it.items()}
            if not zone_allowed(it2):
                dropped.add(it2.get("id"))
    if CFG.get("dedupe_variants"):
        seen, keep = {}, []
        for it in items:
            key = (it.get("item_group_id") or it["id"], it.get("image_link"), it.get("price"), it.get("sale_price"))
            if key in seen:
                dropped.add(it["id"])
                skipped.append((it, f"дубль варіанта {seen[key]}"))
            else:
                seen[key] = it["id"]
                keep.append(it)
        log(f"дублі варіантів прибрано: {len(dropped)}")
        items = keep
    if args.limit:
        items = items[:args.limit]

    cache = os.path.join(ROOT, ".cache")
    prep = os.path.join(cache, "prep")
    os.makedirs(prep, exist_ok=True)

    def prepare(it):
        last = None
        for attempt in range(3):
            try:
                return it["id"], analyze(fetch(it["image_link"], cache), prep)
            except Exception as ex:
                last = ex
                key = hashlib.sha1(it["image_link"].encode()).hexdigest()[:16]
                try:
                    os.remove(os.path.join(cache, key))  # битий файл у кеші — качаємо заново
                except OSError:
                    pass
                time.sleep(2)
        return it["id"], last

    with ThreadPoolExecutor(8) as ex:
        photos = dict(ex.map(prepare, items))
    bad = [i for i in items if isinstance(photos[i["id"]], Exception)]
    for i in bad:
        skipped.append((i, f"фото не завантажилось: {photos[i['id']]}"))
    items = [i for i in items if i not in bad]
    log(f"карток буде {len(items)} × {len(CFG['variants'])} варіанти, пропущено {len(skipped)}")

    font_css = open(os.path.join(ROOT, "fonts", "fonts.css"), encoding="utf-8").read()
    font_css = font_css.replace("url(", "url(file://" + os.path.join(ROOT, "fonts") + "/")
    A = {k: "file://" + os.path.join(ROOT, "assets", f) for k, f in {
        "logo": "logo.svg", "logo_white": "logo-white.svg", "O_big": "O-big.svg", "O_small": "O-small.svg",
        "R_big": "R-big.svg", "R_small": "R-small.svg", "corner_top": "corner-top.svg", "corner_left": "corner-left.svg"}.items()}

    os.makedirs(os.path.join(args.out, "feeds"), exist_ok=True)
    work = os.path.join(cache, "html")
    os.makedirs(work, exist_ok=True)
    results = {v: {} for v in CFG["variants"]}  # варіант → id → (url, template, kind)

    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chrome) if args.chrome else pw.chromium.launch()
        pg = browser.new_page(viewport={"width": CFG["size"], "height": CFG["size"]}, device_scale_factor=1)
        for it in items:
            photo, packshot, aspect = photos[it["id"]]
            price, sale = parse_price(it.get("price")), parse_price(it.get("sale_price"))
            now = sale if sale and price and sale < price else price
            disc = int(round((price - sale) / price * 100)) if sale and price and sale < price else 0
            show_disc = CFG["discount_min_percent"] <= disc <= CFG["discount_max_percent"]
            sat, light = color_for(it)
            kind = "set" if is_set(it) else "mono"
            d = dict(title=short_title(it), now=fmt_price(now) if now else "",
                     old=fmt_price(price) if show_disc else "", disc=disc if show_disc else 0,
                     gift=gift_for(it), sat=sat, light=light, photo="file://" + photo, packshot=packshot,
                     focus=float((CFG.get("photo_focus") or {}).get(it["id"], CFG["default_focus"])),
                     a=A, delivery=CFG.get("delivery_text", ""),
                     dark_corner=(not packshot) and top_left_dark(photo))
            for v, spec in CFG["variants"].items():
                tpl = spec[kind]
                if kind == "mono" and not packshot and CFG.get("lifestyle_to_set_template"):
                    tpl = spec["set"]
                if kind == "mono" and packshot and aspect > CFG.get("wide_to_set_template", 99):
                    tpl = spec["set"]  # широкий пакшот (банка, коробка поруч) у вузькій колонці виходить дрібним
                doc = T.page(T.TEMPLATES[tpl](d), font_css)
                h = hashlib.sha1((doc + open(photo, "rb").read().hex()[:2000]).encode()).hexdigest()[:10]
                rel = f"cards/{v}/{it['id']}-{h}.jpg"
                dst = os.path.join(args.out, rel)
                if not os.path.exists(dst):
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    hp = os.path.join(work, "card.html")
                    open(hp, "w", encoding="utf-8").write(doc)
                    pg.goto("file://" + hp)
                    pg.evaluate("document.fonts.ready")
                    pg.wait_for_load_state("load")
                    pg.screenshot(path=dst, type="jpeg", quality=CFG["jpeg_quality"])
                results[v][it["id"]] = (f"{base}/{rel}", tpl, kind)
        browser.close()

    # прибираємо картки, яких більше немає
    live = {u.split(base + "/", 1)[1] for r in results.values() for u, _, _ in r.values()}
    for v in CFG["variants"]:
        dd = os.path.join(args.out, "cards", v)
        for f in os.listdir(dd) if os.path.isdir(dd) else []:
            if f"cards/{v}/{f}" not in live:
                os.remove(os.path.join(dd, f))

    # фіди
    out_fields = fields + ([] if "additional_image_link" in fields else ["additional_image_link"])
    zlabel = (CFG.get("zone_filter") or {}).get("label_field")
    if zlabel and zlabel not in out_fields:
        out_fields.append(zlabel)
    for v, res in results.items():
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=out_fields, delimiter=",", lineterminator="\n")
        w.writeheader()
        for r in rows:
            r = {k: (x or "") for k, x in r.items()}
            if r.get("id") in dropped:
                continue
            if r.get("id") in res:
                orig = r.get("image_link", "")
                r["image_link"] = res[r["id"]][0]
                extra = [x for x in (r.get("additional_image_link") or "").split(",") if x.strip()]
                r["additional_image_link"] = ",".join([orig] + extra)
            if zlabel:
                r[zlabel] = zone_of(r) or ("Набір" if is_set(r) else "")
            w.writerow({k: r.get(k, "") for k in out_fields})
        open(os.path.join(args.out, "feeds", f"{v}.csv"), "w", encoding="utf-8").write(buf.getvalue())
        with open(os.path.join(args.out, "feeds", f"{v}-supp.csv"), "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["id", "image_link"])
            for pid, (url, _, _) in res.items():
                w.writerow([pid, url])

    write_preview(args.out, base, items, results, skipped)
    log("готово")


TPL_NAMES = {"split": "спліт", "photo_card": "фото + картка", "insta": "Insta", "winner": "червона",
             "black_frame": "чорна рамка"}

PREVIEW_CSS = """body{font:15px system-ui,sans-serif;margin:24px;color:#191919}a{color:#191919}
nav a{display:inline-block;padding:8px 14px;margin:0 6px 6px 0;border:1px solid #ccc;border-radius:8px;text-decoration:none}
nav a.on{background:#191919;color:#fff;border-color:#191919}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:16px}figure{margin:0}
img{width:100%;border-radius:8px;display:block}figcaption{font-size:12px;color:#555;margin-top:4px}
.feed{background:#f4f4f6;border-radius:8px;padding:10px 14px;margin:12px 0;font-family:ui-monospace,monospace;word-break:break-all}
.strip{display:grid;grid-template-columns:repeat(6,1fr);gap:8px;margin:8px 0 28px}select{font:inherit;padding:6px}"""


def write_preview(out, base, items, results, skipped):
    """index.html — список фідів; A.html, B.html, C.html — усі картки одного фіду."""
    esc = html.escape
    stamp = time.strftime("%d.%m.%Y %H:%M") + " UTC"

    def nav(cur):
        links = [f'<a href="index.html" class="{"on" if cur is None else ""}">Усі фіди</a>']
        links += [f'<a href="{v}.html" class="{"on" if cur == v else ""}">Фід {v}</a>' for v in results]
        return "<nav>" + "".join(links) + "</nav>"

    def page(title, body):
        return (f'<!DOCTYPE html><html lang="uk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                f'<title>{esc(title)}</title><style>{PREVIEW_CSS}</style></head><body>{body}</body></html>')

    blocks = []
    for v, res in results.items():
        spec = CFG["variants"][v]
        cards, kinds = [], {"mono": 0, "set": 0}
        for it in items:
            url, tpl, kind = res[it["id"]]
            kinds[kind] += 1
            rel = url.split(base + "/", 1)[1]
            cards.append(f'<figure data-kind="{kind}"><a href="{rel}" target="_blank"><img loading="lazy" src="{rel}"></a>'
                         f'<figcaption>{"набір" if kind == "set" else "моно"} · {TPL_NAMES.get(tpl, tpl)} · {esc(it["id"])}'
                         f'<br>{esc(it["title"])}</figcaption></figure>')
        feed = f"{base}/feeds/{v}.csv"
        body = (f'{nav(v)}<h1>Фід {v}: {esc(spec["name"])}</h1>'
                f'<p>Оновлено {stamp} · карток: {len(items)} (моно {kinds["mono"]}, набори {kinds["set"]})</p>'
                f'<div class="feed">Посилання на фід для каталогу Meta:<br><a href="feeds/{v}.csv">{feed}</a></div>'
                f'<p><select onchange="document.querySelectorAll(\'figure\').forEach(f=>f.style.display=!this.value||f.dataset.kind==this.value?\'\':\'none\')">'
                f'<option value="">усі товари</option><option value="mono">лише моно</option><option value="set">лише набори</option></select></p>'
                f'<div class="g">{"".join(cards)}</div>')
        open(os.path.join(out, f"{v}.html"), "w", encoding="utf-8").write(page(f"Фід {v} — картки ROBEAUTY", body))
        seen, sample = set(), []
        for want in ("mono", "set", "mono", "set", "mono", "set"):  # різні товари: 3 моно + 3 набори
            for it in items:
                if it["title"] not in seen and res[it["id"]][2] == want:
                    seen.add(it["title"])
                    sample.append(it)
                    break
        strip = "".join(f'<img loading="lazy" src="{res[it["id"]][0].split(base + "/", 1)[1]}">' for it in sample)
        blocks.append(f'<h2><a href="{v}.html">Фід {v}: {esc(spec["name"])} →</a></h2>'
                      f'<div class="feed"><a href="feeds/{v}.csv">{feed}</a></div><a href="{v}.html" class="strip">{strip}</a>')
    sk = "".join(f"<li>{esc(it.get('id', ''))} · {esc(it.get('title', ''))}: {esc(str(why))}</li>" for it, why in skipped)
    body = (f'{nav(None)}<h1>Картки ROBEAUTY для Meta</h1><p>Оновлено {stamp} · товарів з картками: {len(items)}</p>'
            f'{"".join(blocks)}<details><summary>Без картки ({len(skipped)})</summary><ul>{sk}</ul></details>')
    open(os.path.join(out, "index.html"), "w", encoding="utf-8").write(page("Картки ROBEAUTY", body))


if __name__ == "__main__":
    main()
