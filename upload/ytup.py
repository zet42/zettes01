#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ui import Kotak, _batal, _kt_waktu, _pot, _w, muat, nf

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".ytup")
LOG = os.path.join(D, "log.json")
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
AKUN_LIST = ("nggakbosenin", "punchlinecutHQ")
AKUN_MAP = {
    "nggakbosenin": ("NB.token.json", "NB.client.json"),
    "punchlinecutHQ": ("PLHQ.token.json", "PLHQ.secret.json"),
}
BAHAN = "~/storage/shared/Movies/shorts"
KUOTA_HARIAN = 6
JADWAL = ["now", "schedule"]
PRIVS = ["public", "unlisted", "private"]
WIB = timezone(timedelta(hours=int(os.environ.get("YTUP_UTC", "7"))))
BULAN_ID = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
SLOT_BIASA = [(12, 0), (18, 30), (21, 0)]
SLOT_BONUS = (23, 0)
MARGIN_MENIT = 10


class KuotaHabis(Exception):
    pass


def pesan(s):
    print(s, flush=True)


def _cek_akun(akun):
    if akun not in AKUN_MAP:
        pesan(f"Akun tidak dikenal: {akun}")
        sys.exit(1)
    tok_nm, sec_nm = AKUN_MAP[akun]
    return os.path.join(D, tok_nm), os.path.join(D, sec_nm), sec_nm


def kredensial_diam(akun="nggakbosenin"):
    token_p, _, _ = _cek_akun(akun)
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    cred = None
    if os.path.exists(token_p):
        try:
            cred = Credentials.from_authorized_user_file(token_p, SCOPES)
        except Exception:
            cred = None
    if cred and cred.expired and cred.refresh_token:
        try:
            cred.refresh(Request())
        except Exception:
            cred = None
    return cred if (cred and cred.valid) else None


def login_browser(akun="nggakbosenin", buat=False):
    token_p, secret_p, sec_nm = _cek_akun(akun)
    if not os.path.exists(secret_p):
        pesan(f"{sec_nm} tidak ada di {D}")
        sys.exit(1)
    if not buat:
        if not os.path.exists(token_p):
            pesan(_w("1;33", f"Belum login ({akun})") + _w("90", f" (pilih channel {akun} di halaman Google)"))
        else:
            pesan(_w("1;33", f"Token kedaluwarsa ({akun})") + _w("90", " (normal, tiap 7 hari selama app berstatus Testing)"))
    pesan("Buka link di bawah di browser HP, lalu Allow (sekitar 1 menit).")
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(secret_p, SCOPES)
    cred = flow.run_local_server(
        port=8080, open_browser=False,
        authorization_prompt_message=_w("1;36", "LINK") + "\n{url}\n\nMenunggu persetujuan...",
    )
    os.makedirs(D, exist_ok=True)
    with open(token_p, "w") as f:
        f.write(cred.to_json())
    os.chmod(token_p, 0o600)
    if not buat:
        pesan(_w("32", "✓") + " Login tersimpan. " + _w("90", "Lanjut upload."))
    return cred


def load_log():
    try:
        return json.load(open(LOG, encoding="utf-8"))
    except Exception:
        return {}


