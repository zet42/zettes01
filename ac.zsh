AC_DIR="${${(%):-%x}:A:h}"
PROMPT_EOL_MARK=''

_KT_BUKA=0
_KT_I=0
_KT_ST=""
_KT_SEP=$'\033[36m\u2022\033[0m'
_KP_COL=17

_kt_pad () {
	local L=$1 st=$(( _KP_COL + 3 )) tot
	if (( L <= _KP_COL )); then
		REPLY=$(( _KP_COL - L ))
	else
		tot=$(( ((L + 3 + st - 1) / st) * st ))
		REPLY=$(( tot - 3 - L ))
	fi
}

_kt_garis () {
	local n=$1 c="${2:-─}" s
	(( n > 0 )) || return 0
	printf -v s '%*s' $n ''
	printf '%s' "${s// /$c}"
}

_kt_judul () {
	local t="$1" cols was="$_KT_BUKA" k=$'\033[90m' c=$'\033[36m' b=$'\033[1m' r=$'\033[0m'
	if [ "$_KT_BUKA" != 1 ]; then
		cols=${COLUMNS:-0}; [ "$cols" -gt 0 ] 2>/dev/null || cols=$(tput cols 2>/dev/null || echo 80)
		if [ -t 1 ] && [ -z "$DUMP" ] && [ "$cols" -ge 40 ]; then _KT_I=$cols; else _KT_I=0; fi
		_KT_BUKA=1; _KT_ST=""
	fi
	if [ $_KT_I -gt 0 ]; then
		printf '\r\033[K%s%s%s %s%s%s\n' "$c$b" "$t" "$r" "$k" "$(_kt_garis $(( _KT_I - 1 - ${#t} )))" "$r"
		_KT_ST=P
	else
		[ "$was" = 1 ] && printf '\n'
		printf '%s\n' "$t"
	fi
}

_kt_tutup () {
	[ "$_KT_BUKA" = 1 ] || return 0
	[ "$_KT_ST" = R ] && printf '\n'
	_KT_BUKA=0; _KT_ST=""
}

_kt_waktu () {
	local s=${1:-0}
	if (( s >= 60 )); then printf '%dm%ds' $(( s / 60 )) $(( s % 60 )); else printf '%ds' $s; fi
}

