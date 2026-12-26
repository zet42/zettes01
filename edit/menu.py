#!/usr/bin/env python
import ast, os, re, sys, termios

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(BASE))
from ui import Kotak, _lab, _w, susun_kol


def _baca_tpl():
    akar = os.path.join(BASE, "tpl")
    d = {}
    for fn in sorted(os.listdir(akar)):
        if not fn.endswith(".py") or fn.startswith("_"):
            continue
        p = os.path.join(akar, fn)
        tree = ast.parse(open(p, encoding="utf-8").read(), filename=p)
        for nd in tree.body:
            if isinstance(nd, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "CONFIG" for t in nd.targets):
                cfg = ast.literal_eval(nd.value)
                d[cfg["kirim"]] = cfg
                break
    return d


CFG = _baca_tpl()
if not CFG:
    sys.exit("Tidak ada template di edit/tpl/")
TPL = sorted(CFG, key=str.lower)


class Menu:
    def __init__(self):
        if os.environ.get("AC_AUDIO_ONLY") == "1":
            audio_tpls = [k for k in TPL if CFG[k].get("audio")]
            self.sel = "dokumenter" if "dokumenter" in CFG else (audio_tpls[0] if audio_tpls else TPL[0])
        else:
            self.sel = "glow" if "glow" in CFG else TPL[0]
        self.batal = False
        self.k = Kotak()

    def layout(self, items, lebar):
        for nc in (4, 3, 2, 1):
            ws = [max((len(items[i]) for i in range(c, len(items), nc)), default=1) for c in range(nc)]
            if nc == 4 and lebar >= 78:
                ws = [max(w, 17) for w in ws[:-1]] + [ws[-1]]
            elif nc > 1:
                while 2 + sum(ws) + 3 * (nc - 1) + 1 < lebar and any(w < 17 for w in ws[:-1]):
                    for i in range(nc - 1):
                        if ws[i] < 17 and 2 + sum(ws) + 3 * (nc - 1) + 1 < lebar:
                            ws[i] += 1
            if 2 + sum(ws) + 3 * (nc - 1) < lebar or nc == 1:
                return nc, ws
        return 1, [len(max(items, key=len))]

    def baris(self, selesai=False):
        if selesai and not self.batal:
            return self.ringkas()
        lebar = self.k.cols
        tnames = [CFG[k]["nama"] for k in TPL]
        nc, ws = self.layout(tnames, lebar)
        idx = TPL.index(self.sel)
        sep = f" {_w('36', '•')} "
        out = [self.k.judul_str("Menu Option")]
        for r in range(0, len(tnames), nc):
            parts = []
            row_items = tnames[r:r + nc]
            for c, txt in enumerate(row_items):
                col = _w("1;92", txt) if (r + c == idx and not selesai) else _w("97", txt)
                pad = " " * max(0, ws[c] - len(txt)) if c < len(row_items) - 1 else ""
                parts.append(col + pad)
            out.append(_w("36", "•") + " " + sep.join(parts))
        if not selesai:
            h1, h2 = "↑↓←→ select, Enter confirm", "q cancel"
            out.append(f"{_w('90', h1)}{sep}{_w('90', h2)}" if len(h1) + 3 + len(h2) < lebar else _w("90", h1[:max(10, lebar - 1)]))
        return out

    def ringkas(self):
        c = CFG[self.sel]
        n = os.environ.get("AC_KLIP_N", "")
        ket = f"(valid for {n} clip)" if n.isdigit() else ""
        lang = (os.environ.get("AC_SUB_LANG") or "id").upper()
        cols = susun_kol(self.k.lebar_nilai(), c["nama"], "Ratio " + c["rasio"], lang)
        out = [self.k.judul_str("Option", ket)]
        for idx, b in enumerate(cols):
            out.append((f"{_lab('Template')} " if idx == 0 else " " * 13) + b)
        return out

    def tombol(self, data):
        tnames = [CFG[k]["nama"] for k in TPL]
        nc, _ = self.layout(tnames, self.k.cols)
        N = len(TPL)
        idx = TPL.index(self.sel)
        for t in re.findall(r"\x1b[\[O][0-9;]*[A-Za-z~]|.", data, re.S):
            if len(t) > 1:
                k = t[-1]
                row, col, last = idx // nc, idx % nc, (N - 1) // nc
                if k == "C":
                    idx = (idx + 1) % N
                elif k == "D":
                    idx = (idx - 1) % N
                elif k == "B":
                    idx = idx + nc if idx + nc < N else (N - 1 if row < last else min(N - 1, col))
                elif k == "A":
                    idx = idx - nc if row > 0 else min(N - 1, last * nc + col)
                self.sel = TPL[idx]
            elif t in "\r\n":
                return True
            elif t in "qQ\x03\x04":
                self.batal = True
                return False
        return None


def interaktif(m):
    fd = sys.stdin.fileno()
    lama = termios.tcgetattr(fd)
    tinggi = 0

    def gambar(selesai=False):
        nonlocal tinggi
        isi = m.baris(selesai)
        if tinggi:
            sys.stdout.write(f"\033[{tinggi}A")
        sys.stdout.write("".join("\r\033[K" + b + "\n" for b in isi) + "\033[J")
        sys.stdout.flush()
        tinggi = len(isi)

    try:
        baru = termios.tcgetattr(fd)
        baru[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG)
        baru[6][termios.VMIN], baru[6][termios.VTIME] = 1, 0
        termios.tcsetattr(fd, termios.TCSAFLUSH, baru)
        sys.stdout.write("\033[?25l")
        gambar()
        while True:
            data = os.read(fd, 64)
            hasil = False if not data else m.tombol(data.decode("utf-8", "ignore"))
            if not data:
                m.batal = True
            gambar(hasil is not None)
            if hasil is not None:
                return hasil
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, lama)
        sys.stdout.write("\033[?25h")
        sys.stdout.flush()


def main():
    if len(sys.argv) < 2:
        sys.exit("Pakai: menu.py FILE_HASIL")
    m = Menu()
    if sys.stdin.isatty() and sys.stdout.isatty():
        if not interaktif(m):
            sys.exit(130)
    c = CFG[m.sel]
    with open(sys.argv[1], "w", encoding="utf-8") as f:
        f.write(f"{c['kirim']} {c['ft']} {c['rasio']}\n")


if __name__ == "__main__":
    main()
