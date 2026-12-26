#!/data/data/com.termux/files/usr/bin/zsh
n=""
mod=""
for x in "$@"; do
	case "${x:l}" in
		-h|--help) echo "Pakai: ac backup [NN] [cari|unduh|edit|upload]"; exit 0 ;;
		cari|unduh|edit|upload) mod="${x:l}" ;;
		*)
			cand="${x#backup}"
			cand="${cand#cekpoin}"
			cand="${cand#ckpt}"
			case "$cand" in
				''|*[!0-9]*) echo "Pakai: ac backup [NN] [cari|unduh|edit|upload]"; exit 1 ;;
			esac
			n="$cand"
			;;
	esac
done

dest="$HOME/storage/shared/sc/_backup"
ckpt="$HOME/storage/shared/sc/file-backup"
mkdir -p "$dest" "$ckpt" || { echo "Folder backup tidak bisa dibuat (jalankan termux-setup-storage)"; exit 1; }

python - "$HOME" "$n" "$mod" "$dest" "$ckpt" <<'PY'
import ast, datetime, os, re, shutil, sys, zipfile

home, n, mod, dest, ckpt = sys.argv[1:6]
sys.path.insert(0, os.path.join(home, "clipper"))
from ui import Kotak, _batal, _w, fmt_sz, muat

MOD = {"cari": "cari", "unduh": "unduh", "edit": "edit", "upload": "upload"}
k = Kotak()
k.judul("Backup")

if not n:
    maks = 0
    for root in (dest, ckpt, os.path.join(home, "storage/shared/sc/file-cekpoin")):
        if os.path.isdir(root):
            for nm in os.listdir(root):
                m = re.match(r"^(?:backup|cekpoin)(\d+)", nm)
                if m:
                    maks = max(maks, int(m.group(1)))
    n = f"{maks + 1:02d}"
else:
    n = f"{int(n):02d}"

D = os.path.join(dest, "backup" + n)
Z = os.path.join(ckpt, f"backup{n}_kirim.zip")
R = os.path.join(ckpt, f"backup{n}_ringkas.txt")
for p in (D, Z, R):
    if os.path.exists(p):
        k.kv("Error", _w("31", f"backup{n} sudah ada, pakai nomor lain"))
        sys.exit(1)


def kerja():
    def salin(src, dst):
        cnt = 0
        for r, ds, fs in os.walk(src):
            ds[:] = [x for x in ds if x != "__pycache__"]
            t = os.path.join(dst, os.path.relpath(r, src))
            os.makedirs(t, exist_ok=True)
            for f in fs:
                if f.endswith(".pyc"):
                    continue
                shutil.copyfile(os.path.join(r, f), os.path.join(t, f))
                cnt += 1
        return cnt

    jml = salin(os.path.join(home, "clipper"), os.path.join(D, "clipper"))
    shutil.copyfile(os.path.join(home, ".zshrc"), os.path.join(D, ".zshrc")); jml += 1
    size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(D) for f in fs)

    base = os.path.join(D, "clipper")
    only_dir = MOD.get(mod)
    with zipfile.ZipFile(Z, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(D, ".zshrc"), ".zshrc")
        for r, ds, fs in os.walk(base):
            ds[:] = [x for x in ds if not (x == ".ytup" or (r == os.path.join(base, "edit") and x in ("fonts", "facetrack", "sfx")))]
            rel_dir = os.path.relpath(r, base)
            if only_dir and rel_dir != "." and rel_dir.split(os.sep)[0] != only_dir:
                continue
            for f in fs:
                if (rel_dir == "secretkey" and f.startswith(".")) or f in (".groq_key", ".cf_ai", ".gemini_key", ".pixabay_key") or f.lower().endswith((".mp3", ".m4a", ".wav", ".ogg", ".flac")):
                    continue
                if only_dir and rel_dir == "." and f not in ("ac.zsh", "backup.zsh", "ui.py"):
                    continue
                p = os.path.join(r, f)
                z.write(p, "clipper/" + os.path.relpath(p, base))

    def ringkas_simbol(p):
        ext = os.path.splitext(p)[1].lower()
        try:
            txt = open(p, encoding="utf-8", errors="ignore").read()
        except OSError:
            return []
        if ext == ".py":
            try:
                tr = ast.parse(txt)
                out = []
                for nd in tr.body:
                    if isinstance(nd, ast.FunctionDef):
                        out.append(nd.name + "()")
                    elif isinstance(nd, ast.ClassDef):
                        ms = [m.name for m in nd.body if isinstance(m, ast.FunctionDef)]
                        out.append(f"class {nd.name}({','.join(ms)})" if ms else f"class {nd.name}")
                return out
            except SyntaxError:
                return re.findall(r"^(?:def|class)\s+([A-Za-z0-9_]+)", txt, flags=re.M)
        if ext in (".zsh", ".sh"):
            return re.findall(r"^([A-Za-z0-9_]+)\s*\(\)\s*\{", txt, flags=re.M)
        return []

    lines = [
        f"# backup{n}_ringkas ({datetime.datetime.now().strftime('%Y-%m-%d %H:%M')})",
        "",
        "=== .zshrc ===",
        open(os.path.join(D, ".zshrc"), encoding="utf-8").read().strip(),
        "",
    ]
    ac_p = os.path.join(base, "ac.zsh")
    if os.path.isfile(ac_p):
        lines += ["=== clipper/ac.zsh ===", open(ac_p, encoding="utf-8").read().strip(), ""]

    lines.append("=== STRUKTUR & FUNGSI ~/clipper ===")
    for r, ds, fs in sorted(os.walk(base)):
        ds[:] = sorted(x for x in ds if not (x == ".ytup" or (r == os.path.join(base, "edit") and x in ("fonts", "facetrack"))))
        for f in sorted(fs):
            if (os.path.relpath(r, base) == "secretkey" and f.startswith(".")) or f in (".groq_key", ".cf_ai", ".gemini_key", ".pixabay_key"):
                continue
            p = os.path.join(r, f)
            rel = "clipper/" + os.path.relpath(p, base)
            sz = os.path.getsize(p)
            sz_s = f"{sz / 1024:.1f}K" if sz >= 1024 else f"{sz}B"
            sim = ringkas_simbol(p)
            lines.append(f"- {rel} ({sz_s})" + (f" : {', '.join(sim)}" if sim else ""))

    open(R, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    return jml, size, only_dir


try:
    jml, size, only_dir = muat(k, kerja, "Backup")
except KeyboardInterrupt:
    _batal()

k.kol("Backup", f"backup{n}", f"{jml} file", _w("32", fmt_sz(size)))
k.kol("Kirim", os.path.basename(Z), _w("32", fmt_sz(os.path.getsize(Z))), _w("90", only_dir) if only_dir else "")
k.kol("Ringkas", os.path.basename(R), _w("32", fmt_sz(os.path.getsize(R))))
PY
