import os, re, shutil, sys, textwrap, threading, time, unicodedata

try:
    import readline
except ImportError:
    readline = None

GNU = bool(readline) and "libedit" not in (readline.__doc__ or "")
ANSI = re.compile(r"\033\[[0-9;]*[A-Za-z]")


def _w(kode, t):
    return f"\033[{kode}m{t}\033[0m" if sys.stdout.isatty() else t


def vis(s):
    return len(ANSI.sub("", s))


def _batal():
    print(("\r\033[K" if sys.stdout.isatty() else "") + _w("1;31", "CANCELLED"), flush=True)
    sys.exit(130)


def _kt_waktu(d):
    return f"{d}s" if d < 60 else f"{d // 60}m{d % 60}s"


def fmt_sz(b):
    if b >= 1024 ** 3:
        return f"{b / 1024**3:.1f} GB"
    if b >= 1024 ** 2:
        return f"{b / 1024**2:.1f} MB"
    if b >= 1024:
        return f"{b / 1024:.0f} KB"
    return f"{b} B"


def _pot(t, n=60):
    t = " ".join(str(t).split())
    return t if len(t) <= n else t[: max(1, n - 1)] + "…"


def _rl(prompt):
    return ANSI.sub(lambda m: "\001" + m.group(0) + "\002", prompt) if readline else prompt


def _lab(label):
    return _w("97", label.ljust(11)) + _w("36", "•")


def susun_kol(maks, *sel):
    lines, baris, akhir = [], "", 0
    for c in filter(None, sel):
        if baris:
            jeda = 17 - akhir if akhir <= 17 else (akhir + 22) // 20 * 20 - 3 - akhir
            calon = baris + " " * jeda + " " + _w("36", "•") + " " + c
            if vis(calon) <= maks:
                baris, akhir = calon, vis(c)
                continue
            lines.append(baris)
        baris, akhir = c, vis(c)
    if baris:
        lines.append(baris)
    return lines


def _baca_hint(label, hint):
    import select, termios
    fd = sys.stdin.fileno()
    lama = termios.tcgetattr(fd)
    baru = termios.tcgetattr(fd)
    baru[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG)
    baru[6][termios.VMIN], baru[6][termios.VTIME] = 1, 0
    lbl = _lab(label) + " "
    sys.stdout.write("\r\033[K" + lbl + _w("90", hint) + f"\r\033[{vis(lbl)}C")
    sys.stdout.flush()
    first = ""
    try:
        termios.tcsetattr(fd, termios.TCSADRAIN, baru)
        while True:
            b = os.read(fd, 1)
            if not b:
                _batal()
            c = b[0]
            if c == 0x1B:
                while select.select([fd], [], [], 0.02)[0]:
                    os.read(fd, 32)
                continue
            if c in (3, 4):
                _batal()
            if c in (10, 13):
                sys.stdout.write("\033[K\n")
                sys.stdout.flush()
                return ""
            if c < 32 or c == 127:
                continue
            if c >= 0x80:
                n_ex = 1 if (c & 0xE0) == 0xC0 else (2 if (c & 0xF0) == 0xE0 else (3 if (c & 0xF8) == 0xF0 else 0))
                first = (b + (os.read(fd, n_ex) if n_ex else b"")).decode("utf-8", "ignore")
            else:
                first = b.decode("ascii")
            if first:
                sys.stdout.write("\r\033[K")
                sys.stdout.flush()
                break
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, lama)
    return _baca(lbl, first)


def _baca(prompt, isi=""):
    if GNU and isi:
        readline.set_startup_hook(lambda: readline.insert_text(isi))
    try:
        return input(_rl(prompt)).strip()
    except (EOFError, KeyboardInterrupt):
        _batal()
    finally:
        if GNU:
            readline.set_startup_hook()


def lebar(t):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in t)


def susun_pilih(label, opsi, i):
    lab = _w("97", label.ljust(11))
    isi = "".join(
        _w("32" if j == i else "90", o if j == len(opsi) - 1 else o.ljust(max(9, len(o) + 1)))
        for j, o in enumerate(opsi)
    )
    return f"{lab}{_w('36', '•')} {isi}"


