#!/usr/bin/env python3
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

PROMPT_MAP = {
    "podcast": ("podcast.txt", "5_juri.txt"),
    "komedi": ("komedi.txt", "5_juri.txt"),
    "motivasi": ("motivasi.txt", "5_juri.txt"),
    "umum": ("clipper.txt", "5_juri.txt"),
}


def mmss(ms):
    s = int(max(0, ms) // 1000)
    return "%02d:%02d" % (s // 60, s % 60)


def parse_json3(d):
    toks = []
    for e in d.get("events", []):
        segs = e.get("segs")
        if not segs:
            continue
        t0 = e.get("tStartMs", 0)
        for i, s in enumerate(segs):
            u = s.get("utf8", "").replace("\n", " ")
            if u.strip():
                toks.append((t0 + s.get("tOffsetMs", 0), u, i == 0))
    toks.sort(key=lambda x: x[0])
    bersih, prev = [], None
    for t, u, a in toks:
        if prev and prev[1].strip() == u.strip() and abs(prev[0] - t) < 60:
            continue
        bersih.append((t, u, a))
        prev = (t, u)

    baris, cur, mulai, akhir = [], "", None, None
    for t, u, awal in bersih:
        if cur and (t - akhir > 900 or len(cur) > 110 or re.search(r"[.?!]\s*$", cur)):
            baris.append((mulai, cur.strip()))
            cur, mulai = "", None
        if not cur:
            mulai = t
            cur = u.lstrip()
        else:
            if awal and not cur.endswith(" ") and not u.startswith(" "):
                cur += " "
            cur += u
        akhir = t
    if cur.strip():
        baris.append((mulai, cur.strip()))
    return [(t, re.sub(r"\s+", " ", x)) for t, x in baris]


def pick_sub(info, lang):
    subs = info.get("subtitles") or {}
    for k in sorted(subs):
        if k == lang or k.startswith(lang + "-"):
            for f in subs[k]:
                if f.get("ext") == "json3" and f.get("url"):
                    return f["url"], "manual"
    auto = info.get("automatic_captions") or {}
    for k in sorted(auto):
        if k.endswith("-orig") and k.split("-", 1)[0] == lang:
            for f in auto[k]:
                if f.get("ext") == "json3" and f.get("url"):
                    return f["url"], "otomatis"
    return None, None


def muat_prompt(kat, url):
    pdir = Path(__file__).resolve().parent / "prompt"
    files = PROMPT_MAP.get(kat)
    if not files:
        sys.exit("Kategori tidak dikenal: " + kat)
    bagian = []
    for i, nm in enumerate(files):
        p = pdir / nm
        if not p.is_file():
            sys.exit(f"File prompt tidak ada: {p}")
        txt = p.read_text(encoding="utf-8")
        if i == 0:
            txt = txt.split("## INPUT")[0].replace('"URL"', f'"{url}"')
        bagian.append(txt.strip())
    return "\n\n".join(bagian)


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit("Pakai: transkrip.py URL [id|en] [podcast|komedi|motivasi|umum]")
    url = a[0]
    b = a[1] if len(a) > 1 else "id"
    kat = a[2] if len(a) > 2 else "umum"

    prompt = muat_prompt(kat, url)
    r = subprocess.run(
        ["yt-dlp", "--no-warnings", "--no-playlist", "--retries", "5", "--socket-timeout", "30",
         "--skip-download", "-J", "--write-comments", "--extractor-args", "youtube:comment_sort=top;max_comments=80,80,0,0", url],
        capture_output=True, text=True,
    )
    if r.returncode != 0 or not r.stdout.strip():
        err = (r.stderr or "").strip().splitlines()
        sys.exit("yt-dlp gagal: " + (err[-1] if err else "output kosong"))
    try:
        info = json.loads(r.stdout)
    except Exception as e:
        sys.exit(f"Data video tidak valid: {e}")

    sub_url, sumber = pick_sub(info, b)
    if not sub_url:
        sys.exit("Tidak ada subtitle YouTube berbahasa " + b + " untuk video ini")
    try:
        with urllib.request.urlopen(sub_url, timeout=20) as resp:
            baris = parse_json3(json.loads(resp.read().decode("utf-8")))
    except Exception as e:
        sys.exit(f"Gagal mengunduh subtitle YouTube: {e}")
    if not baris:
        sys.exit("Subtitle kosong")

    bab = [f"{mmss(c['start_time'] * 1000)} {c['title']}" for c in info.get("chapters") or []]
    panas = sorted([h for h in info.get("heatmap") or [] if h["start_time"] > 0 and h["value"] > 0], key=lambda h: h["value"], reverse=True)[:8]
    puncak = [f"{mmss(h['start_time'] * 1000)}-{mmss(h['end_time'] * 1000)} (nilai {h['value']:.2f})" for h in panas]
    kom = [k for k in info.get("comments") or [] if re.search(r"\b(?:\d+:)?\d{1,2}:\d{2}\b", k.get("text") or "")]
    kom.sort(key=lambda k: k.get("like_count") or 0, reverse=True)
    kom = [f"({k.get('like_count') or 0} like) {' '.join(k['text'].split())[:200]}" for k in kom[:15]]

    kosong = ["tidak ada data"]
    hasil = [
        prompt, "", "## INPUT", f"URL: {url}",
        f"JUDUL VIDEO: {info.get('title', '')}",
        f"CHANNEL: {info.get('channel', '')}",
        f"DURASI: {mmss((info.get('duration') or 0) * 1000)}",
        f"SUBTITLE: {b} ({sumber})", "",
        "CHAPTER:", *(bab or kosong), "",
        "PUNCAK MOST REPLAYED (urut dari tertinggi):", *(puncak or kosong), "",
        "KOMENTAR BERTIMESTAMP (urut like terbanyak):", *(kom or kosong), "",
        "TRANSKRIP:", *[f"{mmss(t)} {x}" for t, x in baris], "",
    ]
    folder = Path.home() / "storage/shared/sc/file-editing/transkrip"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{kat}_{info.get('id') or 'video'}.txt"
    out.write_text("\n".join(hasil), encoding="utf-8")
    judul_ok = " ".join((info.get("title") or "-").split()) or "-"
    print(out, judul_ok, mmss((info.get("duration") or 0) * 1000), len(baris), len(puncak), len(kom), sep="\n")


if __name__ == "__main__":
    main()