_kt_kol () {
	local out="" c i=0 n=$# pad
	for c in "$@"; do
		i=$(( i + 1 )); out+="$c"
		if (( i < n )); then _kt_pad ${#c}; pad=$REPLY; out+="${(l:$pad:: :)} ${_KT_SEP} "; fi
	done
	REPLY="$out"
}

_cancelled () {
	printf '\r\033[K\033[1;31mCANCELLED\033[0m\n'
	[ "$_KT_BUKA" = 1 ] && _KT_ST=P
	return 0
}

_ac_lab () { REPLY=$'\033[97m'"${(r:11:: :)1}"$'\033[0m'"${_KT_SEP} "; }
_ac_row () { _ac_lab "$1"; printf '\r\033[K%s%s\n' "$REPLY" "$2"; _KT_ST=P; }

_ac_potong () {
	local t="$1" w="${2:-$(( _KT_I > 0 ? _KT_I - 13 : ${COLUMNS:-60} - 13 ))}"
	(( w < 10 )) && w=10
	if (( ${#t} > w )); then REPLY="${t[1,$(( w - 1 ))]}…"; else REPLY="$t"; fi
}

_wl_lock ()   { [ "$AC_WAKE" = 1 ] && return 0; command -v termux-wake-lock >/dev/null 2>&1 && termux-wake-lock 2>/dev/null; return 0; }
_wl_unlock () { [ "$AC_WAKE" = 1 ] && return 0; command -v termux-wake-unlock >/dev/null 2>&1 && termux-wake-unlock 2>/dev/null; return 0; }

_galeri () {
	[ -n "$1" ] && [ -f "$1" ] && command -v termux-media-scan >/dev/null 2>&1 || return 0
	( timeout 20 termux-media-scan "$1" >/dev/null 2>&1 & ) 2>/dev/null
	return 0
}

_detik () {
	local -a b; b=("${(@s.:.)1}")
	local x t=0
	for x in $b; do t=$(( t * 60 + 10#$x )); done
	echo $t
}

_linkvideo () {
	[[ $1 == http* ]] || return 1
	[[ $1 == *youtube.com/@* || $1 == *youtube.com/channel/* || $1 == *youtube.com/c/* || $1 == *youtube.com/user/* || $1 == *youtube.com/playlist* ]] && return 2
	[[ $1 == *tiktok.com/@* && $1 != */video/* && $1 != */photo/* ]] && return 2
	return 0
}

_judulfile () {
	python - "$1" <<'PY'
import sys, unicodedata
s = unicodedata.normalize("NFC", sys.argv[1])
aman = " -_.,'()&!+%#@"
s = "".join(c if c in aman or unicodedata.category(c)[0] in "LN" else " " for c in s)
s = " ".join(s.split()).strip(" .-")
s = s.encode("utf-8")[:180].decode("utf-8", "ignore").strip(" .-")
print(s or "klip")
PY
}

_ac_spawn () {
	python -c 'import os,sys; os.setsid(); os.execvp(sys.argv[1], sys.argv[1:])' "$@"
}

_ac_wait () {
	setopt local_options local_traps
	local pid=$1 label="$2" fn="${3:-}" t0=$SECONDS rc
	trap 'kill -TERM -$pid 2>/dev/null; sleep 0.15; kill -KILL -$pid 2>/dev/null; wait $pid 2>/dev/null; _wl_unlock; printf "\r\033[K"; return 130' INT
	_AC_T0=$t0
	while kill -0 $pid 2>/dev/null; do
		if [ -n "$fn" ]; then
			$fn
			_ac_lab "$label"
			printf '\r\033[K%s%s' "$REPLY" "$REPLY_PROG"
		else
			_ac_lab "$label"
			printf '\r\033[K%s%s' "$REPLY" "$(_kt_waktu $(( SECONDS - t0 )))"
		fi
		_KT_ST=R
		sleep 0.4
	done
	wait $pid 2>/dev/null; rc=$?
	return $rc
}

_ac_pilih () {
	local label="$1"; shift
	local -a opts=("$@")
	REPLY="${opts[1]%%|*}"
	[ -t 0 ] && [ -t 1 ] || { _ac_row "$label" "$REPLY"; return 0; }
	local tmp rc idx
	tmp=$(mktemp) || return 1
	python "$AC_DIR/ui.py" pilih "$tmp" "$label" "$@"
	rc=$?
	idx=$(cat "$tmp" 2>/dev/null)
	rm -f -- "$tmp"
	[ $rc -eq 0 ] || return $rc
	REPLY="${opts[$(( idx + 1 ))]%%|*}"
}

_ac_input () {
	setopt local_options local_traps
	local label="$1" hint="${2:-}" prefill="${3:-0}" c x
	local pl=$'\033[97m'"${(r:11:: :)label}"$'\033[0m'"${_KT_SEP} "
	local pv=$'%{\033[97m%}'"${(r:11:: :)label}"$'%{\033[0m\033[36m%}\u2022%{\033[0m%} '
	trap 'printf "\r\033[K"; return 130' INT
	_AC_ANS=""
	[ -t 0 ] || return 0
	if [ "$prefill" = "1" ]; then
		_AC_ANS="$hint"
		vared -p "$pv" _AC_ANS || { printf '\n'; return 130; }
		return 0
	fi
	printf '%s' "$pl"
	[ -n "$hint" ] && printf '\033[90m%s\033[0m\033[%dD' "$hint" ${#hint}
	while true; do
		read -rsk 1 c || { printf '\033[K\n'; return 130; }
		case "$c" in
			$'\e') while read -rsk 1 -t 0.02 x 2>/dev/null; do [[ $x == [A-Za-z~] ]] && break; done; continue ;;
			$'\177'|$'\b') continue ;;
			$'\003'|$'\004') printf '\033[K\n'; return 130 ;;
			$'\n'|$'\r') printf '\033[K\n'; return 0 ;;
		esac
		break
	done
	_AC_ANS="$c"
	printf '\r\033[K'
	vared -p "$pv" _AC_ANS || { printf '\n'; return 130; }
	return 0
}

_ac_multiline () {
	setopt local_options local_traps
	local stop_blank="${1:-0}" _buf="" _ln="" _rw=0 line
	local -a _lines
	REPLY=""
	trap 'bindkey -D _ackeys 2>/dev/null; return 130' INT
	if [ -t 0 ]; then
		local _in=""
		_ac_ml_enter () {
			if (( PENDING > 0 )); then LBUFFER+=$'\n'; return; fi
			local cur="${LBUFFER##*$'\n'}${RBUFFER%%$'\n'*}" b="$BUFFER"
			if [[ -z ${cur//[[:space:]]/} && -n ${b//[[:space:]]/} ]]; then
				while [[ $b == [[:space:]]* ]]; do b=${b#?}; done
				while [[ $b == *[[:space:]] ]]; do b=${b%?}; done
				BUFFER="$b"; CURSOR=${#BUFFER}
				zle accept-line
			else
				LBUFFER+=$'\n'
			fi
		}
		zle -N _ac_ml_enter
		bindkey -D _ackeys 2>/dev/null
		bindkey -N _ackeys main
		bindkey -M _ackeys '^M' _ac_ml_enter '^J' _ac_ml_enter
		{
			vared -p '' -M _ackeys _in || return 130
		} always {
			bindkey -D _ackeys 2>/dev/null
		}
		_buf="$_in"
	else
		while IFS= read -r line; do
			if [ "$stop_blank" = "1" ] && [ -z "${line//[[:space:]]/}" ]; then
				[ ${#_lines} -gt 0 ] && { [ -t 1 ] && printf '\033[1A\r\033[K'; break; }
				continue
			fi
			_lines+=("$line")
		done
		_buf="${(F)_lines}"
	fi
	if [ -n "$_buf" ] && [ -t 1 ]; then
		for _ln in "${(@ps:\n:)_buf}"; do _rw=$(( _rw + (${#_ln} > 0 ? (${#_ln} - 1) / ${COLUMNS:-80} : 0) + 1 )); done
		printf '\033[%dA\r\033[J' $_rw
	fi
	REPLY="$_buf"
	return 0
}

_ac_clean () {
	setopt local_options local_traps
	trap '_kt_tutup; _cancelled; return 130' INT
	python - "$AC_DIR" <<'PY'
import hashlib, json, os, shutil, sys
ac_dir = sys.argv[1]
sys.path.insert(0, ac_dir)
from ui import Kotak, _w, fmt_sz

home = os.path.expanduser("~")
tmp = os.environ.get("TMPDIR") or "/tmp"
raw_d = os.path.join(home, "storage/shared/sc/file-editing/raw")
tr_d = os.path.join(home, "storage/shared/sc/file-editing/transkrip")
sh_d = os.path.join(home, "storage/shared/Movies/shorts")
log_p = os.path.join(ac_dir, "upload/.ytup/log.json")

def clean_dir(d):
    cnt = sz = 0
    if not os.path.isdir(d): return 0, 0
    for r, _, fs in os.walk(d):
        for f in fs:
            p = os.path.join(r, f)
            try: s = os.path.getsize(p); os.remove(p); sz += s; cnt += 1
            except OSError: pass
    shutil.rmtree(d, ignore_errors=True)
    return cnt, sz

def clean_flat(d):
    cnt = sz = 0
    if not os.path.isdir(d): return 0, 0
    for f in os.listdir(d):
        p = os.path.join(d, f)
        if os.path.isfile(p):
            try: s = os.path.getsize(p); os.remove(p); sz += s; cnt += 1
            except OSError: pass
    return cnt, sz

def clean_file(p):
    if not os.path.isfile(p): return 0, 0
    try: s = os.path.getsize(p); os.remove(p); return 1, s
    except OSError: return 0, 0

c1, s1 = clean_dir(os.path.join(home, ".cache/clipper"))
c1b, s1b = clean_dir(os.path.join(tmp, "editclip"))
c1c, s1c = clean_file(os.path.join(home, ".cache/groq_cooldown.json"))
c_cache, s_cache = c1 + c1b + c1c, s1 + s1b + s1c
c_raw, s_raw = clean_flat(raw_d)
c_tr, s_tr = clean_flat(tr_d)

c_up = s_up = 0
try: log = json.load(open(log_p, encoding="utf-8"))
except Exception: log = {}
if os.path.isdir(sh_d) and log:
    for f in os.listdir(sh_d):
        p = os.path.join(sh_d, f)
        if f.lower().endswith(".mp4") and os.path.isfile(p):
            try:
                fsz = os.path.getsize(p)
                if hashlib.sha1(f"{f}|{fsz}".encode()).hexdigest()[:16] in log:
                    os.remove(p); c_up += 1; s_up += fsz
                    for ext in (".txt", ".jpg"):
                        cu, su = clean_file(os.path.splitext(p)[0] + ext)
                        c_up += cu; s_up += su
            except OSError: pass

k = Kotak()
k.judul("Clean")
for name, cnt, sz in [("Cache", c_cache, s_cache), ("Raw", c_raw, s_raw), ("Transkrip", c_tr, s_tr), ("Upload", c_up, s_up)]:
    info = f"{fmt_sz(sz)} ({cnt} file)"
    k.kol(name, info if cnt > 0 else _w("90", info), _w("32", "Done") if cnt > 0 else _w("90", "Empty"))
k.kol("Result", f"{c_cache + c_raw + c_tr + c_up} file", _w("32", f"{fmt_sz(s_cache + s_raw + s_tr + s_up)} freed"))
PY
}

_ac_auto () {
	local url="" ans="" rc=0
	[ "$_KT_BUKA" = 1 ] || _kt_judul "Autoclip"
	_ac_input "URL" "Tempel link YouTube lalu Enter" || { _cancelled; _kt_tutup; return 130; }
	url="$_AC_ANS"
	[ -n "$url" ] || { _kt_tutup; echo "URL kosong"; return 1; }
	_kt_tutup

	ac transkrip "$url" || return $?
	ac unduh
	rc=$?
	[ $rc -eq 130 ] && return 130
	if [ $rc -ne 0 ]; then
		printf 'Ada yang gagal di unduh. Lanjut edit? [y/N] '
		read -r ans
		[[ ${ans:l} == (y|ya|yes) ]] || return $rc
	fi
	ac edit
}

ac () {
	setopt local_options local_traps
	local cmd="${1:-}" rc=0
	case "${cmd:l}" in
		-h|--help|help)
			echo "Pakai: ac [auto|transkrip|unduh|edit|upload|status|clean|backup]"
			return 0 ;;
		status)
			shift
			[ -f "$AC_DIR/secretkey/status_ai.py" ] || { echo "status_ai.py belum dibuat"; return 1; }
			python "$AC_DIR/secretkey/status_ai.py" "$@"; return $? ;;
		clean)
			_ac_clean; return $? ;;
		backup)
			shift
			[ -f "$AC_DIR/backup.zsh" ] || { echo "backup.zsh belum dibuat"; return 1; }
			zsh "$AC_DIR/backup.zsh" "$@"; return $? ;;
		auto)
			_ac_auto; return $? ;;
		transkrip)
			shift
			[ -f "$AC_DIR/cari/cari.zsh" ] || { echo "Modul cari belum dibuat"; return 1; }
			(( $+functions[_ac_cari] )) || source "$AC_DIR/cari/cari.zsh"
			_ac_cari "$@"; return $? ;;
		unduh)
			shift
			[ -f "$AC_DIR/unduh/unduh.zsh" ] || { echo "Modul unduh belum dibuat"; return 1; }
			(( $+functions[_ac_unduh] )) || source "$AC_DIR/unduh/unduh.zsh"
			_ac_unduh "$@"; return $? ;;
		edit)
			shift
			[ -f "$AC_DIR/edit/edit.zsh" ] || { echo "Modul edit belum dibuat"; return 1; }
			(( $+functions[_ac_edit] )) || source "$AC_DIR/edit/edit.zsh"
			_ac_edit "$@"; return $? ;;
		upload)
			shift
			[ -f "$AC_DIR/upload/ytup.py" ] || { echo "Modul upload belum dibuat"; return 1; }
			python "$AC_DIR/upload/ytup.py" mass "$@"; return $? ;;
		"")
			trap '_cancelled; _kt_tutup; return 130' INT
			_kt_judul "Autoclip"
			_ac_pilih "Mode" auto transkrip unduh edit upload
			rc=$?
			[ $rc -eq 0 ] || { _cancelled; _kt_tutup; return 130; }
			local pil="$REPLY"
			[ "$pil" = "auto" ] || _kt_tutup
			ac "$pil"; return $? ;;
		*)
			echo "Tidak dikenal: $1 (pakai: ac -h)"; return 1 ;;
	esac
}
