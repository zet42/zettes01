from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json, os, sys, urllib.error, urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
CLIPPER_DIR = os.path.dirname(BASE)
sys.path.insert(0, CLIPPER_DIR)
from ui import Kotak, _batal, _w, muat


def mask(s, head=4, tail=4):
    s = str(s).strip()
    return "***" if len(s) <= head + tail + 2 else f"{s[:head]}...{s[-tail:]}"


def get_json(url, tok=None, headers=None, timeout=12):
    hdr = {"User-Agent": "curl/8.5.0"}
    if tok:
        hdr["Authorization"] = f"Bearer {tok}"
    if headers:
        hdr.update(headers)
    req = urllib.request.Request(url, headers=hdr)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "ignore")
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "ignore")
        try:
            body = json.loads(raw)
        except Exception:
            body = {"message": e.reason}
        return e.code, body
    except Exception as e:
        return 0, {"message": str(e)}


def load_groq_keys():
    if BASE not in sys.path:
        sys.path.insert(0, BASE)
    import groq_srt
    return groq_srt.get_keys()


def check_groq(item):
    idx, key = item
    m = mask(key, 6, 4)
    code, body = get_json("https://api.groq.com/openai/v1/models", key)
    if code == 200:
        return True, (f"Groq {idx}", _w("32", "AKTIF"), m, _w("90", "HTTP 200"))
    if code == 429:
        return False, (f"Groq {idx}", _w("33", "LIMIT"), m, _w("90", "HTTP 429"))
    err = ""
    if isinstance(body, dict):
        e = body.get("error")
        err = e.get("message", "") if isinstance(e, dict) else (body.get("message") or "")
    return False, (f"Groq {idx}", _w("31", "GAGAL"), m, _w("90", (f"HTTP {code}" if code else (err or "error"))[:36]))


def _yt_mod():
    up_dir = os.path.join(CLIPPER_DIR, "upload")
    if up_dir not in sys.path:
        sys.path.insert(0, up_dir)
    import ytup
    return ytup


YT_LABEL = {"nggakbosenin": "YT NB", "punchlinecutHQ": "YT PLHQ"}


def check_yt(akun):
    lbl = YT_LABEL.get(akun, f"YT {akun[:7]}")
    try:
        ytup = _yt_mod()
    except Exception as e:
        return False, (lbl, _w("31", "GAGAL"), _w("90", str(e)[:32]))

    today = datetime.now(ytup.WIB).strftime("%Y-%m-%d")
    log = ytup.load_log()
    used = sum(1 for v in log.values() if v.get("akun") == akun and str(v.get("waktu", "")).startswith(today))
    quota_s = f"{used}/{ytup.KUOTA_HARIAN} today"
    tok_nm, _ = ytup.AKUN_MAP[akun]
    tok_p = os.path.join(ytup.D, tok_nm)
    if not os.path.isfile(tok_p):
        return False, (lbl, _w("90", "KOSONG"), quota_s, _w("90", "belum login"))
    try:
        cred = ytup.kredensial_diam(akun)
    except Exception as e:
        return False, (lbl, _w("31", "GAGAL"), quota_s, _w("90", str(e)[:32]))
    if cred:
        return True, (lbl, _w("32", "AKTIF"), quota_s, _w("90", "OAuth OK"))
    return False, (lbl, _w("33", "EXPIRED"), quota_s, _w("90", "perlu login"))


def main():
    k = Kotak()
    k.judul("Status")
    groq_keys = load_groq_keys()
    try:
        yt_accts = list(_yt_mod().AKUN_LIST)
    except Exception:
        yt_accts = []

    def run():
        with ThreadPoolExecutor(max_workers=8) as ex:
            fg = [ex.submit(check_groq, item) for item in enumerate(groq_keys, 1)]
            fy = [ex.submit(check_yt, a) for a in yt_accts]
            return [f.result() for f in fg], [f.result() for f in fy]

    try:
        groq_res, yt_res = muat(k, run, "Checking")
    except KeyboardInterrupt:
        _batal()

    if not groq_res:
        k.kol("Groq", _w("33", "KOSONG"), _w("90", ".groq_key tidak ada"))
    else:
        for _, cols in groq_res:
            k.kol(*cols)

    if not yt_res:
        k.kol("YouTube", _w("33", "KOSONG"), _w("90", "ytup tidak terbaca"))
    else:
        for _, cols in yt_res:
            k.kol(*cols)

    g_ok = sum(1 for ok, _ in groq_res if ok)
    y_ok = sum(1 for ok, _ in yt_res if ok)
    ok_all = (not groq_res or g_ok == len(groq_res)) and (not yt_res or y_ok == len(yt_res))
    raise SystemExit(0 if (groq_res or yt_res) and ok_all else 1)


if __name__ == "__main__":
    main()
