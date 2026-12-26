import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid

URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
BASE = os.path.dirname(os.path.abspath(__file__))
_CD_PATH = os.path.expanduser("~/.cache/groq_cooldown.json")


def get_keys():
    keys, seen = [], set()
    for part in re.split(r"[\s,]+", os.environ.get("GROQ_API_KEY", "").strip()):
        if part and part not in seen:
            seen.add(part)
            keys.append(part)
    p = os.path.join(BASE, ".groq_key")
    if os.path.isfile(p):
        for ln in open(p, encoding="utf-8", errors="ignore"):
            s = ln.strip()
            if s and not s.startswith("#") and s not in seen:
                seen.add(s)
                keys.append(s)
    return keys


def _key_id(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


def _load_cd():
    now = time.time()
    try:
        raw = json.load(open(_CD_PATH, encoding="utf-8"))
        if isinstance(raw, dict):
            return {str(k): float(v) for k, v in raw.items() if isinstance(v, (int, float)) and v > now}
    except Exception:
        pass
    return {}


def _save_cd(cd):
    try:
        os.makedirs(os.path.dirname(_CD_PATH), exist_ok=True)
        tmp = f"{_CD_PATH}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cd, f)
        os.replace(tmp, _CD_PATH)
    except Exception:
        pass


def _order_keys(keys, cd):
    now = time.time()
    siap, tunggu = [], []
    for idx, k in enumerate(keys):
        until = cd.get(_key_id(k), 0.0)
        (siap.append((idx, k)) if until <= now else tunggu.append((until, idx, k)))
    tunggu.sort(key=lambda x: (x[0], x[1]))
    return siap + [(idx, k) for _, idx, k in tunggu]


def _retry_after(headers):
    try:
        return min(3600.0, max(15.0, float((headers or {}).get("Retry-After", ""))))
    except Exception:
        return 60.0


def stamp(sec):
    ms = int(round(max(0.0, sec) * 1000))
    s, ms = divmod(ms, 1000)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_multipart(fields, files):
    bnd = "----clipgroq" + uuid.uuid4().hex
    parts = [f"--{bnd}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8") for k, v in fields]
    for k, fn, mime, data in files:
        hdr = f"--{bnd}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{fn}\"\r\nContent-Type: {mime}\r\n\r\n".encode("utf-8")
        parts.append(hdr + data + b"\r\n")
    parts.append(f"--{bnd}--\r\n".encode("utf-8"))
    return bnd, b"".join(parts)


def to_words(data):
    out = []
    for w in data.get("words") or []:
        t = " ".join(str(w.get("word") or "").split())
        if not t:
            continue
        s = max(0.0, float(w.get("start") or 0.0))
        e = max(s + 0.03, float(w.get("end") or s + 0.08))
        out.append((s, e, t))
    return out


def write_srt(words, out_path, mode):
    cues = []
    if mode == "word":
        for i, (s, e, t) in enumerate(words):
            if i + 1 < len(words):
                e = min(e, max(s + 0.03, words[i + 1][0]))
            cues.append((s, max(e, s + 0.03), t))
    else:
        groups = []
        for s, e, t in words:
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
        for i, g in enumerate(groups):
            a = g[0][0]
            z = max(g[-1][1], a + 0.25)
            if i + 1 < len(groups):
                z = min(z, max(a + 0.08, groups[i + 1][0][0]))
            cues.append((a, z, " ".join(x[2] for x in g)))
    if not cues:
        return False
    with open(out_path, "w", encoding="utf-8") as f:
        for i, (a, z, txt) in enumerate(cues, 1):
            f.write(f"{i}\n{stamp(a)} --> {stamp(z)}\n{txt}\n\n")
    return True


