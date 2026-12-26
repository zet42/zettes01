_cy_err () {
	_kt_tutup
	printf '\r\033[K\033[31m%s\033[0m\n' "$1"
	[ -n "$2" ] && printf '  %s\n' "$2"
	return 0
}
_cy_live () { printf '\r\033[K%s' "$1"; }
_cy_done () { printf '\r\033[K%s\n' "$1"; }
_cy_head () { _ac_lab "$1"; REPLY="${REPLY}$2  "; }

_cy_p_sec () { REPLY="$(_kt_waktu $(( SECONDS - _L_t0 )))"; }
_cy_p_dl () {
	local v p=""
	v=$(tail -c 4000 "$_L_work/yt.log" 2>/dev/null | grep -oE 'time=[0-9]{2}:[0-9]{2}:[0-9]{2}' | tail -1)
	if [ -n "$v" ]; then
		v=${v#time=}
		p=$(( (10#${v[1,2]} * 3600 + 10#${v[4,5]} * 60 + 10#${v[7,8]}) * 100 / _L_dur ))
	else
		v=$(tail -c 4000 "$_L_work/yt.log" 2>/dev/null | grep -oE '\[download\] +[0-9]+' | tail -1)
		p=${v##* }
	fi
	p=${p:-0}; (( p > 99 )) && p=99
	(( p < _L_max )) && p=$_L_max
	_L_max=$p
	REPLY="${p}%"
	if (( p < 1 )); then
		if tail -c 1500 "$_L_work/yt.log" 2>/dev/null | grep -qiE 'Sleeping|Retrying'; then
			REPLY="retrying..."
		elif tail -c 1500 "$_L_work/yt.log" 2>/dev/null | grep -qiE 'Invoking ffmpeg|\[download\] Destination'; then
			REPLY="connecting..."
		else
			REPLY="preparing..."
		fi
	fi
	(( _L_coba > 1 )) && REPLY="retry $_L_coba/$(( ${CLIPYT_COBA:-3} + 1 )) · $REPLY"
}

_cy_tunggu_baris () {
	setopt local_options local_traps
	local pid=$1 head="$2" fn=$3 nm="${4:-}" rc
	trap 'kill -TERM -$pid 2>/dev/null; sleep 0.15; kill -KILL -$pid 2>/dev/null; wait $pid 2>/dev/null; printf "\r\033[K"; return 130' INT
	_L_t0=$SECONDS
	while kill -0 $pid 2>/dev/null; do
		$fn
		_cy_live "${head}${nm:+$nm }${REPLY}"
		sleep 0.4
	done
	wait $pid 2>/dev/null; rc=$?
	return $rc
}

_cy_permanen () {
	grep -qiE 'private video|video unavailable|not available|unsupported url|members-only|age-restricted|copyright|is not a valid URL|Sign in to confirm your age' "$1"
}

_cy_info_fetch () {
	local url="$1" out="$2" head="$3" coba=${CLIPYT_COBA:-3} n=0 rc log base fast=0
	local -a jeda ekstra
	base="${out%.info.json}"; log="$base.log"; jeda=(5 15 30 30)
	[[ $url == *youtu.be/* || $url == *youtube.com/* ]] && fast=1
	while true; do
		if [ $fast -eq 1 ]; then ekstra=(--no-config --extractor-args "youtube:player_client=visionos"); else ekstra=(); fi
		_ac_spawn yt-dlp "${ekstra[@]}" --no-warnings -q --no-playlist --retries 5 --extractor-retries 3 --socket-timeout 15 \
			--skip-download --write-info-json -o "$base.%(ext)s" "$url" > "$log" 2>&1 &
		_cy_tunggu_baris $! "$head" _cy_p_sec
		rc=$?
		[ $rc -eq 130 ] && return 130
		[ $rc -eq 0 ] && [ -s "$out" ] && return 0
		if [ $fast -eq 1 ]; then fast=0; continue; fi
		_cy_permanen "$log" && return 1
		n=$(( n + 1 )); [ $n -gt $coba ] && return 1
		sleep ${jeda[$n]:-30}
	done
}

_cy_dl_clip () {
	local work="$1" label="$2" mulai="$3" akhir="$4" url="$5" mode="${6:-}" head="$7"
	local coba=${CLIPYT_COBA:-3} n=0 rc=1 pakai=0 info="$CLIPYT_INFO" yt=0 fast=0 fmt="" ak="${CLIPYT_AKURAT:-}"
	local -a jeda src ekstra winfo outfmt
	jeda=(5 15 30 30)
	[[ $url == *youtu.be/* || $url == *youtube.com/* ]] && yt=1
	[ -n "$info" ] && [ -s "$info" ] && pakai=1
	[ $yt -eq 1 ] && fast=1
	[ "$mode" = "m4a" ] && ak=1

	while true; do
		_L_coba=$(( _L_coba + 1 )); _L_max=0
		if [ $pakai -eq 1 ]; then
			src=(--load-info-json "$info"); winfo=()
			if [ $fast -eq 1 ]; then ekstra=(--no-config); else ekstra=(); fi
		else
			src=("$url"); winfo=(--write-info-json)
			if [ $fast -eq 1 ]; then ekstra=(--no-config --extractor-args "youtube:player_client=visionos"); else ekstra=(); fi
		fi
		if [ "$mode" = "m4a" ]; then
			outfmt=(-x --audio-format m4a)
			if [ $fast -eq 1 ]; then
				fmt="ba[ext=m4a][protocol*=m3u8]/ba[acodec^=mp4a][protocol*=m3u8]/ba[protocol*=m3u8]/ba[ext=m4a]/ba[acodec^=mp4a]/ba"
			else
				fmt="ba[ext=m4a]/ba[acodec^=mp4a]/ba"
			fi
		else
			outfmt=(--merge-output-format mp4 --remux-video mp4)
			if [ $fast -eq 1 ]; then
				fmt="bv*[height<=1080][vcodec^=avc1][protocol*=m3u8]+ba[protocol*=m3u8]/bv*[height<=1080][protocol*=m3u8]+ba[protocol*=m3u8]/b[height<=1080][protocol*=m3u8]/bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=1080]+ba[ext=m4a]/b[height<=1080]"
			else
				fmt="bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=1080]+ba[ext=m4a]/b[height<=1080]"
			fi
		fi

		_ac_spawn yt-dlp "${ekstra[@]}" --newline --no-warnings --restrict-filenames \
			--no-playlist --retries 10 --fragment-retries 10 --extractor-retries 3 --socket-timeout 15 \
			--retry-sleep exp=1:30 \
			-P "$work" -o "%(title)s_${label}.%(ext)s" \
			--download-sections "*${mulai}-${akhir}" ${ak:+--force-keyframes-at-cuts} \
			-f "$fmt" "${outfmt[@]}" "${winfo[@]}" "${src[@]}" > "$work/yt.log" 2>&1 &
		_cy_tunggu_baris $! "$head" _cy_p_dl ""
		rc=$?
		[ $rc -eq 130 ] && return 130
		[ $rc -eq 0 ] && return 0
		if [ $pakai -eq 1 ]; then pakai=0; continue; fi
		if [ $fast -eq 1 ]; then fast=0; continue; fi
		_cy_permanen "$work/yt.log" && return $rc
		n=$(( n + 1 )); [ $n -gt $coba ] && return $rc
		sleep ${jeda[$n]:-30}
	done
}

_cy_info_fresh () { [ -s "$1" ] && [ -n "$(find "$1" -mmin -240 2>/dev/null)" ]; }

_cy_url_key () {
	python -I - "$1" <<'PY'
import hashlib, re, sys
u = sys.argv[1].strip()
m = re.search(r"(?:v=|youtu\.be/|/shorts/)([A-Za-z0-9_-]{11})", u)
print("yt_" + m.group(1) if m else hashlib.sha1(u.encode()).hexdigest()[:16])
PY
}

_cy_tt () { [[ $1 == *tiktok.com/* ]]; }

_cy_meta_src () {
	python -I - "$1" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8", errors="ignore"))
ex = (d.get("extractor_key") or "").lower()
h = ""
if "tiktok" in ex:
    h = (d.get("uploader") or d.get("creator") or d.get("uploader_id") or "").strip()
else:
    uid = (d.get("uploader_id") or "").strip()
    if uid.startswith("@"):
        h = uid[1:]
    elif uid and not uid.startswith("UC"):
        h = uid
    if not h:
        h = (d.get("channel") or d.get("uploader") or "").strip()
print(h.lstrip("@").replace(" ", ""))
PY
}

_cy_ttpar () {
	python -I - "$1" <<'PY'
import json, math, re, sys
d = json.load(open(sys.argv[1], encoding="utf-8", errors="ignore"))
t = int(math.ceil(float(d.get("duration") or 0)))
c = d.get("description") or d.get("title") or ""
c = " ".join(re.sub(r"#\S+", "", c).replace('"', "").split())[:80].strip()
print(t); print(d.get("id") or ""); print(c)
PY
}

_cy_namamentah () {
	local d="$1" b="$2" ext="${3:-}" c="$2" n=2
	while [ -e "$d/$c.mp4" ] || [ -e "$d/$c.m4a" ] || [ -e "$d/$c.srt" ] || [ -e "$d/$c.txt" ] || [ -e "$d/$c.mentah.mp4" ] || [ -e "$d/$c.mentah.srt" ] || [ -e "$d/$c.mentah.txt" ]; do
		c="$b $n"; n=$(( n + 1 ))
	done
	if [ "$ext" = "m4a" ]; then printf '%s' "$d/$c.m4a"; else printf '%s' "$d/$c.mentah.mp4"; fi
}

_cy_unduh_satu () {
	setopt local_options no_monitor null_glob local_traps
	local i=$1 n=$2 rng=$3 url=$4 mode="${5:-}" ext="mp4"
	local mulai="${rng%%-*}" akhir="${rng#*-}" outdir="$HOME/storage/shared/sc/file-editing/raw"
	local s0 dur label work file="" base dest="" srt rc t0 dt st sl="${CY_SUB_LANG:-id}" head head2 ij="" src_h=""
	local g=$'\033[32m' rd=$'\033[31m' r=$'\033[0m'
	local -a hasil ijs
	local _L_work _L_dur _L_t0=0 _L_max=0 _L_coba=0

	[ "$mode" = "m4a" ] && ext="m4a"
	s0=$(_detik "$mulai"); dur=$(( $(_detik "$akhir") - s0 )); [ $dur -le 0 ] && dur=1
	label="${mulai}_to_${akhir}"; label="${label//:/-}"
	mkdir -p "$outdir" || return 1
	work=$(mktemp -d "${TMPDIR:-/tmp}/.clip.XXXXXX" 2>/dev/null || mktemp -d "$outdir/.clip.XXXXXX") || return 1
	_L_work="$work"; _L_dur=$dur
	_cy_head Download "clip ${(l:2::0:)i}"; head="$REPLY"
	{
		t0=$SECONDS
		_cy_dl_clip "$work" "$label" "$mulai" "$akhir" "$url" "$mode" "$head"
		rc=$?
		[ $rc -eq 130 ] && return 130
		if [ $rc -ne 0 ]; then
			_cy_done "${head}${rd}failed${r}"
			tail -n 3 "$work/yt.log" 2>/dev/null | cut -c1-120 | sed 's/^/  /'
			return 1
		fi

		hasil=("$work"/*."$ext"(.))
		if (( ! ${#hasil} )); then
			_cy_done "${head}${rd}failed${r} (${(U)ext} not found)"
			return 1
		fi
		file="${hasil[1]}"

		if [ -n "${jdl[i]//[[:space:]]/}" ]; then
			base="$(_judulfile "${jdl[i]}")"
		else
			base="${${file:t:r}%_${label}}"
			base="$(_judulfile "${base//_/ }")"
		fi
		dest=$(_cy_namamentah "$outdir" "$base" "$mode")
		mv "$file" "$dest" || return 1
		_galeri "$dest"

		local icache="$HOME/.cache/clipper/info"
		mkdir -p "$icache" 2>/dev/null
		local ukey="$(_cy_url_key "$url")"
		if [ -n "$CLIPYT_INFO" ] && [ -s "$CLIPYT_INFO" ]; then
			ij="$CLIPYT_INFO"
		else
			ijs=("$work"/*.info.json(N))
			if (( ${#ijs} )); then
				ij="${ijs[1]}"
				cp -f "$ij" "$icache/${ukey}.info.json" 2>/dev/null
			fi
		fi
		if [ -n "$ij" ] && [ -s "$ij" ]; then
			src_h=$(_cy_meta_src "$ij" 2>/dev/null)
		fi
		local _hk_clean="${hk[i]//$'\n'/ }"
		if [ -n "${_hk_clean//[[:space:]]/}" ] || [ -n "$src_h" ]; then
			printf '%s\n%s\n' "$_hk_clean" "$src_h" > "${dest%.*}.txt"
		fi

		dt="$(_kt_waktu $(( SECONDS - t0 )))"
		local c1="clip ${(l:2::0:)i}  $dt"; _kt_pad ${#c1}
		head2="${head}${g}${dt}${r}${(l:$REPLY:: :)} ${_KT_SEP} Sub ${(U)sl}  "

		srt="${dest%.*}.srt"
		_L_t0=$SECONDS; t0=$SECONDS
		if [ ! -f "$AC_DIR/secretkey/groq_srt.py" ] || { [ -z "${GROQ_API_KEY:-}" ] && [ ! -s "$AC_DIR/secretkey/.groq_key" ]; }; then
			_cy_done "${head2}${rd}no groq key${r}"
			return 1
		fi
		_ac_spawn python "$AC_DIR/secretkey/groq_srt.py" "$dest" "$srt" "$sl" word > "$work/sub.log" 2>&1 &
		_cy_tunggu_baris $! "$head2" _cy_p_sec Groq
		rc=$?
		[ $rc -eq 130 ] && { rm -f -- "$dest" "$srt" "${dest%.*}.txt"; return 130; }
		st="$(_kt_waktu $(( SECONDS - t0 )))"
		if [ $rc -eq 0 ] && [ -s "$srt" ]; then
			local c2="Sub ${(U)sl}  $st"; _kt_pad ${#c2}
			_cy_done "${head2}${g}${st}${r}${(l:$REPLY:: :)} ${_KT_SEP} $(_kt_waktu $dur)"
			return 0
		fi
		rm -f -- "$srt"
		_cy_done "${head2}${rd}failed${r}"
		tail -n 2 "$work/sub.log" 2>/dev/null | cut -c1-120 | sed 's/^/  /'
		return 1
	} always {
		rm -rf -- "$work"
	}
}

_cy_add_tok () {
	local t1="$1" n=$# md="${gmode:-}"
	if [[ ${t1:l} == m4a ]]; then
		md=m4a; shift; t1="$1"; n=$#
		if [ $n -eq 0 ] || [[ $t1 != http* ]]; then
			_cy_err "Format salah: m4a \"TIKTOK_URL\" [\"JUDUL\" [\"HOOK\"]]" "$*"
			return 1
		fi
	fi
	if [[ $t1 == http* ]]; then
		if ! _cy_tt "$t1"; then
			_cy_err "Tanpa waktu hanya untuk link TikTok. YouTube: mulai-selesai [m4a] \"URL\" [\"JUDUL\" [\"HOOK\"]]" "$*"
			return 1
		fi
		if [ $n -gt 3 ]; then
			_cy_err "Tanpa waktu maksimal: [m4a] \"URL\" \"JUDUL\" \"HOOK\"" "$*"
			return 1
		fi
		rng+=(""); url+=("$t1"); jdl+=("${2:-}"); hk+=("${3:-}"); fmt+=("$md")
		return 0
	fi
	if [ $n -ge 3 ] && [[ ${2:l} == m4a ]] && [[ $3 == http* ]]; then
		md=m4a; set -- "$1" "${@[3,-1]}"; n=$#
	fi
	if [ $n -lt 2 ] || [ $n -gt 4 ]; then
		_cy_err "Format salah: mulai-selesai [m4a] \"URL\" [\"JUDUL\" [\"HOOK\"]]" "$*"
		return 1
	fi
	t1="${t1#\[}"; t1="${t1%\]}"
	rng+=("$t1"); url+=("$2"); jdl+=("${3:-}"); hk+=("${4:-}"); fmt+=("$md")
	return 0
}

_ac_unduh () {
	setopt local_options no_monitor local_traps
	trap '_kt_tutup; _cancelled; return 130' INT
	local re='^[0-9]+(:[0-9]+)*-[0-9]+(:[0-9]+)*$' lang="${AC_SUB_LANG:-id}" gmode=""
	if [[ ${1:-} == (-h|--help) ]]; then
		echo 'Pakai: ac unduh [id|en] [m4a]'
		echo 'Tempel 1 atau banyak baris: mulai-selesai [m4a] "URL" ["JUDUL" ["HOOK"]]'
		return 0
	fi
	while [ $# -gt 0 ]; do
		case "${1:l}" in
			id|en) lang="${1:l}"; shift ;;
			m4a) gmode=m4a; shift ;;
			*) echo 'Pakai: ac unduh [id|en] [m4a]'; return 1 ;;
		esac
	done

	local -x CLIPYT_INFO="" CY_SUB_LANG="$lang"
	local cache=""
	local -a rng url jdl hk fmt iu ib ifile
	local total i j k cnt rc okc=0 tinfo=0 ti0=0 ok=0 gagal=0 batal=0 T0=0
	local g=$'\033[32m' rd=$'\033[31m' r=$'\033[0m'
	local _L_t0=0

	_KT_BUKA=0
	_kt_judul "Download"
	local _parsed="" line
	local -a lines tok
	_ac_multiline 1 || { _kt_tutup; _cancelled; return 130; }
	for line in "${(@f)REPLY}"; do
		[ -n "${line//[[:space:]]/}" ] && lines+=("$line")
	done
	if (( ${#lines} )); then
		_parsed=$(python - "${lines[@]}" <<'PY'
import re, shlex, sys
for raw in sys.argv[1:]:
    s = raw.strip()
    if not s or s.startswith("#"):
        continue
    s = re.sub(r"^(?:clipyt|batchclip|ac\s+unduh)\s+", "", s)
    try:
        toks = shlex.split(s)
    except ValueError as e:
        sys.stderr.write(f"{e}: {s}\n")
        sys.exit(2)
    seg = []
    for t in toks:
        if t == "+":
            if seg:
                print("\x1f".join(seg)); seg = []
        else:
            seg.append(t)
    if seg:
        print("\x1f".join(seg))
PY
		) || { _cy_err "Format tanda kutip salah pada daftar klip" ""; return 1; }
		for line in "${(@f)_parsed}"; do
			[ -z "${line//[[:space:]]/}" ] && continue
			tok=( "${(@ps:\x1f:)line}" )
			_cy_add_tok "${tok[@]}" || return 1
		done
	fi

	total=${#rng}
	[ $total -eq 0 ] && { _cy_err "Daftar kosong."; return 1; }

	local mulai akhir
	for (( i = 1; i <= total; i++ )); do
		if [ -n "${rng[i]}" ]; then
			mulai="${rng[i]%%-*}"; akhir="${rng[i]#*-}"
			if ! [[ ${rng[i]} =~ $re ]] || [ $(( $(_detik "$akhir") - $(_detik "$mulai") )) -le 0 ]; then
				_cy_err "Klip $i: waktu salah \"${rng[i]}\" (contoh 7:54-8:54, akhir harus sesudah mulai)"; return 1
			fi
		fi
		_linkvideo "${url[i]}"
		case $? in
			1) _cy_err "Klip $i: link harus diawali http(s): ${url[i]}"; return 1 ;;
			2) _cy_err "Klip $i: ini link channel/playlist/profil, butuh link satu video: ${url[i]}"; return 1 ;;
		esac
		ifile[i]=""
	done

	T0=$SECONDS
	local _ti _tp _tr _ttn=0 _tto=0 _tts=0 _t0=0
	local -a _tt
	for (( i = 1; i <= total; i++ )); do
		_cy_tt "${url[i]}" && { [ -z "${rng[i]}" ] || [ -z "${jdl[i]//[[:space:]]/}" ]; } && _ttn=$(( _ttn + 1 ))
	done
	for (( i = 1; i <= total; i++ )); do
		_cy_tt "${url[i]}" || continue
		[ -n "${rng[i]}" ] && [ -n "${jdl[i]//[[:space:]]/}" ] && continue
		mkdir -p "$HOME/.cache/clipper/info"
		_ti="$HOME/.cache/clipper/info/$(_cy_url_key "${url[i]}").info.json"
		_cy_head Info "TikTok $(( _tto + 1 ))/${_ttn}"; _tp="$REPLY"; _t0=$SECONDS
		_cy_info_fetch "${url[i]}" "$_ti" "$_tp"
		rc=$?
		if [ $rc -eq 130 ]; then rm -f -- "${_ti%.info.json}.log"; _cancelled; _kt_tutup; return 130; fi
		if [ $rc -ne 0 ] || [ ! -s "$_ti" ]; then
			_cy_done "${_tp}${rd}failed${r}"
			_cy_err "Klip $i: info TikTok gagal diambil. Bisa isi waktu & judul manual" "${url[i]}"
			rm -f -- "${_ti%.info.json}.log"; return 1
		fi
		_tt=( "${(@f)$(_cy_ttpar "$_ti")}" )
		_tto=$(( _tto + 1 )); _tts=$(( _tts + SECONDS - _t0 ))
		if [ -z "${rng[i]}" ]; then
			if ! [[ ${_tt[1]} == <-> ]] || (( ${_tt[1]} <= 0 )); then
				rm -f -- "${_ti%.info.json}.log"
				_cy_err "Klip $i: durasi tidak terbaca. Isi waktu manual" "${url[i]}"; return 1
			fi
			rng[i]="$(printf '0:00-%d:%02d' $(( _tt[1] / 60 )) $(( _tt[1] % 60 )))"
		fi
		if [ -z "${jdl[i]//[[:space:]]/}" ]; then
			_tr="${_tt[3]:-}"; [ -z "${_tr//[[:space:]]/}" ] && _tr="TikTok ${_tt[2]:-$i}"
			jdl[i]="$_tr"
		fi
		rm -f -- "${_ti%.info.json}.log"
	done

	_wl_lock
	{
		for (( i = 1; i <= total; i++ )); do
			cnt=0; k=0
			for (( j = 1; j <= total; j++ )); do [ "${url[j]}" = "${url[i]}" ] && cnt=$(( cnt + 1 )); done
			[ $cnt -lt 2 ] && continue
			for (( j = 1; j <= ${#iu}; j++ )); do [ "${iu[j]}" = "${url[i]}" ] && k=$j; done
			[ $k -eq 0 ] && iu+=("${url[i]}")
		done
		if (( ${#iu} )); then cache="$HOME/.cache/clipper/info"; mkdir -p "$cache"; fi
		if [ -n "$cache" ]; then
			ti0=$SECONDS
			if [ ${_ttn:-0} -gt 0 ]; then
				local _pl1="TikTok ${_tto}/${_ttn}  $(_kt_waktu ${_tts})"; _kt_pad ${#_pl1}; local _pd=$REPLY
				_cy_head Info "TikTok ${_tto}/${_ttn}"
				_tp="${REPLY}${g}$(_kt_waktu ${_tts})${r}${(l:$_pd:: :)} ${_KT_SEP} Video  "
			else
				_cy_head Info "Video"; _tp="$REPLY"
			fi
			for (( j = 1; j <= ${#iu}; j++ )); do
				ib[j]="$cache/$(_cy_url_key "${iu[j]}").info.json"
				_cy_info_fresh "${ib[j]}" || _cy_info_fetch "${iu[j]}" "${ib[j]}" "${_tp}${j}/${#iu}  "
				rc=$?
				[ $rc -eq 130 ] && { _cancelled; _kt_tutup; return 130; }
				[ -s "${ib[j]}" ] && okc=$(( okc + 1 ))
			done
			tinfo=$(( SECONDS - ti0 ))
			for (( i = 1; i <= total; i++ )); do
				for (( j = 1; j <= ${#iu}; j++ )); do
					[ "${iu[j]}" = "${url[i]}" ] && [ -s "${ib[j]}" ] && ifile[i]="${ib[j]}"
				done
			done
		fi

		if [ ${_ttn:-0} -gt 0 ] || (( ${#iu} )); then
			local _ln1="" _pl1=""
			if [ ${_ttn:-0} -gt 0 ]; then
				_cy_head Info "TikTok ${_tto}/${_ttn}"
				_ln1="${REPLY}${g}$(_kt_waktu ${_tts})${r}"
				_pl1="TikTok ${_tto}/${_ttn}  $(_kt_waktu ${_tts})"
				if (( ${#iu} )); then
					_kt_pad ${#_pl1}
					_ln1="${_ln1}${(l:$REPLY:: :)} ${_KT_SEP} Video ${okc:-0}/${#iu}  ${g}$(_kt_waktu ${tinfo:-0})${r}"
				fi
			else
				_cy_head Info "Video ${okc:-0}/${#iu}"
				_ln1="${REPLY}${g}$(_kt_waktu ${tinfo:-0})${r}"
			fi
			_cy_done "$_ln1"
		fi

		local icache="$HOME/.cache/clipper/info"
		mkdir -p "$icache" 2>/dev/null
		for (( i = 1; i <= total; i++ )); do
			if [ -z "${ifile[i]}" ]; then
				local ukey="$(_cy_url_key "${url[i]}")"
				_cy_info_fresh "$icache/${ukey}.info.json" && ifile[i]="$icache/${ukey}.info.json"
			fi
			CLIPYT_INFO="${ifile[i]}"
			_cy_unduh_satu $i $total "${rng[i]}" "${url[i]}" "${fmt[i]}"
			rc=$?
			if [ $rc -eq 130 ]; then batal=1; break; fi
			if [ $rc -eq 0 ]; then ok=$(( ok + 1 )); else gagal=$(( gagal + 1 )); fi
		done
		CLIPYT_INFO=""
	} always {
		_wl_unlock
	}

	[ $batal -ne 0 ] && { _cancelled; _kt_tutup; return 130; }
	if (( total > 1 )); then
		_kt_kol "$ok ok" "$gagal failed" $'\033[32m'"$(_kt_waktu $(( SECONDS - T0 )))"$'\033[0m'
		local _res="$REPLY"; _ac_lab Result; printf '%s%s\n' "$REPLY" "$_res"
	fi
	_kt_tutup
	[ $gagal -ne 0 ] && return 1
	return 0
}
