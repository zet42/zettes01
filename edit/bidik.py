#!/usr/bin/env python
import bisect, os, re, signal, subprocess, sys

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
try:
    import cv2
    import numpy as np
except ImportError as e:
    sys.exit(f"Gagal import: {e} (pasang: pkg install opencv-python)")

PW, PH = 1032, 1326
FPS_SATU = float(os.environ.get("BIDIK_FPS", "2") or 2)
FPS_DUA = float(os.environ.get("BIDIK_FPS_DUA", "10") or 10)
SCAN_FPS = float(os.environ.get("BIDIK_SCAN_FPS", "10") or 10)
LEBAR_SCAN = int(os.environ.get("BIDIK_LEBAR", "512") or 512)
DET_LEBAR = int(os.environ.get("BIDIK_DET", "384") or 384)
SKOR_WAJAH, MIN_GERAK, BEDA = 0.6, 0.8, 1.2
MAJU, JENDELA, PENDEK, SELA, SAMBUNG = 0.2, 0.4, 0.6, 1.0, 0.8
GANTI_KAMERA = 28.0
CMD_OUT = os.environ.get("BIDIK_CMD", "")
ZOOM_RAW = (os.environ.get("BIDIK_ZOOM", "auto") or "auto").strip().lower()
ZOOM_VAL = None if ZOOM_RAW in ("", "auto") else min(1.0, max(0.5, float(ZOOM_RAW)))
ZOOM_MIN = min(0.95, max(0.55, float(os.environ.get("BIDIK_ZOOM_MIN", "0.72") or 0.72)))
BIDIK_Y = min(0.7, max(0.25, float(os.environ.get("BIDIK_Y", "0.47") or 0.47)))
RAGU_UTUH, LOMPAT, DIAM = 1.5, 0.18, 0.12

NAMA_MODEL = "face_detection_yunet_2026may.onnx"
MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "facetrack", NAMA_MODEL)
_PROG = os.environ.get("BIDIK_PROG", "")
_PROG_TOTAL = [1.0]
_FASE = [0, 99, ""]
_PROCS = []


def _tutup_anak(*_):
    for p in list(_PROCS):
        try:
            p.kill()
        except Exception:
            pass
    sys.exit(130)


signal.signal(signal.SIGTERM, _tutup_anak)
signal.signal(signal.SIGINT, _tutup_anak)


def info_video(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height:stream_side_data=rotation:format=duration", "-of", "default=nw=1", path],
        capture_output=True, text=True,
    ).stdout
    nilai = dict(b.split("=", 1) for b in out.split() if "=" in b)
    try:
        w, h, dur = int(nilai["width"]), int(nilai["height"]), float(nilai["duration"])
    except (KeyError, ValueError):
        sys.exit("Video tidak bisa dibaca.")
    try:
        rot = abs(int(float(nilai.get("rotation", 0))))
    except (ValueError, TypeError):
        rot = 0
    return (h, w, dur) if rot % 180 == 90 else (w, h, dur)


