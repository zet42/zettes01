import colorsys, os, re, struct, subprocess, sys
from PIL import Image, ImageFont

CONFIG = {"kirim": "glow", "nama": "glow", "ft": "none", "rasio": "4/3"}

GELAP_GLOW = float(os.environ.get("TEMA_GELAP", "0.65"))
_EMO = re.compile("[\U0001F000-\U0001FFFF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\u200d\ufe0f]+")
_TAG = re.compile(r"\[[^\]]*\]|\([^)]*\)")
bersih = lambda t: re.sub(r"\s+", " ", _EMO.sub("", (t or "").replace("{", "").replace("}", "").replace("\\", ""))).strip()


def hsv(h, s, v):
    return tuple(round(255 * c) for c in colorsys.hsv_to_rgb(h % 1.0, min(1.0, max(0.0, s)), min(1.0, max(0.0, v))))


def bgr(rgb):
    return "&H00%02X%02X%02X&" % (rgb[2], rgb[1], rgb[0])


def _glow_dir(vin):
    import hashlib
    st = os.stat(vin)
    k = hashlib.sha1(f"{os.path.basename(vin)}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:16]
    d = os.path.expanduser(f"~/.cache/clipper/edit/glow_{k}")
    os.makedirs(d, exist_ok=True)
    return d


def ekstrak_frame(vin, T, dur):
    gd = _glow_dir(vin)
    key = f"{os.path.basename(vin)}|{os.stat(vin).st_size}|{dur:.3f}"
    kf = os.path.join(gd, "tf.key")
    if os.path.isfile(os.path.join(gd, "tf3.png")) and os.path.isfile(kf) and open(kf).read() == key:
        return gd
    for i, ts in enumerate((0.3 if dur >= 0.6 else 0.0, dur / 2.0, max(0.0, dur - 0.5)), 1):
        out = os.path.join(gd, f"tf{i}.png")
        r = subprocess.run(
            ["ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", f"{ts:.3f}", "-i", vin, "-frames:v", "1", "-vf", "scale=48:-2", out],
            capture_output=True, text=True,
        )
        if r.returncode != 0 or not os.path.isfile(out):
            sys.exit(r.stderr.strip() or f"Gagal ekstrak frame tema {i}")
    open(kf, "w").write(key)
    return gd


def hue(T):
    pix = []
    for i in (1, 2, 3):
        raw = Image.open(os.path.join(T, f"tf{i}.png")).convert("RGB").tobytes()
        pix += [(raw[j], raw[j + 1], raw[j + 2]) for j in range(0, len(raw), 3)]
    NB = 12
    bw = [0.0] * NB
    bs = [[0.0, 0.0, 0.0] for _ in range(NB)]
    warna = 0
    for r, g, b in pix:
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        if s < 0.18 or v < 0.15:
            continue
        warna += 1
        w = s * v
        k = int(h * NB) % NB
        bw[k] += w
        bs[k][0] += r * w; bs[k][1] += g * w; bs[k][2] += b * w
    if pix and warna / len(pix) >= 0.08 and max(bw) > 0:
        k = max(range(NB), key=lambda x: bw[x])
        return colorsys.rgb_to_hsv(*(bs[k][c] / bw[k] / 255 for c in range(3)))[0], True
    return 0.60, False


def font_meta(path):
    f = ImageFont.truetype(path, 1000)
    a, d_m = f.getmetrics()
    th, asc = (a + d_m) / 1000.0, a / 1000.0
    try:
        raw = open(path, "rb").read()
        n = struct.unpack(">H", raw[4:6])[0]
        tab = {struct.unpack(">4s", raw[12 + 16 * i:16 + 16 * i])[0]: struct.unpack(">I", raw[20 + 16 * i:24 + 16 * i])[0] for i in range(n)}
        upem = struct.unpack(">H", raw[tab[b"head"] + 18:tab[b"head"] + 20])[0]
        wa, wd = struct.unpack(">HH", raw[tab[b"OS/2"] + 74:tab[b"OS/2"] + 78])
        if wa + wd:
            th, asc = (wa + wd) / float(upem), wa / float(upem)
    except Exception:
        pass
    fam, st = f.getname()
    afam = fam if st in ("Regular", "Bold", "Italic", "Bold Italic") else fam + " " + st
    bold = 1 if st in ("Bold", "Bold Italic") else 0
    ital = 1 if st in ("Italic", "Bold Italic") else 0
    return afam, bold, ital, th, asc


def fit_sz(hf, s, teks, mw):
    while s > 16 and ImageFont.truetype(hf, s).getlength(teks) > mw:
        s -= 2
    return s


def circle_path(cx, cy, r):
    k = 0.5523 * r
    f = lambda a, b: f"{a:.1f} {b:.1f}"
    return (
        f"m {f(cx, cy - r)} "
        f"b {f(cx + k, cy - r)} {f(cx + r, cy - k)} {f(cx + r, cy)} "
        f"b {f(cx + r, cy + k)} {f(cx + k, cy + r)} {f(cx, cy + r)} "
        f"b {f(cx - k, cy + r)} {f(cx - r, cy + k)} {f(cx - r, cy)} "
        f"b {f(cx - r, cy - k)} {f(cx - k, cy - r)} {f(cx, cy - r)}"
    )


def card_events(cx, fy, cw, FH, ac_col, handle, k_txt, hf, th):
    vx, vy, vw, vh = cx + 24, fy + 21, cw - 48, FH - 104
    R, k = 60, 0.5523 * 60
    x1, y1, vx1, vy1 = cx + cw, fy + FH, vx + vw, vy + vh
    frame_parts = [
        f"m {cx+R} {fy} l {x1-R} {fy} l {x1-R} {vy} l {cx+R} {vy}",
        f"m {cx} {fy+R} l {vx} {fy+R} l {vx} {y1-R} l {cx} {y1-R}",
        f"m {vx1} {fy+R} l {x1} {fy+R} l {x1} {y1-R} l {vx1} {y1-R}",
        f"m {cx+R} {vy1} l {x1-R} {vy1} l {x1-R} {y1} l {cx+R} {y1}",
        f"m {cx+R} {fy} l {cx+R} {vy} l {vx} {vy} l {vx} {fy+R} l {cx} {fy+R} b {cx} {fy+R-k:.1f} {cx+R-k:.1f} {fy} {cx+R} {fy}",
        f"m {x1-R} {fy} b {x1-R+k:.1f} {fy} {x1} {fy+R-k:.1f} {x1} {fy+R} l {vx1} {fy+R} l {vx1} {vy} l {x1-R} {vy}",
        f"m {cx} {y1-R} l {vx} {y1-R} l {vx} {vy1} l {cx+R} {vy1} l {cx+R} {y1} b {cx+R-k:.1f} {y1} {cx} {y1-R+k:.1f} {cx} {y1-R}",
        f"m {vx1} {y1-R} l {x1} {y1-R} b {x1} {y1-R+k:.1f} {x1-R+k:.1f} {y1} {x1-R} {y1} l {x1-R} {vy1} l {vx1} {vy1}",
    ]
    r, c = 36, 0.4477 * 36
    ox0, oy0, ox1, oy1 = vx - 1, vy - 1, vx1 + 1, vy1 + 1
    corner_parts = [
        f"m {ox0} {oy0} l {vx+r} {oy0} l {vx+r} {vy} b {vx+c:.1f} {vy} {vx} {vy+c:.1f} {vx} {vy+r} l {ox0} {vy+r}",
        f"m {ox1} {oy0} l {ox1} {vy+r} l {vx1} {vy+r} b {vx1} {vy+c:.1f} {vx1-c:.1f} {vy} {vx1-r} {vy} l {vx1-r} {oy0}",
        f"m {ox1} {oy1} l {vx1-r} {oy1} l {vx1-r} {vy1} b {vx1-c:.1f} {vy1} {vx1} {vy1-c:.1f} {vx1} {vy1-r} l {ox1} {vy1-r}",
        f"m {ox0} {oy1} l {ox0} {vy1-r} l {vx} {vy1-r} b {vx} {vy1-c:.1f} {vx+c:.1f} {vy1} {vx+r} {vy1} l {vx+r} {oy1}",
    ]
    ki = 0.5523 * (R - 4)
    ring_parts = [
        f"m {cx+R} {fy} l {x1-R} {fy} l {x1-R} {fy+4} l {cx+R} {fy+4}",
        f"m {cx+R} {y1-4} l {x1-R} {y1-4} l {x1-R} {y1} l {cx+R} {y1}",
        f"m {cx} {fy+R} l {cx+4} {fy+R} l {cx+4} {y1-R} l {cx} {y1-R}",
        f"m {x1-4} {fy+R} l {x1} {fy+R} l {x1} {y1-R} l {x1-4} {y1-R}",
        f"m {cx} {fy+R} b {cx} {fy+R-k:.1f} {cx+R-k:.1f} {fy} {cx+R} {fy} l {cx+R} {fy+4} b {cx+R-ki:.1f} {fy+4} {cx+4} {fy+R-ki:.1f} {cx+4} {fy+R}",
        f"m {x1-R} {fy} b {x1-R+k:.1f} {fy} {x1} {fy+R-k:.1f} {x1} {fy+R} l {x1-4} {fy+R} b {x1-4} {fy+R-ki:.1f} {x1-R+ki:.1f} {fy+4} {x1-R} {fy+4}",
        f"m {x1} {y1-R} b {x1} {y1-R+k:.1f} {x1-R+k:.1f} {y1} {x1-R} {y1} l {x1-R} {y1-4} b {x1-R+ki:.1f} {y1-4} {x1-4} {y1-R+ki:.1f} {x1-4} {y1-R}",
        f"m {cx+R} {y1} b {cx+R-k:.1f} {y1} {cx} {y1-R+k:.1f} {cx} {y1-R} l {cx+4} {y1-R} b {cx+4} {y1-R+ki:.1f} {cx+R-ki:.1f} {y1-4} {cx+R} {y1-4}",
    ]
    ys = fy + FH - 76
    ev = [
        *(f"Dialogue: 0,0:00:00.00,9:59:59.00,UI,,0,0,0,,{{\\an7\\pos(0,0)\\1c&H00130E0E&\\p1}}{p}{{\\p0}}" for p in frame_parts + corner_parts),
        *(f"Dialogue: 1,0:00:00.00,9:59:59.00,UI,,0,0,0,,{{\\an7\\pos(0,0)\\1c{bgr(ac_col)}\\p1}}{p}{{\\p0}}" for p in ring_parts),
        f"Dialogue: 1,0:00:00.00,9:59:59.00,UI,,0,0,0,,{{\\an7\\pos(0,0)\\1c&H00FFFFFF&\\alpha&HE3&\\p1}}m {cx+36} {ys} l {x1-36} {ys} l {x1-36} {ys+2} l {cx+36} {ys+2}{{\\p0}}",
    ]
    handle = bersih(handle)
    if handle:
        sz_h = round(fit_sz(hf, 32, handle, cw - 400) * th)
        ev.append(f"Dialogue: 1,0:00:00.00,9:59:59.00,UI,,0,0,0,,{{\\an7\\pos(0,0)\\1c{bgr(ac_col)}\\p1}}{circle_path(cx + 45, ys + 38, 9)}{{\\p0}}")
        ev.append(f"Dialogue: 1,0:00:00.00,9:59:59.00,UI,,0,0,0,,{{\\an4\\pos({cx+68},{ys+38})\\fs{sz_h}\\alpha&H87&}}{handle}")
    if k_txt:
        sz_k = round(24 * th)
        ev.append(f"Dialogue: 1,0:00:00.00,9:59:59.00,UI,,0,0,0,,{{\\an6\\pos({x1-36},{ys+38})\\fs{sz_k}\\alpha&H87&}}{k_txt.upper()}")
    return ev


def wrap(t, f, mw):
    L, c = [], ""
    for w in t.split():
        x = (c + " " + w).strip()
        if c and f.getlength(x) > mw:
            L.append(c); c = w
        else:
            c = x
    return L + [c] if c else L or [""]


def judul_fit(t, hf, mw, smax=66, smin=44):
    t = bersih(t)
    for s in range(smax, smin - 1, -2):
        f = ImageFont.truetype(hf, s)
        L = wrap(t, f, mw)
        if len(L) <= 2 and all(f.getlength(x) <= mw for x in L):
            return f, L, s
    f = ImageFont.truetype(hf, smin)
    L = wrap(t, f, mw)
    if len(L) > 2:
        l2 = " ".join(L[1:])
        while l2 and f.getlength(l2 + "...") > mw:
            l2 = l2.rsplit(" ", 1)[0] if " " in l2 else l2[:-1]
        L = [L[0], l2 + "..."]
    return f, [x[:-1] if f.getlength(x) > mw else x for x in L], smin


def detik(t):
    h, m, s = t.replace(",", ".").split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def ass_t(x):
    cs = int(round(max(0.0, x) * 100))
    return "%d:%02d:%02d.%02d" % (cs // 360000, cs // 6000 % 60, cs // 100 % 60, cs % 100)


def bagi(wl, n, sp):
    N = len(wl)
    pre = [0.0]
    for w in wl:
        pre.append(pre[-1] + w)
    lebar = lambda i, j: pre[j] - pre[i] + sp * (j - i - 1)
    INF = (1e18, 1e18)
    best = [[INF] * (N + 1) for _ in range(n + 1)]
    cut = [[0] * (N + 1) for _ in range(n + 1)]
    best[0][0] = (0.0, 0.0)
    for k in range(1, n + 1):
        for j in range(k, N + 1):
            for i in range(k - 1, j):
                if best[k - 1][i] == INF:
                    continue
                w = lebar(i, j)
                v = (max(best[k - 1][i][0], w), best[k - 1][i][1] + w * w)
                if v < best[k][j]:
                    best[k][j] = v; cut[k][j] = i
    hasil, j = [], N
    for k in range(n, 0, -1):
        i = cut[k][j]; hasil.append((i, j)); j = i
    return hasil[::-1]


def parse_srt_words(srt_p):
    cues = []
    akhir_sblm = 0.0
    for blok in re.split(r"\n\s*\n", open(srt_p, encoding="utf-8-sig").read().strip()):
        b = [x for x in blok.splitlines() if x.strip()]
        if len(b) < 2:
            continue
        i = 1 if "-->" in b[1] else 0
        if "-->" not in b[i]:
            continue
        a, z = [detik(x.strip().split()[0]) for x in b[i].split("-->")]
        baris = [re.sub(r"<[^>]*>|\{[^}]*\}|[{}\\]", "", x).replace("*", "").strip() for x in b[i + 1:]]
        teks_b = re.sub(r"\s+", " ", _TAG.sub(" ", " ".join(x for x in baris if x))).strip()
        if not teks_b:
            continue
        a = max(a, akhir_sblm)
        if z <= a + 0.01:
            continue
        kata = teks_b.split()
        if len(kata) == 1:
            cues.append((a, z, kata[0]))
        else:
            bobot = [max(1, len(re.sub(r"\W", "", w, flags=re.UNICODE)) or 1) for w in kata]
            tot = float(sum(bobot))
            cur = a
            for w, bw in zip(kata, bobot):
                nxt = cur + (z - a) * bw / tot
                cues.append((cur, max(nxt, cur + 0.02), w))
                cur = nxt
        akhir_sblm = z

    groups = []
    for s, e, t in cues:
        g = groups[-1] if groups else None
        if g:
            cur_txt = " ".join(x[2] for x in g)
            if (
                len(g) < 5
                and len(cur_txt + " " + t) <= 32
                and (s - g[-1][1]) < 0.55
                and not g[-1][2].endswith((".", "!", "?"))
                and not (g[-1][2].endswith((",", ";", ":")) and len(g) >= 3)
            ):
                g.append((s, e, t))
                continue
        groups.append([(s, e, t)])
    return groups


def prep(T, vin, srt, dur, fd, hook, handle, kanal):
    hf = os.path.join(fd, "PlusJakartaSans-ExtraBold.ttf")
    if not os.path.isfile(hf):
        sys.exit(f"Font tidak ditemukan: {hf}")

    BNX, BNW, CW, CX, VWB, VXO = 40, 1000, 1000, 40, 952, 64
    num, den = 4, 3
    VH = (VWB * den // num) // 2 * 2
    BH, FH, SZ, GP, GW, WH = 288, VH + 104, 106, 28, 36, 38
    BY = ((1920 - (BH + FH + GP + SZ + GW + WH)) // 4) * 2
    FY, VY = BY + BH, BY + BH + 21
    SBOT = FY + FH + GP + SZ
    MV = (1920 - (SBOT - 20)) * 288.0 / 1920.0

    gd = ekstrak_frame(vin, T, dur)
    h, ok = hue(gd)
    ACC = hsv(h, 0.72 if ok else 0.45, 1.0)
    ac = tuple(int(c * GELAP_GLOW) for c in ACC)
    aksen = bgr(ACC)

    afam, bold, ital, th, asc = font_meta(hf)
    k_txt = bersih(kanal)
    st_ui = f"Style: UI,{afam},28,&H00FFFFFF&,&H00FFFFFF&,&H00000000&,&H00000000,{bold},{ital},0,0,100,100,0,0,1,0,0,7,0,0,0,1"
    ev_ui = card_events(CX, FY, CW, FH, ac, handle, k_txt, hf, th)

    s = bersih(hook)
    m = re.search(r"\*+[^*\s]", s)
    kunci = len(s[:m.start()].replace("*", "").split()) if m else -1
    judul = s.replace("*", "")
    mw, bx = BNW - 20, BNX + 8
    if k_txt:
        sz_b = round(24 * th)
        ev_ui.append(f"Dialogue: 1,0:00:00.00,9:59:59.00,UI,,0,0,0,,{{\\an7\\pos(0,0)\\1c{bgr(ACC)}\\p1}}m {bx} {BY+26} l {bx+4} {BY+26} l {bx+4} {BY+54} l {bx} {BY+54}{{\\p0}}")
        ev_ui.append(f"Dialogue: 2,0:00:00.00,9:59:59.00,UI,,0,0,0,,{{\\an4\\pos({bx+16},{BY+40})\\fs{sz_b}\\fsp2\\1c&H00F4F6F8&}}{k_txt.upper()}")

    _, L, sz_p = judul_fit(judul, hf, mw)
    sz_a = round(sz_p * th)
    ys_b = [BY + 176] if len(L) == 1 else [BY + 150, BY + 226]
    n = 0
    for l, yb in zip(L, ys_b):
        yt = round(yb - asc * sz_p)
        w = l.split()
        if 0 <= kunci - n < len(w):
            j = kunci - n
            w[j] = "{\\1c&H00463CFF&}" + w[j] + "{\\1c&H00FFFFFF&}"
        ev_ui.append(f"Dialogue: 2,0:00:00.00,9:59:59.00,UI,,0,0,0,,{{\\an7\\pos({bx},{yt})\\fs{sz_a}\\bord2\\3c&H00463E38&}}{' '.join(w)}")
        n += len(w)

    SIZE = int(os.environ.get("KOTAK_SZ", "76"))
    YB = 1920 - MV * 1920 / 288.0
    CX_S, MAXW = 540, int(os.environ.get("KOTAK_MAXW", "940"))
    LH = round(SIZE * 1.15)
    OUT = max(2, round(SIZE * 0.025))
    f_sub = ImageFont.truetype(hf, 1000)
    EM = SIZE / th
    lw_ = lambda t: f_sub.getlength(t) * EM / 1000.0
    SP = lw_(" ")
    st_sub = f"Style: Kata,{afam},{SIZE},&H00F4F6F8,&H00F4F6F8,&H00463E38,&H00000000,{bold},{ital},0,0,100,100,0,0,1,{OUT},0,4,0,0,0,1"

    ev_sub = []
    groups = parse_srt_words(srt)
    for gi, g in enumerate(groups):
        wl = [lw_(w[2]) for w in g]
        nb, cw = 1, 0.0
        for idx, lw in enumerate(wl):
            if idx and cw + SP + lw > MAXW:
                nb += 1; cw = lw
            else:
                cw = lw if idx == 0 else cw + SP + lw
        potong = bagi(wl, nb, SP)
        next_s = groups[gi + 1][0][0] if gi + 1 < len(groups) else g[-1][1] + 0.5
        yc = YB - LH / 2.0
        for p0, p1 in potong:
            tl = sum(wl[p0:p1]) + SP * (p1 - p0 - 1)
            x = CX_S - tl / 2.0
            t0 = g[p0][0]
            t1 = g[p1][0] if p1 < len(g) else min(next_s, max(g[-1][1], g[-1][0] + 0.05))
            pos = []
            for j in range(p0, p1):
                pos.append((x, wl[j]))
                x += wl[j] + SP
            ts0, ts1 = ass_t(t0), ass_t(t1)
            for j, (xk, _) in zip(range(p0, p1), pos):
                wj_s = g[j][0]
                wj_e = g[j + 1][0] if j + 1 < p1 else t1
                tsj0, tsj1 = ass_t(wj_s), ass_t(wj_e)
                px, py = round(xk), round(yc)
                if ts0 != tsj0:
                    ev_sub.append(f"Dialogue: 0,{ts0},{tsj0},Kata,,0,0,0,,{{\\pos({px},{py})}}{g[j][2]}")
                if tsj0 != tsj1:
                    ev_sub.append(f"Dialogue: 0,{tsj0},{tsj1},Kata,,0,0,0,,{{\\pos({px},{py})\\1c{aksen}}}{g[j][2]}")
                if tsj1 != ts1:
                    ev_sub.append(f"Dialogue: 0,{tsj1},{ts1},Kata,,0,0,0,,{{\\pos({px},{py})}}{g[j][2]}")

    ass_out = os.path.join(T, "cc.ass")
    with open(ass_out, "w", encoding="utf-8") as fh:
        fh.write(f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{st_sub}
{st_ui}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""")
        fh.write("\n".join(ev_sub + ev_ui) + "\n")
    print(f"{VWB} {VH} {VXO} {VY} 4/3 0 1.0 0.40")


if __name__ == "__main__":
    T, vin, srt, dur, fd, hook, handle, kanal = sys.argv[1:9]
    prep(T, vin, srt, float(dur), fd, hook, handle, kanal)