def groq_chat(model, messages, keys=None, temperature=0.3, max_tokens=8192, timeout=90, json_mode=True, reasoning_effort="low"):
    keys = keys or get_keys()
    if not keys:
        sys.exit("GROQ_API_KEY / .groq_key belum diisi")
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_completion_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    if reasoning_effort and "gpt-oss" in model:
        payload["reasoning_effort"] = reasoning_effort
    body = json.dumps(payload).encode("utf-8")

    cd = _load_cd()
    last_err = ""
    data = None
    for idx, key in _order_keys(keys, cd):
        kid = _key_id(key)
        req = urllib.request.Request(
            GROQ_CHAT_URL,
            data=body,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "User-Agent": "curl/8.5.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if kid in cd:
                del cd[kid]
                _save_cd(cd)
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "ignore")[:300]
            last_err = f"Groq HTTP {e.code} (key {idx + 1}): {msg}"
            if e.code in (401, 403, 429, 500, 502, 503, 504):
                sec = _retry_after(e.headers) if e.code == 429 else (3600.0 if e.code == 401 else 30.0)
                cd[kid] = time.time() + sec
                _save_cd(cd)
                continue
            sys.exit(last_err)
        except Exception as e:
            last_err = f"Groq error (key {idx + 1}): {e}"
            cd[kid] = time.time() + 30.0
            _save_cd(cd)
            continue

    if data is None:
        sys.exit(last_err or "Semua Groq API key gagal")
    try:
        return data["choices"][0]["message"]["content"]
    except Exception as e:
        sys.exit(f"Output Groq tidak valid: {e}")


def main():
    if len(sys.argv) < 4:
        sys.exit("Pakai: groq_srt.py AUDIO_OR_VIDEO OUT_SRT LANG [word|chunk]")
    src, out_srt, lang = sys.argv[1], sys.argv[2], (sys.argv[3] or "id").lower()
    mode = sys.argv[4] if len(sys.argv) > 4 else "word"
    keys = get_keys()
    if not keys:
        sys.exit("GROQ_API_KEY / .groq_key belum diisi")

    with tempfile.TemporaryDirectory() as td:
        mp3 = os.path.join(td, "a.mp3")
        r = subprocess.run(
            ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", src, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", mp3],
            capture_output=True, text=True,
        )
        if r.returncode != 0 or not os.path.isfile(mp3) or os.path.getsize(mp3) < 100:
            sys.exit(r.stderr.strip() or "Gagal ekstrak audio")
        if os.path.getsize(mp3) > 24 * 1024 * 1024:
            sys.exit("Audio melebihi batas 24MB Groq")
        audio_bytes = open(mp3, "rb").read()

    fields = [
        ("model", os.environ.get("GROQ_WHISPER_MODEL", "whisper-large-v3-turbo")),
        ("language", lang.split("-", 1)[0]),
        ("response_format", "verbose_json"),
        ("temperature", "0"),
        ("timestamp_granularities[]", "word"),
    ]
    if lang.startswith("id"):
        fields.append(("prompt", "Transkrip obrolan santai bahasa Indonesia: gua, lu, nggak, gak, udah, gitu, banget, dong, sih, nih, tuh, kayaknya, soalnya, makanya."))

    bnd, body = build_multipart(fields, [("file", "a.mp3", "audio/mpeg", audio_bytes)])
    data, last_err, cd = None, "", _load_cd()
    for idx, key in _order_keys(keys, cd):
        kid = _key_id(key)
        req = urllib.request.Request(
            URL,
            data=body,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": f"multipart/form-data; boundary={bnd}",
                "User-Agent": "curl/8.5.0",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if kid in cd:
                del cd[kid]
                _save_cd(cd)
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "ignore")[:300]
            last_err = f"Groq HTTP {e.code} (key {idx + 1}): {msg}"
            sys.stderr.write(last_err + "\n")
            if e.code in (401, 403, 429, 500, 502, 503, 504):
                sec = _retry_after(e.headers) if e.code == 429 else (3600.0 if e.code == 401 else 30.0)
                cd[kid] = time.time() + sec
                _save_cd(cd)
                continue
            sys.exit(last_err)
        except Exception as e:
            last_err = f"Groq error (key {idx + 1}): {e}"
            sys.stderr.write(last_err + "\n")
            cd[kid] = time.time() + 30.0
            _save_cd(cd)
            continue

    if data is None:
        sys.exit(last_err or "Semua Groq API key gagal")

    words = to_words(data)
    if not words or not write_srt(words, out_srt, mode):
        sys.exit("Groq tidak mengembalikan kata / transkrip kosong")


if __name__ == "__main__":
    main()