class Kotak:
    def __init__(s):
        cols = shutil.get_terminal_size((80, 24)).columns
        s.tty = sys.stdout.isatty()
        s.on = s.tty and cols >= 40
        s.cols = cols
        s.cw = cols - 1 if s.on else 60

    def _cetak(s, line, akhir="\n"):
        print(("\r\033[K" + line) if s.on else line, end=akhir, flush=True)

    def baris(s, t="", akhir="\n"):
        s._cetak(t, akhir)

    def judul_str(s, t, ket=""):
        teks = t + (" " + ket if ket else "")
        garis = " " + _w("90", "─" * max(0, s.cols - 1 - len(teks))) if s.on else ""
        return _w("1;36", t) + (_w("90", " " + ket) if ket else "") + garis

    def judul(s, t, ket=""):
        s.baris(s.judul_str(t, ket))

    def kol(s, label, *sel):
        for idx, b in enumerate(susun_kol(s.lebar_nilai(), *sel)):
            if idx == 0 and label:
                s.kv(label, b)
            else:
                s.baris(" " * 13 + b)

    def kv(s, label, val, akhir="\n"):
        s.baris(f"{_lab(label)} {val}", akhir)

    def lebar_nilai(s):
        return s.cw - 13

    def kv_panjang(s, label, teks, kode=""):
        w = (lambda x: _w(kode, x)) if kode else (lambda x: x)
        bag = textwrap.wrap(teks, max(10, s.lebar_nilai()), break_long_words=True, break_on_hyphens=False) or [""]
        s.kv(label, w(bag[0]))
        for x in bag[1:]:
            s.baris(" " * 13 + w(x))

    def pilih(s, label, opsi, awal=0):
        if not (s.tty and sys.stdin.isatty()):
            s.kv(label, opsi[awal])
            return awal
        import termios
        fd = sys.stdin.fileno()
        lama = termios.tcgetattr(fd)
        baru = termios.tcgetattr(fd)
        baru[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG)
        baru[6][termios.VMIN], baru[6][termios.VTIME] = 1, 0
        i = awal

        def gambar(akhir=""):
            sys.stdout.write("\r\033[K" + susun_pilih(label, opsi, i) + akhir)
            sys.stdout.flush()

        try:
            termios.tcsetattr(fd, termios.TCSAFLUSH, baru)
            sys.stdout.write("\033[?25l")
            gambar()
            while True:
                data = os.read(fd, 32).decode("utf-8", "ignore")
                if not data:
                    _batal()
                for t in re.findall(r"\x1b[\[O][0-9;]*[A-Za-z~]|.", data, re.S):
                    if len(t) > 1 and t[-1] in "CD":
                        i = (i + (1 if t[-1] == "C" else -1)) % len(opsi)
                    elif t in "\r\n":
                        gambar("\n")
                        return i
                    elif t in "qQ\x03\x04":
                        _batal()
                gambar()
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, lama)
            sys.stdout.write("\033[?25h")
            sys.stdout.flush()

    def tanya(s, label, awal="", kosong="", petunjuk="", cek=None, abu=True):
        pref, isi, salah_n = GNU, awal, 0
        while True:
            teks = (petunjuk if not isi else "") if pref else (awal or petunjuk)
            hint = _pot(teks, max(8, s.lebar_nilai() - 2)) if teks else ""
            if hint and pref and s.tty and sys.stdin.isatty():
                prompt = f"{_lab(label)} "
                raw = _baca_hint(label, hint)
            else:
                d = _w("90", hint) + " " if hint else ""
                prompt = f"{_lab(label)} {d}"
                raw = _baca(prompt, isi if pref else "")
            if pref:
                v = "" if raw in ("", "-") else raw
                dflt = bool(awal) and raw == awal
            else:
                v = awal if raw == "" else ("" if raw == "-" else raw)
                dflt = raw == ""
            err = None
            if cek:
                ok, h = cek(v)
                if ok:
                    v = h
                else:
                    err, isi = h, raw
            if s.tty:
                cols = shutil.get_terminal_size((80, 24)).columns
                n = max(1, (vis(prompt) + lebar(raw) - 1) // cols + 1)
                print(f"\033[{n + salah_n}A\r\033[J", end="")
            if err:
                if v:
                    s.kv_panjang(label, v, "90" if (dflt and abu) else "")
                    kv_n = len(textwrap.wrap(v, max(10, s.lebar_nilai()), break_long_words=True, break_on_hyphens=False) or [""])
                else:
                    s.kv(label, _w("90", kosong))
                    kv_n = 1
                s.baris(_w("1;31", err))
                cols = shutil.get_terminal_size((80, 24)).columns
                salah_n = kv_n + max(1, (vis(err) - 1) // cols + 1)
                continue
            if v:
                s.kv_panjang(label, v, "90" if (dflt and abu) else "")
            else:
                s.kv(label, _w("90", kosong))
            return v


def muat(k, kerja, nama="Upload"):
    if not k.tty:
        return kerja()
    stop, t0 = threading.Event(), time.time()

    def gambar():
        while not stop.is_set():
            k.kv("Process", f"{nama} {_kt_waktu(int(time.time() - t0))}", akhir="\r")
            stop.wait(0.12)

    th = threading.Thread(target=gambar, daemon=True)
    th.start()
    try:
        return kerja()
    finally:
        stop.set()
        th.join()
        print("\r\033[K", end="", flush=True)


def nf(n, maks=34):
    if len(n) <= maks:
        return n
    sisa = max(4, maks - 3)
    ekor = min(14, sisa // 2)
    return n[: sisa - ekor] + "..." + n[len(n) - ekor :]


def _pilih_cli(out_p, label, opts):
    import termios
    fd = os.open("/dev/tty", os.O_RDONLY)
    old = termios.tcgetattr(fd)
    new = termios.tcgetattr(fd)
    new[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG)
    new[6][termios.VMIN], new[6][termios.VTIME] = 1, 0
    i = 0

    has_det = any("|" in o for o in opts)

    def draw(akhir=""):
        cols = shutil.get_terminal_size((76, 24)).columns
        lab = f"\033[97m{label:<11}\033[0m\033[36m•\033[0m "
        if has_det:
            raw_o = opts[i]
            nm, det = raw_o.split("|", 1) if "|" in raw_o else (raw_o, "")
            if akhir:
                avail = max(0, (cols - 1) - 13 - len(nm) - 3)
                if det and avail >= 6:
                    d_s = det if len(det) <= avail else det[: avail - 1] + "…"
                    items = f"\033[1;32m{nm}\033[0m \033[90m({d_s})\033[0m"
                else:
                    items = f"\033[1;32m{nm}\033[0m"
            else:
                suf = f" ({i+1}/{len(opts)} ←/→)"
                avail = max(0, (cols - 1) - 13 - len(nm) - len(suf) - 3)
                if det and avail >= 6:
                    d_s = det if len(det) <= avail else det[: avail - 1] + "…"
                    items = f"\033[1;32m{nm}\033[0m \033[90m— {d_s}{suf}\033[0m"
                else:
                    items = f"\033[1;32m{nm}\033[0m\033[90m{suf}\033[0m"
        else:
            items = "  ".join((f"\033[1;32m{o}\033[0m" if j == i else f"\033[90m{o}\033[0m") for j, o in enumerate(opts))
            if 13 + len("  ".join(opts)) > cols - 1:
                items = f"\033[1;32m{opts[i]}\033[0m" if akhir else f"\033[1;32m{opts[i]}\033[0m \033[90m({i+1}/{len(opts)} ←/→)\033[0m"
        sys.stdout.write(f"\r\033[K{lab}{items}{akhir}")
        sys.stdout.flush()

    try:
        termios.tcsetattr(fd, termios.TCSAFLUSH, new)
        sys.stdout.write("\033[?25l")
        draw()
        while True:
            raw = os.read(fd, 32).decode("utf-8", "ignore")
            if not raw:
                sys.exit(130)
            for t in re.findall(r"\x1b[\[O][0-9;]*[A-Za-z~]|.", raw, re.S):
                if len(t) > 1:
                    if t[-1] in "CB":
                        i = (i + 1) % len(opts)
                    elif t[-1] in "DA":
                        i = (i - 1) % len(opts)
                elif t in "\r\n":
                    draw("\n")
                    open(out_p, "w", encoding="utf-8").write(str(i))
                    return
                elif t.isdigit() and 1 <= int(t) <= len(opts):
                    i = int(t) - 1
                elif t in "qQ\x03\x04":
                    sys.exit(130)
            draw()
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        os.close(fd)
        sys.stdout.write("\033[?25h")
        sys.stdout.flush()


if __name__ == "__main__" and len(sys.argv) >= 5 and sys.argv[1] == "pilih":
    _pilih_cli(sys.argv[2], sys.argv[3], sys.argv[4:])