def save_log(d):
    os.makedirs(D, exist_ok=True)
    with open(LOG, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


def kunci(path):
    return hashlib.sha1(f"{os.path.basename(path)}|{os.stat(path).st_size}".encode()).hexdigest()[:16]


def jadwal_terpakai(log, akun):
    hasil = []
    for v in log.values():
        if v.get("akun") != akun or not v.get("tayang"):
            continue
        try:
            hasil.append(datetime.strptime(v["tayang"], "%Y-%m-%dT%H:%M:%S.000Z").replace(tzinfo=timezone.utc))
        except ValueError:
            pass
    return hasil


def daftar_bahan(log, folder):
    hasil, sudah = [], 0
    for nm in os.listdir(folder):
        low, p = nm.lower(), os.path.join(folder, nm)
        if not low.endswith(".mp4") or low.endswith((".tmp.mp4", ".mentah.mp4")) or not os.path.isfile(p):
            continue
        base = os.path.splitext(p)[0]
        if os.path.isfile(base + ".srt") or os.path.isfile(base + ".SRT"):
            continue
        if kunci(p) in log:
            sudah += 1
            continue
        hasil.append(p)
    hasil.sort(key=os.path.getmtime, reverse=True)
    return hasil, sudah


def slot_primetime(n, terpakai=()):
    sekarang = datetime.now(WIB)
    utc = timezone.utc
    pakai = {t.astimezone(utc) for t in terpakai}
    batas = sekarang + timedelta(minutes=MARGIN_MENIT)
    hasil = []
    hari = sekarang.date()
    for _ in range(366):
        if len(hasil) >= n:
            break
        biasa = [datetime(hari.year, hari.month, hari.day, h, m, tzinfo=WIB) for h, m in SLOT_BIASA]
        for s in biasa:
            if len(hasil) < n and s > batas and s.astimezone(utc) not in pakai:
                hasil.append(s); pakai.add(s.astimezone(utc))
        if len(hasil) < n and all(s.astimezone(utc) in pakai for s in biasa):
            b = datetime(hari.year, hari.month, hari.day, *SLOT_BONUS, tzinfo=WIB)
            if b > batas and b.astimezone(utc) not in pakai:
                hasil.append(b); pakai.add(b.astimezone(utc))
        hari += timedelta(days=1)
    return hasil


def judul_dari(path):
    t = os.path.splitext(os.path.basename(path))[0]
    t = re.sub(r"_?\d+(-\d+)*_to_\d+(-\d+)*", "", t)
    return re.sub(r"[_]+", " ", t).strip() or "Short"


def _baca_txt_klip(f):
    try:
        raw = open(os.path.splitext(f)[0] + ".txt", encoding="utf-8").read()
    except OSError:
        return "", ""
    if "\n---DETAIL---\n" in raw or raw.startswith("---DETAIL---\n"):
        head, _, tail = raw.partition("---DETAIL---\n")
        return " ".join(head.split()), tail.strip()
    return " ".join(raw.split()), ""


def hook_dari(f):
    return _baca_txt_klip(f)[0]


def detail_dari(f):
    return _baca_txt_klip(f)[1]


def gabung_tag(tambah=""):
    hasil, seen = [], set()
    for k in tambah.split():
        k = k if k.startswith("#") else "#" + k
        if k.lower() not in seen:
            seen.add(k.lower())
            hasil.append(k)
    return " ".join(hasil[:15])


def upload(yt, m):
    from googleapiclient.http import MediaFileUpload
    from googleapiclient.errors import HttpError
    judul = m["judul"][:100].rstrip()
    tags = gabung_tag(m["tag"])
    bagian = [x for x in (m.get("caption", ""), m.get("detail", "")) if x]
    if bagian:
        body_txt = "\n\n".join(bagian)
        maks_body = max(0, 4950 - len(tags) - 2)
        if len(body_txt) > maks_body:
            body_txt = body_txt[:max(0, maks_body - 3)].rstrip() + "..."
        desc = body_txt + ("\n\n" + tags if tags else "")
    else:
        desc = tags
    status = {"privacyStatus": m["privasi"], "selfDeclaredMadeForKids": False}
    tayang = ""
    if m.get("dt"):
        t = m["dt"]
        if t <= datetime.now(timezone.utc) + timedelta(minutes=1):
            raise ValueError("Slot jadwal sudah lewat")
        iso = t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        status["privacyStatus"] = "private"
        status["publishAt"] = iso
        tayang = f"{t.day:02d} {BULAN_ID[t.month - 1]} {t:%H:%M}"
        m["_iso"], m["_t"] = iso, t
    body = {"snippet": {"title": judul, "description": desc, "categoryId": m["kategori"]}, "status": status}
    media = MediaFileUpload(m["file"], chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp, t0, gagal, MAKS = None, time.time(), 0, 6
    try:
        import httplib2
        _NET = (OSError, httplib2.HttpLib2Error)
    except ImportError:
        _NET = (OSError,)
    while resp is None:
        try:
            _, resp = req.next_chunk(num_retries=5)
            gagal = 0
        except HttpError as e:
            if e.resp.status == 403 and b"quota" in e.content.lower():
                raise KuotaHabis()
            if e.resp.status >= 500 and gagal < MAKS:
                gagal += 1
                time.sleep(min(5 * 2 ** (gagal - 1), 60))
                continue
            raise
        except _NET:
            if gagal >= MAKS:
                raise
            gagal += 1
            time.sleep(min(5 * 2 ** (gagal - 1), 60))
    thumb_st = ""
    thumb_p = m.get("thumb") or ""
    if thumb_p and os.path.isfile(thumb_p):
        try:
            t_media = MediaFileUpload(thumb_p, mimetype="image/jpeg")
            yt.thumbnails().set(videoId=resp["id"], media_body=t_media).execute(num_retries=3)
            thumb_st = "ok"
        except Exception as e:
            thumb_st = f"err:{_sebab(e)}"
    m["_thumb"] = thumb_st
    return resp["id"], judul, status["privacyStatus"], tayang, int(time.time() - t0)


def cek_pilihan(v, n):
    hasil = []
    for tok in re.split(r"[\s,]+", v.strip()):
        if not tok:
            continue
        m = re.fullmatch(r"(\d+)-(\d+)", tok)
        if m:
            x, y = int(m.group(1)), int(m.group(2))
            urut = range(x, y + 1) if x <= y else range(x, y - 1, -1)
        elif tok.isdigit():
            urut = [int(tok)]
        else:
            return False, "Ketik nomor, misalnya 1 3 4 atau 1-4"
        for x in urut:
            if not 1 <= x <= n:
                return False, f"Nomor {x} tidak ada (1-{n})"
            if x not in hasil:
                hasil.append(x)
    return (True, " ".join(map(str, hasil))) if hasil else (False, "Pilih minimal satu nomor")


def tabel_slot(k, slot):
    grup = []
    for d in slot:
        d = d.astimezone(WIB)
        tg = f"{d.day:02d} {BULAN_ID[d.month - 1]}"
        if grup and grup[-1][0] == tg:
            grup[-1][1].append(f"{d:%H:%M}")
        else:
            grup.append((tg, [f"{d:%H:%M}"]))
    bag = [f"{tg} {' '.join(j)}" for tg, j in grup]
    maks, baris = max(20, k.lebar_nilai()), ""
    for item in bag:
        calon = f"{baris} • {item}" if baris else item
        if len(calon) <= maks:
            baris = calon
        else:
            k.baris(" " * 13 + _w("90", baris))
            baris = item
    if baris:
        k.baris(" " * 13 + _w("90", baris))


def form_mass(k, files, a, log, akun):
    n, rc = len(files), []
    for i, f in enumerate(files):
        k.kv(f"File {i + 1}" if n > 1 else "File", nf(os.path.basename(f), k.lebar_nilai()))
        judul = k.tanya("Title", judul_dari(f), abu=False) or judul_dari(f)
        cap = k.tanya("Caption", hook_dari(f) or judul, kosong="(empty)", abu=False)
        det = detail_dari(f)
        if det:
            k.kv("Detail", _w("90", f"auto ({len(det.splitlines())} lines)"))
        thumb = os.path.splitext(f)[0] + ".jpg"
        has_thumb = os.path.isfile(thumb) and 0 < os.path.getsize(thumb) <= 5 * 1024 * 1024
        if has_thumb:
            k.kv("Thumb", _w("90", "auto (.jpg)"))
        rc.append({"file": f, "judul": judul, "caption": cap, "detail": det, "thumb": thumb if has_thumb else "", "tag": "", "privasi": a.privacy, "kategori": a.kategori})
    tag = k.tanya("Hashtag", "", kosong="(none)", cek=lambda v: (True, gabung_tag(v)), abu=False)
    for m in rc:
        m["tag"] = tag
    if JADWAL[k.pilih("Schedule", JADWAL, 1)] == "schedule":
        slot = slot_primetime(n, jadwal_terpakai(log, akun))
        if len(slot) < n:
            raise ValueError("Slot jadwal tidak cukup")
        tabel_slot(k, slot)
        for m, sl in zip(rc, slot):
            m["dt"] = sl
    return rc


def _sebab(e):
    st = getattr(getattr(e, "resp", None), "status", None)
    if st:
        try:
            msg = json.loads(e.content.decode("utf-8", "ignore"))["error"]["message"]
        except Exception:
            msg = " ".join(e.content.decode("utf-8", "ignore").split()) if isinstance(getattr(e, "content", None), bytes) else ""
        return f"HTTP {st}: {msg}".strip(": ")
    return " ".join(str(e).split()) or type(e).__name__


def cmd_mass(a):
    if not sys.stdin.isatty():
        pesan("Upload perlu terminal interaktif.")
        sys.exit(1)
    folder = os.path.expanduser(a.dir or os.environ.get("YTUP_BAHAN", BAHAN))
    if not os.path.isdir(folder):
        pesan(f"Folder tidak ada: {folder}")
        sys.exit(1)
    log = load_log()
    cand, sudah = daftar_bahan(log, folder)
    if not cand:
        pesan("Tidak ada video baru di shorts" + (f" ({sudah} sudah diunggah)" if sudah else "") + ".")
        return

    k = Kotak()
    try:
        k.judul("Upload")
        awal_i = AKUN_LIST.index(a.akun) if getattr(a, "akun", None) in AKUN_LIST else 0
        akun = AKUN_LIST[k.pilih("Account", AKUN_LIST, awal_i)]
        for i, p in enumerate(cand, 1):
            k.baris(f"{str(i) + '.':<4}" + nf(os.path.basename(p), k.cw - 4))
        if sudah:
            k.baris(" " * 13 + _w("90", f"({sudah} video yang sudah diunggah disembunyikan)"))
        pil = k.tanya("Select", "", petunjuk="(1 3 4 or 1-4)", cek=lambda v: cek_pilihan(v, len(cand)), abu=False)
        files = [cand[int(x) - 1] for x in pil.split()]
        if len(files) > KUOTA_HARIAN:
            k.baris(_w("1;33", f"Kuota upload YouTube sekitar {KUOTA_HARIAN} video per hari; sisanya bisa gagal."))
        rc = form_mass(k, files, a, log, akun)

        hasil, total_dt = [], 0
        wl, wu = shutil.which("termux-wake-lock"), shutil.which("termux-wake-unlock")
        if wl:
            subprocess.run([wl], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            def _siapkan():
                from googleapiclient.discovery import build
                cred = kredensial_diam(akun)
                return build("youtube", "v3", credentials=cred, cache_discovery=False) if cred else None

            yt = muat(k, _siapkan, "Connect")
            if k.tty:
                print("\r\033[K", end="")
            if yt is None:
                from googleapiclient.discovery import build
                yt = build("youtube", "v3", credentials=login_browser(akun), cache_discovery=False)

            for i, m in enumerate(rc):
                lab = f"Upload {i + 1}" if len(rc) > 1 else "Upload"
                try:
                    vid, judul, priv, tayang, dt = muat(k, lambda: upload(yt, m), f"Upload {i + 1}/{len(rc)}" if len(rc) > 1 else "Upload")
                except KuotaHabis:
                    if k.tty:
                        print("\r\033[K", end="")
                    k.kv(lab, _w("31", "daily quota exceeded"))
                    hasil.append((m, None, "kuota habis"))
                    hasil += [(x, None, "dilewati (kuota habis)") for x in rc[i + 1:]]
                    break
                except KeyboardInterrupt:
                    _batal()
                except Exception as e:
                    if k.tty:
                        print("\r\033[K", end="")
                    sebab = _pot(_sebab(e), k.lebar_nilai() - 2)
                    k.kv(lab, _w("31", "failed"))
                    k.baris(" " * 13 + _w("31", sebab))
                    hasil.append((m, None, sebab))
                    continue
                if k.tty:
                    print("\r\033[K", end="")
                t = m.get("_t")
                ket = f"{t.day:02d} {BULAN_ID[t.month - 1]} {t:%H:%M}" if t else "now"
                cols = [lab, _w("32", _kt_waktu(dt)), _w("90", ket), _w("90", f"youtu.be/{vid}")]
                if m.get("_thumb") == "ok":
                    cols.append(_w("32", "thumb ok"))
                elif str(m.get("_thumb", "")).startswith("err:"):
                    cols.append(_w("33", "thumb failed"))
                k.kol(*cols)
                if str(m.get("_thumb", "")).startswith("err:"):
                    k.baris(" " * 13 + _w("33", _pot(m["_thumb"][4:], k.lebar_nilai() - 2)))
                total_dt += dt
                log[kunci(m["file"])] = {
                    "id": vid, "file": os.path.basename(m["file"]), "judul": judul,
                    "privasi": priv, "waktu": datetime.now(WIB).strftime("%Y-%m-%d %H:%M"),
                    "tayang": m.get("_iso", ""), "akun": akun,
                }
                save_log(log)
                hasil.append((m, vid, tayang))
        finally:
            if wu:
                subprocess.run([wu], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        ok = sum(1 for _, v, _ in hasil if v)
        lewat = sum(1 for _, v, ket in hasil if not v and ket.startswith("dilewati"))
        gagal = len(hasil) - ok - lewat
        bag = [_w("32" if ok else "90", f"{ok} uploaded")]
        if gagal:
            bag.append(_w("31", f"{gagal} failed"))
        if lewat:
            bag.append(_w("33", f"{lewat} skipped"))
        bag.append(_w("32", _kt_waktu(total_dt)))
        k.kol("Result", *bag)
        if ok < len(hasil):
            sys.exit(1)
    except ValueError as e:
        print(); pesan(_w("31", str(e))); sys.exit(1)
    except SystemExit:
        raise
    except KeyboardInterrupt:
        _batal()


def main():
    p = argparse.ArgumentParser(description="Upload YouTube Shorts dari Termux")
    s = p.add_subparsers(dest="cmd", required=True)
    lg = s.add_parser("login")
    lg.add_argument("--akun", default=AKUN_LIST[0], choices=AKUN_LIST)
    ms = s.add_parser("mass")
    ms.add_argument("--akun", default=AKUN_LIST[0], choices=AKUN_LIST)
    ms.add_argument("--dir")
    ms.add_argument("-p", "--privacy", default="public", choices=PRIVS, help=argparse.SUPPRESS)
    ms.add_argument("--kategori", default="22", help=argparse.SUPPRESS)
    s.add_parser("log")
    a = p.parse_args()
    try:
        if a.cmd == "mass":
            cmd_mass(a)
        elif a.cmd == "login":
            login_browser(a.akun, buat=True)
            pesan(f"Login {a.akun} tersimpan.")
        elif a.cmd == "log":
            for v in load_log().values():
                print(f"{v['waktu']}  {v.get('akun', '-'):14}  {v['privasi']:8}  {v['id']}  {v['judul']}")
    except KeyboardInterrupt:
        _batal()


if __name__ == "__main__":
    main()
