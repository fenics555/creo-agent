"""render_post.py — постобработка растров Creo: ключинг белого фона в альфу,
центрирование на холсте 940x940 RGBA, защитное поле, pHYs=39370 (1000 dpi).

usage:
  render_post.py IN.tif OUT.png [--size 940] [--margin 32]
  render_post.py --compare REF.png GOT.png
Правила: SKILL_creo_jlink_raster_render.md §7; паспорт — SKILL_prog_3d_viewer_edges.md §16.
"""
import sys
from PIL import Image, ImageFilter

SIZE = 940
MARGIN = 36
PHYS = 39370


def key_and_fit(src, dst, size=SIZE, margin=MARGIN):
    im = Image.open(src).convert("RGBA")
    w, h = im.size
    px = im.load()
    # Фон окна Creo — вертикальный градиент (например, (0,92,154) → (0,17,49)).
    # Ключим по расстоянию до цветовой линии градиента: убирает и «запертый» фон в полостях,
    # не оставляя рваных краёв; кромка сглаживается (замер 23.12.2026).
    def avg(pts):
        rr = gg = bb2 = 0
        for xx, yy in pts:
            cc = px[xx, yy]
            rr += cc[0]
            gg += cc[1]
            bb2 += cc[2]
        n = len(pts)
        return rr / n, gg / n, bb2 / n

    top = avg([(x, 1) for x in range(0, w, max(1, w // 20))])
    bot = avg([(x, h - 2) for x in range(0, w, max(1, w // 20))])
    dr = [bot[i] - top[i] for i in range(3)]
    dd = sum(v * v for v in dr) or 1.0
    tol = 40
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            t = ((r - top[0]) * dr[0] + (g - top[1]) * dr[1] + (b - top[2]) * dr[2]) / dd
            t = 0.0 if t < 0 else (1.0 if t > 1 else t)
            er, eg, eb = top[0] + dr[0] * t, top[1] + dr[1] * t, top[2] + dr[2] * t
            d = ((r - er) ** 2 + (g - eg) ** 2 + (b - eb) ** 2) ** 0.5
            if d <= tol and (b - r) >= 15:
                px[x, y] = (255, 255, 255, 0)
            elif d <= tol * 1.7 and a and (b - r) >= 10:
                px[x, y] = (r, g, b, max(0, int(a * 0.35)))
    _rc = [0]
    # Creo рисует рёбра светлыми: перекрашиваем в тон завода (тонкие тёмные)
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a > 16 and r > 200 and g > 200 and b > 200:
                px[x, y] = (45, 48, 55, a)
                _rc[0] += 1
    # Прозрачные пиксели делаем тёмными: иначе LANCZOS подмешивает белый фон в кромку (белый ореол)
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a == 0:
                px[x, y] = (60, 64, 72, 0)
    print("recolor done", _rc[0])
    im.putalpha(im.getchannel("A").filter(ImageFilter.GaussianBlur(0.4)))
    bbox = im.getchannel("A").point(lambda v: 255 if v > 24 else 0).getbbox()
    if not bbox:
        raise SystemExit("пустой растр: " + src)
    obj = im.crop(bbox)
    ow, oh = obj.size
    limit = size - 2 * margin
    k = min(limit / float(ow), limit / float(oh))
    nw, nh = max(1, int(round(ow * k))), max(1, int(round(oh * k)))
    obj = obj.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (60, 64, 72, 0))
    canvas.paste(obj, ((size - nw) // 2, (size - nh) // 2), obj)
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