def fps_video(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=avg_frame_rate", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    try:
        a, b = out.strip().strip(",").split("/")
        r = float(a) / float(b)
    except (ValueError, ZeroDivisionError):
        return 30.0
    return round(min(30.0, r), 3) if r >= 10 else 30.0


def waktu_srt(path, mulai, lama):
    teks = open(path, encoding="utf-8", errors="ignore").read()
    pola = r"(\d+):(\d\d):(\d\d)[,.](\d+)\s*-->\s*(\d+):(\d\d):(\d\d)[,.](\d+)"
    hasil = []
    for g in re.findall(pola, teks):
        a = int(g[0]) * 3600 + int(g[1]) * 60 + int(g[2]) + float("0." + g[3])
        b = int(g[4]) * 3600 + int(g[5]) * 60 + int(g[6]) + float("0." + g[7])
        if b > mulai and a < mulai + lama:
            hasil.append((a - mulai, b - mulai))
    return hasil


def potongan(abu, cx, cy, w, h, uk):
    p = cv2.getRectSubPix(abu, (max(8, int(round(w))), max(6, int(round(h)))), (float(cx), float(cy)))
    p = cv2.resize(p, uk, interpolation=cv2.INTER_AREA).astype(np.float32)
    return p - p.mean()


def selisih(lama, baru):
    inti = lama[3:-3, 3:-3]
    peta = cv2.matchTemplate(baru, inti, cv2.TM_SQDIFF)
    return float(np.sqrt(max(0.0, float(peta.min())) / inti.size))


class Wajah:
    nomor = 0

    def __init__(self, data, t):
        Wajah.nomor += 1
        self.id = Wajah.nomor
        self.mulut = self.atas = self.gerak = None
        self.hilang, self.terakhir_t = 0, t
        self.isi(data, t)

    def isi(self, d, t):
        self.kotak = d[:4].copy()
        self.titik = d[4:14].reshape(5, 2).copy()
        self.hilang, self.terakhir_t = 0, t

    def ukur(self, abu):
        w = float(self.kotak[2])
        mata_ka, mata_ki, hidung, bibir_ka, bibir_ki = self.titik
        m = (bibir_ka + bibir_ki) / 2
        a = (mata_ka + mata_ki + hidung) / 3
        mulut = potongan(abu, m[0], m[1] + 0.04 * w, 0.52 * w, 0.36 * w, (38, 28))
        atas = potongan(abu, a[0], a[1], 0.62 * w, 0.40 * w, (38, 28))
        self.gerak = max(0.0, selisih(self.mulut, mulut) - 0.8 * selisih(self.atas, atas)) if self.mulut is not None else None
        self.mulut, self.atas = mulut, atas


def cocokkan(daftar, deteksi, t):
    pasangan = []
    for i, w in enumerate(daftar):
        for j, d in enumerate(deteksi):
            jarak = np.hypot(*(w.kotak[:2] + w.kotak[2:] / 2 - d[:2] - d[2:4] / 2))
            if jarak < 0.8 * max(w.kotak[2], d[2]):
                pasangan.append((jarak, i, j))
    pakai_i, pakai_j = set(), set()
    for _, i, j in sorted(pasangan):
        if i not in pakai_i and j not in pakai_j:
            daftar[i].isi(deteksi[j], t)
            pakai_i.add(i); pakai_j.add(j)
    for i, w in enumerate(daftar):
        if i not in pakai_i:
            w.hilang += 1; w.mulut = None
    daftar = [w for w in daftar if t - w.terakhir_t <= 0.5]
    return daftar + [Wajah(d, t) for j, d in enumerate(deteksi) if j not in pakai_j]


def pembaca(masuk, vf, cepat=False):
    filt, W, H = vf
    ex = ["-skip_loop_filter", "all"] if cepat else []
    p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", *ex, "-i", masuk, "-an", "-vf", filt,
                          "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    _PROCS.append(p)
    try:
        while True:
            mentah = p.stdout.read(W * H * 3)
            if len(mentah) < W * H * 3:
                break
            yield np.frombuffer(mentah, np.uint8).reshape(H, W, 3)
    finally:
        p.kill(); p.wait()
        if p in _PROCS:
            _PROCS.remove(p)


def _prog(i):
    if _PROG and _PROG_TOTAL[0] and i % 5 == 0:
        a, l, tg = _FASE
        try:
            open(_PROG, "w").write(f"{min(99, a + int(min(1.0, i / _PROG_TOTAL[0]) * l))} {tg}")
        except OSError:
            pass


def scan(masuk, W, H, W0, H0, pa, s_fps, cw0):
    aw = min(LEBAR_SCAN, W) // 2 * 2
    ah = int(round(H * aw / W / 2)) * 2
    filt = f"fps={s_fps},scale={aw}:{ah}:flags=fast_bilinear" if (pa == 0 and H == H0) else f"fps={s_fps},crop={W}:{H}:0:{H0 * pa // 100},scale={aw}:{ah}:flags=fast_bilinear"
    dw = min(DET_LEBAR, aw) // 2 * 2
    dh = int(round(ah * dw / aw / 2)) * 2
    skala_det, k_src = aw / dw, W / aw
    buat = getattr(cv2, "FaceDetectorYN_create", None) or cv2.FaceDetectorYN.create
    detektor = buat(MODEL, "", (dw, dh), SKOR_WAJAH, 0.3, 50)
    scan_t, scan_shot, catat, waktu = [], [], [], []
    shot, lalu, next_t, daftar, dua_aktif, last_dua_t = 0, None, -1.0, [], False, -9.0

    for i, gambar in enumerate(pembaca(masuk, (filt, aw, ah), True)):
        _prog(i)
        t_now = i / s_fps
        kecil = cv2.cvtColor(cv2.resize(gambar, (64, 36), interpolation=cv2.INTER_LINEAR), cv2.COLOR_BGR2GRAY).astype(np.float32)
        ganti = lalu is not None and np.mean(np.abs(kecil - lalu)) > GANTI_KAMERA
        lalu = kecil
        if ganti:
            shot += 1; daftar = []; dua_aktif = False; next_t = -1.0
        scan_t.append(t_now); scan_shot.append(shot)
        if not ganti and t_now < next_t - 1e-6:
            continue
        gd = gambar if (dw, dh) == (aw, ah) else cv2.resize(gambar, (dw, dh), interpolation=cv2.INTER_AREA)
        _, hasil = detektor.detect(gd)
        deteksi = [] if hasil is None else [r[:14].copy() * skala_det for r in hasil]
        daftar = cocokkan(daftar, deteksi, t_now)
        tampak = [w for w in daftar if w.hilang == 0]
        butuh_mulut = len(tampak) >= 2 and (max((w.kotak[0] + w.kotak[2]) * k_src for w in tampak) - min(w.kotak[0] * k_src for w in tampak) > 0.90 * cw0)
        if butuh_mulut:
            if not dua_aktif:
                for w in daftar:
                    w.mulut = w.gerak = None
                dua_aktif = True
            last_dua_t = t_now
            abu = cv2.cvtColor(gambar, cv2.COLOR_BGR2GRAY)
            for w in tampak:
                w.ukur(abu)
        else:
            if dua_aktif and t_now - last_dua_t > 1.0:
                dua_aktif = False
            for w in tampak:
                w.mulut = w.gerak = None
        next_t = t_now + 1.0 / (FPS_DUA if dua_aktif else FPS_SATU)
        catat.append((shot, {w.id: (w.kotak * k_src, w.gerak) for w in tampak}))
        waktu.append(t_now)
    return scan_t, scan_shot, catat, waktu


def rata_waktu(gerak, waktu, f, jari_dt, awal, akhir, minimal):
    t0 = waktu[f]
    nilai = []
    for j in range(f, awal - 1, -1):
        if t0 - waktu[j] > jari_dt:
            break
        if j in gerak:
            nilai.append(gerak[j])
    for j in range(f + 1, akhir):
        if waktu[j] - t0 > jari_dt:
            break
        if j in gerak:
            nilai.append(gerak[j])
    return float(np.mean(nilai)) if len(nilai) >= minimal else 0.0


def tentukan(catat, bicara, waktu):
    n = len(catat)
    hasil = [[None, False, {}] for _ in range(n)]
    suara, j_lo = [], 0
    for f in range(n):
        tf = waktu[f]
        while j_lo < n and waktu[j_lo] < tf - 0.3:
            j_lo += 1
        ok = False
        for j in range(j_lo, n):
            if waktu[j] > tf + 0.3:
                break
            if bicara[j]:
                ok = True; break
        suara.append(ok)

    awal = 0
    while awal < n:
        akhir = awal
        while akhir < n and catat[akhir][0] == catat[awal][0]:
            akhir += 1
        gerak = {}
        for f in range(awal, akhir):
            for i, (_, g) in catat[f][1].items():
                if g is not None:
                    gerak.setdefault(i, {})[f] = g
        calon = {}
        for f in range(awal, akhir):
            skor = {i: rata_waktu(gerak.get(i, {}), waktu, f, JENDELA, awal, akhir, 3) for i in catat[f][1]}
            hasil[f][2] = skor
            if len(skor) >= 2 and suara[f]:
                urut = sorted(skor, key=skor.get, reverse=True)
                if skor[urut[0]] >= MIN_GERAK and skor[urut[0]] >= BEDA * skor[urut[1]]:
                    calon[f] = urut[0]
        giliran = []
        for f, i in sorted(calon.items()):
            if giliran and giliran[-1][0] == i and waktu[f] - waktu[giliran[-1][2]] <= SAMBUNG:
                giliran[-1][2] = f
            else:
                giliran.append([i, f, f])
        giliran = [g for g in giliran if waktu[g[2]] - waktu[g[1]] >= PENDEK - 0.08]
        k = 1
        while k < len(giliran) - 1:
            if giliran[k - 1][0] == giliran[k + 1][0] and waktu[giliran[k][2]] - waktu[giliran[k][1]] < SELA:
                giliran[k - 1:k + 2] = [[giliran[k - 1][0], giliran[k - 1][1], giliran[k + 1][2]]]
            else:
                k += 1
        rapi = []
        for g in giliran:
            if rapi and rapi[-1][0] == g[0]:
                rapi[-1][2] = g[2]
            else:
                rapi.append(g)
        mulai = []
        for k, (i, a, _) in enumerate(rapi):
            batas = awal
            if k > 0:
                bt = waktu[mulai[-1]] + PENDEK
                batas = mulai[-1]
                while batas < a and waktu[batas] < bt:
                    batas += 1
            lawan = None if k == 0 else rapi[k - 1][0]
            m = a
            while m - 1 >= batas and waktu[a] - waktu[m - 1] <= 1.0:
                sendiri = rata_waktu(gerak.get(i, {}), waktu, m - 1, 0.15, awal, akhir, 2)
                dia = rata_waktu(gerak.get(lawan, {}), waktu, m - 1, 0.15, awal, akhir, 2)
                if sendiri < MIN_GERAK or sendiri <= dia:
                    break
                m -= 1
            mt = waktu[m] - MAJU
            while m > batas and waktu[m - 1] >= mt:
                m -= 1
            if k == 0 and waktu[m] - waktu[awal] <= 1.5:
                m = awal
            mulai.append(m)
        for k, (i, a, z) in enumerate(rapi):
            sampai = mulai[k + 1] if k + 1 < len(rapi) else akhir
            tz = waktu[z] + 0.5
            for f in range(mulai[k], sampai):
                hasil[f][0], hasil[f][1] = i, waktu[f] <= tz
        f = awal
        while f < akhir:
            if len(catat[f][1]) != 1:
                f += 1; continue
            i, z = next(iter(catat[f][1])), f
            while z < akhir and list(catat[z][1]) == [i]:
                z += 1
            if (waktu[z - 1] - waktu[f] >= 0.5) or (z - f == akhir - awal):
                for j in range(f, z):
                    hasil[j][0], hasil[j][1] = i, True
            f = z
        awal = akhir
    return hasil


def jalur(catat, pilihan, waktu, cw0, ch0, W, H):
    n = len(catat)
    target, siapa = [None] * n, [None] * n
    terakhir = shot_lalu = None
    terakhir_t = -9.0
    for k, (shot_k, wajah) in enumerate(catat):
        aktif, yakin, skor = pilihan[k]
        tk = waktu[k]
        if shot_k != shot_lalu:
            terakhir, shot_lalu, terakhir_t = None, shot_k, -9.0
        if not wajah:
            continue
        kotak = [w[0] for w in wajah.values()]
        kiri, kanan = min(b[0] for b in kotak), max(b[0] + b[2] for b in kotak)
        atas, bawah = min(b[1] for b in kotak), max(b[1] + b[3] for b in kotak)
        pilih = None
        if aktif in wajah and yakin:
            pilih = aktif
        elif terakhir is not None and terakhir not in wajah and tk - terakhir_t < 0.6:
            continue
        elif kanan - kiri <= 0.92 * cw0:
            fh = float(np.median([b[3] for b in kotak]))
            target[k] = ((kiri + kanan) / 2, (atas + bawah) / 2 - fh * 0.04, fh, kanan - kiri)
            if aktif in wajah:
                terakhir, terakhir_t = aktif, tk
            continue
        elif aktif in wajah:
            pilih = aktif
        elif terakhir in wajah:
            pilih = terakhir
        elif len(wajah) == 1:
            pilih = next(iter(wajah))
        else:
            pilih = max(wajah, key=lambda i: (round(skor.get(i, 0.0), 3), wajah[i][0][2] * wajah[i][0][3]))
        b = wajah[pilih][0]
        target[k], siapa[k] = (b[0] + b[2] / 2, b[1] + b[3] * 0.44, float(b[3]), 0.0), pilih
        terakhir, terakhir_t = pilih, tk

    awal = 0
    while awal < n:
        akhir = awal
        while akhir < n and catat[akhir][0] == catat[awal][0]:
            akhir += 1
        k = awal
        while k < akhir:
            if target[k] is not None:
                k += 1; continue
            z = k
            while z < akhir and target[z] is None:
                z += 1
            if ((waktu[z] if z < akhir else waktu[akhir - 1] + 0.1) - waktu[k]) < RAGU_UTUH:
                isi = target[k - 1] if k > awal else (target[z] if z < akhir else None)
                for j in range(k, z):
                    target[j] = isi
            k = z
        awal = akhir

    seg, nomor = [0] * n, 0
    for k in range(1, n):
        a, b = target[k - 1], target[k]
        if catat[k][0] != catat[k - 1][0] or (a is None) != (b is None) or (a is not None and abs(b[0] - a[0]) > LOMPAT * cw0):
            nomor += 1
        seg[k] = nomor

    hasil = [None] * n
    k = 0
    while k < n:
        z = k
        while z < n and seg[z] == seg[k]:
            z += 1
        if target[k] is not None:
            x = np.array([target[j][0] for j in range(k, z)])
            y = float(np.median([target[j][1] for j in range(k, z)]))
            bh_med = float(np.median([target[j][2] for j in range(k, z)]))
            span_med = float(np.median([target[j][3] for j in range(k, z)]))
            if ZOOM_VAL is not None:
                zoom_seg = ZOOM_VAL
            else:
                r_h = bh_med / H
                z_h = 1.0 if r_h >= 0.24 else (ZOOM_MIN if r_h <= 0.12 else ZOOM_MIN + (1.0 - ZOOM_MIN) * ((r_h - 0.12) / 0.12))
                if span_med > 0.0:
                    z_h = max(z_h, min(1.0, (span_med * 1.35) / cw0))
                zoom_seg = min(1.0, max(ZOOM_MIN, z_h))
            cw_s = max(2, min(W, int(round((cw0 * zoom_seg) / 2.0)) * 2))
            ch_s = max(2, min(H, int(round((ch0 * zoom_seg) / 2.0)) * 2))
            if np.percentile(x, 95) - np.percentile(x, 5) < DIAM * cw_s:
                x[:] = np.median(x)
            else:
                zona, kam, ikut = 0.05 * cw_s, float(x[0]), []
                for v in x:
                    kam = v - zona if v - kam > zona else (v + zona if kam - v > zona else kam)
                    ikut.append(kam)
                x = np.array(ikut, float)
                for urut in (range(1, len(x)), range(len(x) - 2, -1, -1)):
                    for j in urut:
                        x[j] = 0.35 * x[j] + 0.65 * x[j - (1 if urut.step > 0 else -1)]
            for j in range(k, z):
                hasil[j] = (float(x[j - k]), y, cw_s, ch_s)
        k = z
    return seg, hasil


def utuh(gambar, cw, ch):
    H, W = gambar.shape[:2]
    x, y = int((W - cw) / 2), int((H - ch) / 2)
    bg = cv2.resize(gambar[y:y + int(ch), x:x + int(cw)], (86, 110), interpolation=cv2.INTER_AREA)
    bg = cv2.GaussianBlur(bg, (0, 0), 4)
    bg = cv2.convertScaleAbs(cv2.resize(bg, (PW, PH), interpolation=cv2.INTER_CUBIC), alpha=0.5)
    s = min(PW / W, PH / H)
    fw, fh = int(round(W * s)), int(round(H * s))
    fx, fy = (PW - fw) // 2, (PH - fh) // 2
    bg[fy:fy + fh, fx:fx + fw] = cv2.resize(gambar, (fw, fh), interpolation=cv2.INTER_AREA)
    return bg


def main():
    global PW, PH
    if len(sys.argv) not in (6, 8):
        sys.exit("Pakai: bidik.py MASUK KELUAR SRT ATAS BAWAH [PW PH]")
    masuk, keluar, srt = sys.argv[1:4]
    pa, pb = int(sys.argv[4]), int(sys.argv[5])
    if len(sys.argv) == 8:
        PW, PH = int(sys.argv[6]) // 2 * 2, int(sys.argv[7]) // 2 * 2
    if not os.path.isfile(MODEL):
        sys.exit(f"Model deteksi wajah tidak ada: {MODEL}")
    if not os.path.isfile(srt):
        sys.exit(f"Subtitle SRT tidak ada: {srt}")

    W0, H0, dur = info_video(masuk)
    R = fps_video(masuk)
    W, H = W0 // 2 * 2, H0 * (100 - pa - pb) // 100 // 2 * 2
    ch0, cw0 = float(H), H * PW / PH
    if cw0 > W:
        cw0, ch0 = float(W), W * PH / PW
    if (ZOOM_VAL is None or ZOOM_VAL >= 0.999) and abs(cw0 - W) < 2 and abs(ch0 - H) < 2:
        print("SKIP"); return

    s_fps = min(R, SCAN_FPS)
    _PROG_TOTAL[0] = max(1.0, dur * s_fps)
    scan_t, scan_shot, catat, waktu = scan(masuk, W, H, W0, H0, pa, s_fps, cw0)
    if not catat:
        sys.exit("Gagal membaca video.")
    rentang = waktu_srt(srt, 0, dur)
    bicara = [any(a <= t <= b for a, b in rentang) for t in waktu] if rentang else [False] * len(waktu)
    pilihan = tentukan(catat, bicara, waktu)
    seg, pos = jalur(catat, pilihan, waktu, cw0, ch0, W, H)

    per_shot = {}
    for k, (s, _) in enumerate(catat):
        per_shot.setdefault(s, []).append(k)
    sampel_t = {s: [waktu[k] for k in df] for s, df in per_shot.items()}
    n_R = max(1, int(round(dur * R)))
    shot_R = [scan_shot[max(0, bisect.bisect_right(scan_t, i / R) - 1)] for i in range(n_R)]
    ada_utuh = any(pos[per_shot[s][max(0, bisect.bisect_right(sampel_t[s], i / R) - 1)]] is None for i, s in enumerate(shot_R))

    if not ada_utuh:
        cw_0 = max(2, min(W, int(round(cw0 / 2.0)) * 2))
        ch_0 = max(2, min(H, int(round(ch0 / 2.0)) * 2))
        cx0, cy0 = (W - cw_0) / 2.0, (H - ch_0) / 2.0
        xs, ys, ws, hs = [], [], [], []
        for i, s in enumerate(shot_R):
            ti, df = i / R, per_shot[s]
            j = max(0, bisect.bisect_right(sampel_t[s], ti) - 1)
            k = df[j]
            x, y, cw_s, ch_s = pos[k]
            if j + 1 < len(df) and seg[df[j + 1]] == seg[k] and ti > waktu[k]:
                k2 = df[j + 1]
                x += (pos[k2][0] - x) * ((ti - waktu[k]) / max(1e-6, waktu[k2] - waktu[k]))
            xs.append(int(round(min(max(0.0, x - cw_s / 2.0), W - cw_s) / 2.0)) * 2)
            ys.append(int(round(min(max(0.0, y - ch_s * BIDIK_Y), H - ch_s) / 2.0)) * 2)
            ws.append(cw_s); hs.append(ch_s)
        if all(w == cw_0 and h == ch_0 for w, h in zip(ws, hs)) and max(abs(x - cx0) for x in xs) <= 0.03 * W and max(abs(y - cy0) for y in ys) <= 0.03 * H:
            print("SKIP"); return
        if CMD_OUT:
            baris_cmd, px, py, pw_c, ph_c = [], xs[0], ys[0], ws[0], hs[0]
            for i, (kx, ky, kw, kh) in enumerate(zip(xs, ys, ws, hs)):
                if i > 0 and (kx != px or ky != py or kw != pw_c or kh != ph_c):
                    if kw != pw_c or kh != ph_c:
                        baris_cmd.append(f"{i / R:.4f} crop@bidik x 0, crop@bidik y 0, crop@bidik w {kw}, crop@bidik h {kh}, crop@bidik x {kx}, crop@bidik y {ky};\n")
                    else:
                        baris_cmd.append(f"{i / R:.4f} crop@bidik x {kx}, crop@bidik y {ky};\n")
                    px, py, pw_c, ph_c = kx, ky, kw, kh
            if baris_cmd:
                open(CMD_OUT, "w").writelines(baris_cmd)
            elif os.path.exists(CMD_OUT):
                os.remove(CMD_OUT)
            print(f"CMD {ws[0]} {hs[0]} {xs[0]} {ys[0]} {R}")
            return

    vf_full = (f"fps={R},crop={W}:{H}:0:{H0 * pa // 100}", W, H) if (pa > 0 or H != H0) else (f"fps={R}", W, H)
    acodec = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_name", "-of", "csv=p=0", masuk], capture_output=True, text=True).stdout.strip().lower()
    a_args = ["-c:a", "copy"] if acodec in ("", "aac", "mp3", "opus", "ac3", "eac3", "alac") else ["-c:a", "aac", "-b:a", "160k"]
    tulis = subprocess.Popen(
        ["ffmpeg", "-nostdin", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{PW}x{PH}",
         "-r", str(R), "-i", "-", "-i", masuk, "-map", "0:v", "-map", "1:a:0?", "-c:v", "libx264",
         "-preset", "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p", *a_args, keluar],
        stdin=subprocess.PIPE,
    )
    _PROCS.append(tulis)
    total = 0
    _FASE[:] = [0, 99, "encode"]
    _PROG_TOTAL[0] = max(1.0, len(shot_R))
    try:
        for i, gambar in enumerate(pembaca(masuk, vf_full)):
            if i >= len(shot_R):
                break
            _prog(i)
            ti = i / R
            daftar = per_shot[shot_R[i]]
            j = max(0, bisect.bisect_right(sampel_t[shot_R[i]], ti) - 1)
            k = daftar[j]
            p = pos[k]
            total += 1
            if p is None:
                hasil = utuh(gambar, cw0, ch0)
            else:
                x, y, cw_s, ch_s = p
                if j + 1 < len(daftar) and seg[daftar[j + 1]] == seg[k] and ti > waktu[k]:
                    k2 = daftar[j + 1]
                    x += (pos[k2][0] - x) * ((ti - waktu[k]) / max(1e-6, waktu[k2] - waktu[k]))
                kiri = min(max(0.0, x - cw_s / 2.0), W - cw_s)
                atas = min(max(0.0, y - ch_s * BIDIK_Y), H - ch_s)
                s = PW / cw_s
                hasil = cv2.warpAffine(gambar, np.float32([[s, 0, -kiri * s], [0, s, -atas * s]]), (PW, PH), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            tulis.stdin.write(hasil.tobytes())
        tulis.stdin.close()
        if tulis.wait() != 0 or total == 0:
            sys.exit("Gagal menulis video.")
    finally:
        if tulis in _PROCS:
            _PROCS.remove(tulis)
        if tulis.poll() is None:
            tulis.kill(); tulis.wait()


if __name__ == "__main__":
    main()
