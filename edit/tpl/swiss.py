import os, re, struct, sys
from PIL import ImageFont

CONFIG = {"kirim": "swiss", "nama": "swiss", "ft": "active", "rasio": "11/12"}

STOP = {
    "yang", "di", "ke", "dari", "dan", "atau", "ini", "itu", "adalah", "untuk",
    "dengan", "pada", "dalam", "tidak", "nggak", "gak", "ga", "aja", "juga",
    "sudah", "udah", "lagi", "akan", "bisa", "kalau", "kalo", "karena", "karna",
    "seperti", "kaya", "kayak", "jadi", "tapi", "tetapi", "sama", "buat", "oleh",
    "tentang", "atas", "bawah", "sih", "nih", "tuh", "dong", "deh", "kan", "ya",
    "yah", "lah", "pun", "nya", "aku", "gue", "gua", "lu", "kamu", "kita", "kami",
    "dia", "mereka", "ada", "apa", "siapa", "mana", "gitu", "begitu", "saat",
    "waktu", "bila", "agar", "supaya", "masih", "belum", "hanya", "cuma",
    "the", "and", "of", "to", "in", "is", "it", "that", "this", "for", "with",
    "on", "at", "by", "from", "or", "as", "be", "are", "was", "were", "so",
    "but", "not", "you", "we", "they", "he", "she", "my", "your", "our", "a", "an",
}
_EMO = re.compile("[\U0001F000-\U0001FFFF\u2300-\u23FF\u2600-\u27BF\u2B00-\u2BFF\u200d\ufe0f]+")
_TAG = re.compile(r"\[[^\]]*\]|\([^)]*\)")
bersih_ui = lambda t: re.sub(r"\s+", " ", _EMO.sub("", (t or "").replace("{", "").replace("}", "").replace("\\", ""))).strip()


def _tinggi_baris(path, cadangan):
    try:
        d = open(path, "rb").read()
        n = struct.unpack(">H", d[4:6])[0]
        tab = {struct.unpack(">4s", d[12 + 16 * i:16 + 16 * i])[0]: struct.unpack(">I", d[20 + 16 * i:24 + 16 * i])[0] for i in range(n)}
        upem = struct.unpack(">H", d[tab[b"head"] + 18:tab[b"head"] + 20])[0]
        wa, wd = struct.unpack(">HH", d[tab[b"OS/2"] + 74:tab[b"OS/2"] + 78])
        if wa + wd:
            return (wa + wd) / float(upem)
    except Exception:
        pass
    return cadangan


def fit_sz(path, s, teks, mw):
    while s > 16 and ImageFont.truetype(path, s).getlength(teks) > mw:
        s -= 2
    return s


