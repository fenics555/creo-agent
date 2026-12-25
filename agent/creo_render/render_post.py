"""render_post.py — постобработка растров Creo: ключинг фона в альфу,
центрирование на холсте 940x940 RGBA, защитное поле, pHYs=39370 (1000 dpi).

usage:
  render_post.py IN.tif OUT.png [--size 940] [--margin 36]
  render_post.py --compare REF.png GOT.png
Правила: SKILL_creo_jlink_raster_render.md §7 + «ЖИВЫЕ ФАКТЫ 23.12.2026 — ЭТАП 1».
Ключ фона: только пиксели, СВЯЗНЫЕ С КРАЕМ кадра (заливка от границ), — иначе светлые
грани модели (b-r>=15) вырезаются насквозь (провал 23.12.2026, замер владельца).
"""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

Image.MAX_IMAGE_PIXELS = None

SIZE = 940
MARGIN = 36
PHYS = 39370


def key_and_fit(src, dst, size=SIZE, margin=MARGIN):
    im = Image.open(src).convert("RGBA")
    w, h = im.size
    arr = np.asarray(im).astype(np.float32)
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
    # Фон окна Creo — вертикальный градиент. Подгоняем линию по строкам 1 и h-2.
    top_r = float(r[1].mean()); top_g = float(g[1].mean()); top_b = float(b[1].mean())
    bot_r = float(r[h - 2].mean()); bot_g = float(g[h - 2].mean()); bot_b = float(b[h - 2].mean())
    dr = (bot_r - top_r, bot_g - top_g, bot_b - top_b)
    dd = dr[0] ** 2 + dr[1] ** 2 + dr[2] ** 2 or 1.0
    t = ((r - top_r) * dr[0] + (g - top_g) * dr[1] + (b - top_b) * dr[2]) / dd
    t = np.clip(t, 0.0, 1.0)
    er = top_r + dr[0] * t
    eg = top_g + dr[1] * t
    eb = top_b + dr[2] * t
    d = np.sqrt((r - er) ** 2 + (g - eg) ** 2 + (b - eb) ** 2)
    tol = 40.0
    blueness = b - r
    soft = (d <= tol * 1.7) & (blueness >= 10)
    # Заливка от границ: прозрачным становится только фон, связанный с краем кадра.
    # Pillow 13: ImageDraw.floodfill по mode "L" НЕ работает (замер 23.12.2026) — только RGB.
    m8 = (soft.astype(np.uint8) * 255)
    mask_im = Image.fromarray(np.dstack([m8, m8, m8]), "RGB")
    _pts = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1),
            (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2),
            (w // 4, 0), (3 * w // 4, 0), (w // 4, h - 1), (3 * w // 4, h - 1),
            (0, h // 4), (0, 3 * h // 4), (w - 1, h // 4), (w - 1, 3 * h // 4)]
    for _pt in _pts:
        if mask_im.getpixel(_pt) == (255, 255, 255):
            ImageDraw.floodfill(mask_im, _pt, (128, 128, 128))
    reach = np.asarray(mask_im)[..., 0] == 128
    alpha = arr[..., 3]
    # Фон = связанный с краем + замкнутые «карманы» строго по цвету.
    # Замер 23.12.2026: у модели НЕТ пикселей с d<=24 (мин. ~52), у фона в карманах d<=8..24 —
    # поэтому безусловный срез d<=24 безопасен и не подрезает светлые грани (провал с глобальным ключом).
    cut = soft & (reach | (d <= 24))
    alpha[cut] = 0.0
    # Creo рисует рёбра светлыми: перекрашиваем в тон завода (перекраска, не дорисовка).
    # Дефолт — калиброванный thin-ridge (замер 23.12.2026): L>150, (L-GaussianBlur(r=1))>30 —
    # ловит тонкие светлые кромки (1–3 px) и НЕ заливает грани, включая светлые детали (было 300282 px при r,g,b>200).
    # RENDER_EDGE_MODE=abs — старый абсолютный порог r,g,b>200 (безопасен не для всех деталей).
    import os
    emode = os.environ.get("RENDER_EDGE_MODE", "tophat").lower()
    if emode == "tophat":
        L = 0.299 * r + 0.587 * g + 0.114 * b
        erad = float(os.environ.get("RENDER_EDGE_R", "3"))
        Lb = np.asarray(Image.fromarray(np.clip(L, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=erad))).astype(np.float32)
        el = float(os.environ.get("RENDER_EDGE_L", "150"))
        ed = float(os.environ.get("RENDER_EDGE_D", "22"))
        light = (alpha > 16) & (L > el) & ((L - Lb) > ed)
    else:
        light = (alpha > 16) & (r > 200) & (g > 200) & (b > 200)
    arr[..., 0][light] = 45
    arr[..., 1][light] = 48
    arr[..., 2][light] = 55
    _rc = int(light.sum())
    # Прозрачные пиксели делаем тёмными: иначе LANCZOS подмешивает белый фон в кромку.
    clear = alpha == 0
    arr[..., 0][clear] = 60
    arr[..., 1][clear] = 64
    arr[..., 2][clear] = 72
    arr[..., 3] = alpha
    # Чистая кромка выреза (как ретушь в Photoshop): пиксели контура альфы делаем тёмными
    # (убирает белые спеклы/ореол у силуэта), затем лёгкое сглаживание 0.5 px. Замер 23.12.2026.
    a8 = np.clip(alpha, 0, 255).astype(np.uint8)
    a_im = Image.fromarray(a8, "L")
    erode = np.asarray(a_im.filter(ImageFilter.MinFilter(3)))
    boundary = (a8 >= 1) & (erode == 0)
    arr[..., 0][boundary] = 45
    arr[..., 1][boundary] = 48
    arr[..., 2][boundary] = 55
    a_soft = Image.fromarray(a8, "L").filter(ImageFilter.GaussianBlur(0.5))
    arr[..., 3] = np.asarray(a_soft).astype(np.float32)
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    print("recolor done", _rc)
    # Сглаживание альфы: по умолчанию 0 (при суперсэмплинге 4× лишний blur даёт «расфокус», слово владельца 23.12.2026).
    import os as _os
    ab = float(_os.environ.get("RENDER_ALPHA_BLUR", "0"))
    if ab > 0:
        out.putalpha(out.getchannel("A").filter(ImageFilter.GaussianBlur(ab)))
    bbox = out.getchannel("A").point(lambda v: 255 if v > 24 else 0).getbbox()
    if not bbox:
        raise SystemExit("пустой растр: " + src)
    obj = out.crop(bbox)
    ow, oh = obj.size
    limit = size - 2 * margin
    k = min(limit / float(ow), limit / float(oh))
    nw, nh = max(1, int(round(ow * k))), max(1, int(round(oh * k)))
    import os as _os2
    _filt = _os2.environ.get("RENDER_FILTER", "box").lower()
    _fmap = {"lanczos": Image.LANCZOS, "box": Image.BOX, "bicubic": Image.BICUBIC, "bilinear": Image.BILINEAR}
    _resample = _fmap.get(_filt, Image.LANCZOS)
    _pb = float(_os2.environ.get("RENDER_PREBLUR", "0"))
    if _pb > 0:
        obj = obj.filter(ImageFilter.GaussianBlur(_pb))
    # Уменьшение по премультиплицированной альфе (без тёмных/белых кайм и без ступенек).
    arr2 = np.asarray(obj).astype(np.float32)
    a2 = arr2[..., 3:4] / 255.0
    pre = np.dstack([arr2[..., :3] * a2, arr2[..., 3:4]])
    pre_im = Image.fromarray(np.clip(pre, 0, 255).astype(np.uint8), "RGBA").resize((nw, nh), _resample)
    p2 = np.asarray(pre_im).astype(np.float32)
    aa = np.clip(p2[..., 3:4], 1.0, 255.0)
    rgb = p2[..., :3] * 255.0 / aa
    obj = Image.fromarray(np.clip(np.dstack([rgb, p2[..., 3:4]]), 0, 255).astype(np.uint8), "RGBA")
    canvas = Image.new("RGBA", (size, size), (60, 64, 72, 0))
    canvas.paste(obj, ((size - nw) // 2, (size - nh) // 2), obj)
    _usm = float(_os2.environ.get("RENDER_USM", "0"))
    if _usm > 0:
        canvas = canvas.filter(ImageFilter.UnsharpMask(radius=1.2, percent=int(_usm * 100), threshold=2))
    canvas.save(dst, "PNG", dpi=(1000, 1000), optimize=True)
    return {"src": src, "dst": dst, "src_size": [w, h], "object": [nw, nh],
            "margins": [(size - nh) // 2, size - nh - (size - nh) // 2,
                        (size - nw) // 2, size - nw - (size - nw) // 2]}


def stats(p):
    im = Image.open(p).convert("RGBA")
    w, h = im.size
    px = im.load()
    minx, miny, maxx, maxy = w, h, -1, -1
    n = gold = 0
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a > 16:
                n += 1
                minx = min(minx, x); miny = min(miny, y)
                maxx = max(maxx, x); maxy = max(maxy, y)
                if r > 120 and g > 90 and b < 90:
                    gold += 1
    box = [maxx - minx + 1, maxy - miny + 1] if maxx >= 0 else [0, 0]
    return {"file": p, "size": [w, h], "object": box,
            "margins": [miny, h - 1 - maxy, minx, w - 1 - maxx],
            "fill_pct": round(100.0 * n / (w * h), 1),
            "gold_pct": round(100.0 * gold / max(n, 1), 2)}


def main(a):
    if a and a[0] == "--compare":
        out = [stats(a[1]), stats(a[2])]
        print("REF ", out[0])
        print("GOT ", out[1])
        print("delta margins", [out[1]["margins"][i] - out[0]["margins"][i] for i in range(4)])
        return
    size, margin = SIZE, MARGIN
    rest = []
    i = 0
    while i < len(a):
        if a[i] == "--size":
            size = int(a[i + 1]); i += 2
        elif a[i] == "--margin":
            margin = int(a[i + 1]); i += 2
        else:
            rest.append(a[i]); i += 1
    if len(rest) < 2:
        raise SystemExit(__doc__)
    print(key_and_fit(rest[0], rest[1], size, margin))


if __name__ == "__main__":
    main(sys.argv[1:])