def detik(t):
    h, m, s = t.replace(",", ".").split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def ass_t(x):
    cs = int(round(max(0.0, x) * 100))
    return "%d:%02d:%02d.%02d" % (cs // 360000, cs // 6000 % 60, cs // 100 % 60, cs % 100)


def pilih_penting(ws):
    n = len(ws)
    imp = [w[3] for w in ws]
    if any(imp):
        return imp
    durs = [w[1] - w[0] for w in ws]
    avg_d = sum(durs) / max(1, n)
    skor = []
    for idx, (s, e, t, _) in enumerate(ws):
        clean = re.sub(r"[^\w]", "", t, flags=re.UNICODE).lower()
        sc = 0.0 if (not clean or len(clean) < 4 or clean in STOP) else len(clean) + (1.5 if (e - s) > avg_d * 1.1 else 0.0)
        skor.append((sc, idx))
    kandidat = [idx for sc, idx in sorted(skor, reverse=True) if sc > 0.0]
    target_n = 1 if n <= 5 else 2
    if not kandidat:
        fallback = sorted(((len(re.sub(r"[^\w]", "", w[2], flags=re.UNICODE)), idx) for idx, w in enumerate(ws)), reverse=True)
        kandidat = [idx for ln, idx in fallback if ln >= 3][:1]
    dipilih = []
    for idx in kandidat:
        if all(abs(idx - d) > 1 for d in dipilih):
            dipilih.append(idx)
        if len(dipilih) >= target_n:
            break
    if not dipilih and kandidat:
        dipilih.append(kandidat[0])
    for idx in dipilih:
        imp[idx] = True
    return imp


def prep(T, vin, srt, dur, fd, hook, handle, kanal):
    f_reg = os.path.join(fd, "DMSerifDisplay-Regular.ttf")
    f_ital = os.path.join(fd, "DMSerifDisplay-Italic.ttf")
    f_msb = os.path.join(fd, "Montserrat-SemiBold.ttf")
    for p in (f_reg, f_ital, f_msb):
        if not os.path.isfile(p):
            sys.exit(f"Font tidak ditemukan: {p}")

    VWB, VXO, VYO = 920, 80, 240
    VHD = (VWB * 12 // 11) // 2 * 2
    X0, Y0, MAXW = VXO, 1295, VWB - 20
    SZ = int(os.environ.get("SWISS_SUB_SZ", "90"))
    SZ_IMP = int(os.environ.get("SWISS_SUB_IMP", str(round(SZ * 1.24))))
    MAX_KATA_BARIS, MAX_BARIS = 4, 3

    _fr = ImageFont.truetype(f_reg, 1000)
    _fi = ImageFont.truetype(f_ital, 1000)
    _a, _d = _fr.getmetrics()
    TH = _tinggi_baris(f_reg, (_a + _d) / 1000.0)
    FAM = _fr.getname()[0]
    TH_MSB = _tinggi_baris(f_msb, 1.562)
    SZ_TM = round(28 * TH_MSB)

    lw_kata = lambda t, imp: (_fi if imp else _fr).getlength(t) * ((SZ_IMP if imp else SZ) / TH) / 1000.0
    SP = lw_kata(" ", False)

    cues, akhir_sblm = [], 0.0
    for blok in re.split(r"\n\s*\n", open(srt, encoding="utf-8-sig").read().strip()):
        b = [x for x in blok.splitlines() if x.strip()]
        if len(b) < 2:
            continue
        i = 1 if "-->" in b[1] else 0
        if "-->" not in b[i]:
            continue
        a, z = [detik(x.strip().split()[0]) for x in b[i].split("-->")]
        baris_t = [re.sub(r"<[^>]*>|\{[^}]*\}|[{}\\]", "", x).strip() for x in b[i + 1:]]
        teks_b = re.sub(r"\s+", " ", _TAG.sub(" ", " ".join(x for x in baris_t if x))).strip()
        if not teks_b:
            continue
        a = max(a, akhir_sblm)
        if z <= a + 0.01:
            continue
        kata_raw = teks_b.split()
        if len(kata_raw) == 1:
            w = kata_raw[0]
            star = "*" in w
            wc = w.replace("*", "")
            if wc:
                cues.append((a, z, [(a, max(z, a + 0.03), wc, star)]))
        else:
            bobot = [max(1, len(re.sub(r"\W", "", w.replace("*", ""), flags=re.UNICODE)) or 1) for w in kata_raw]
            tot = float(sum(bobot))
            cur, ws_list = a, []
            for w, bw in zip(kata_raw, bobot):
                nxt = cur + (z - a) * bw / tot
                star = "*" in w
                wc = w.replace("*", "")
                if wc:
                    ws_list.append((cur, max(nxt, cur + 0.03), wc, star))
                cur = nxt
            if ws_list:
                cues.append((a, z, ws_list))
        akhir_sblm = z

    groups = []
    for a, z, ws in cues:
        if groups:
            ga, gz, gws = groups[-1]
            tutup = gws[-1][2].endswith((".", "!", "?"))
            if (a - gz) < 0.65 and not tutup and (len(gws) + len(ws)) <= 11:
                groups[-1] = (ga, z, gws + ws)
                continue
        groups.append((a, z, list(ws)))

    lines = [f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{FAM},{SZ},&H00E9EFF2&,&H00E9EFF2&,&H00000000&,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
Style: UI,Montserrat SemiBold,{SZ_TM},&H00E2EAEE&,&H00E2EAEE&,&H00000000&,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"""]

    end_all = ass_t(dur + 1.0)
    r, c = 32, 0.4477 * 32
    x0, y0, x1, y1 = VXO, VYO, VXO + VWB, VYO + VHD
    ox0, oy0, ox1, oy1 = x0 - 1, y0 - 1, x1 + 1, y1 + 1
    for cp in (
        f"m {ox0} {oy0} l {x0+r} {oy0} l {x0+r} {y0} b {x0+c:.1f} {y0} {x0} {y0+c:.1f} {x0} {y0+r} l {ox0} {y0+r}",
        f"m {ox1} {oy0} l {ox1} {y0+r} l {x1} {y0+r} b {x1} {y0+c:.1f} {x1-c:.1f} {y0} {x1-r} {y0} l {x1-r} {oy0}",
        f"m {ox1} {oy1} l {x1-r} {oy1} l {x1-r} {y1} b {x1-c:.1f} {y1} {x1} {y1-c:.1f} {x1} {y1-r} l {ox1} {y1-r}",
        f"m {ox0} {oy1} l {ox0} {y1-r} l {x0} {y1-r} b {x0} {y1-c:.1f} {x0+c:.1f} {y1} {x0+r} {y1} l {x0+r} {oy1}",
    ):
        lines.append(f"Dialogue: 1,0:00:00.00,{end_all},UI,,0,0,0,,{{\\an7\\pos(0,0)\\1c&H00000000&\\p1}}{cp}{{\\p0}}")
    lines.append(f"Dialogue: 1,0:00:00.00,{end_all},UI,,0,0,0,,{{\\an7\\pos(0,0)\\1c&H003A3A3A&\\p1}}m 80 158 l 1000 158 l 1000 160 l 80 160{{\\p0}}")
    lines.append(f"Dialogue: 1,0:00:00.00,{end_all},UI,,0,0,0,,{{\\an7\\pos(0,0)\\1c&H003A3A3A&\\p1}}m 80 1675 l 1000 1675 l 1000 1677 l 80 1677{{\\p0}}")
    lines.append(f"Dialogue: 1,0:00:00.00,{end_all},UI,,0,0,0,,{{\\an7\\pos(0,0)\\1c&H002F4AE0&\\p1}}m 80 197 l 148 197 l 148 203 l 80 203{{\\p0}}")

    h_clean = bersih_ui(handle)
    if h_clean:
        sz_h = round(fit_sz(f_msb, 28, h_clean, 740) * TH_MSB)
        lines.append(f"Dialogue: 1,0:00:00.00,{end_all},UI,,0,0,0,,{{\\an4\\pos(80,114)\\fs{sz_h}}}{h_clean}")

    k_clean = bersih_ui(kanal).upper()
    if k_clean:
        sz_k = round(fit_sz(f_msb, 26, k_clean, 880) * TH_MSB)
        lines.append(f"Dialogue: 1,0:00:00.00,{end_all},UI,,0,0,0,,{{\\an6\\pos(1000,1720)\\fs{sz_k}\\1c&H008C8C8C&}}{k_clean}")

    tot_sec = max(1, int(round(dur)))
    for sec in range(tot_sec):
        t0 = float(sec)
        t1 = dur + 0.5 if sec == tot_sec - 1 else min(dur + 0.5, float(sec + 1))
        rem = max(0, tot_sec - sec)
        lines.append(f"Dialogue: 1,{ass_t(t0)},{ass_t(t1)},UI,,0,0,0,,{{\\an6\\pos(1000,114)}}{rem // 60:02d}:{rem % 60:02d}")

    for gi, (ga, gz, ws) in enumerate(groups):
        imp_all = pilih_penting(ws)
        baris_all, cur, cw = [], [], 0.0
        for idx, w in enumerate(ws):
            wlen = lw_kata(w[2], imp_all[idx])
            add = wlen + (SP if cur else 0.0)
            if cur and (cw + add > MAXW or len(cur) >= MAX_KATA_BARIS):
                baris_all.append(cur); cur, cw = [idx], wlen
            else:
                cur.append(idx); cw += add
        if cur:
            baris_all.append(cur)

        if len(baris_all) <= MAX_BARIS:
            sub_bloks = [baris_all]
        else:
            nb = len(baris_all)
            g = (nb + MAX_BARIS - 1) // MAX_BARIS
            sz_b = (nb + g - 1) // g
            sub_bloks = [baris_all[k:k + sz_b] for k in range(0, nb, sz_b)]

        next_ga = groups[gi + 1][0] if gi + 1 < len(groups) else gz + 0.5
        for bi, grp in enumerate(sub_bloks):
            flat = [idx for ln in grp for idx in ln]
            for k, cur_idx in enumerate(flat):
                t_s = ws[cur_idx][0]
                if k + 1 < len(flat):
                    t_e = ws[flat[k + 1]][0]
                elif bi + 1 < len(sub_bloks):
                    t_e = ws[sub_bloks[bi + 1][0][0]][0]
                else:
                    t_e = min(next_ga, gz + 0.25)
                ts, te = ass_t(t_s), ass_t(t_e)
                if ts == te:
                    continue
                parts = []
                for li, ln in enumerate(grp):
                    if li > 0:
                        parts.append("\\N")
                    for wi, idx in enumerate(ln):
                        sp = " " if wi > 0 else ""
                        al = "\\alpha&H00&" if idx <= cur_idx else "\\alpha&HFF&"
                        tag = f"{{{al}\\i1\\fs{SZ_IMP}\\1c&H002F4AE0&}}" if imp_all[idx] else f"{{{al}\\i0\\fs{SZ}\\1c&H00E9EFF2&}}"
                        parts.append(sp + tag + ws[idx][2])
                lines.append(f"Dialogue: 0,{ts},{te},Sub,,0,0,0,,{{\\an7\\pos({X0},{Y0})}}{''.join(parts)}")

    open(os.path.join(T, "cc.ass"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print(f"{VWB} {VHD} {VXO} {VYO} 11/12 1 auto 0.48")


if __name__ == "__main__":
    T, vin, srt, dur, fd, hook, handle, kanal = sys.argv[1:9]
    prep(T, vin, srt, float(dur), fd, hook, handle, kanal)
