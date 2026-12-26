_ED_KANAL_DEF="Nggak Bosenin"
_ED_SUMBER_DEF="nggakbosenin"

_ed_reset () { _ED_N=0; _ED_NL=0; _ED_W=0; _ED_LP=0; _ED_FAIL=0; _ED_LAST=""; }
_ed_run () {
	_KT_ST=R
	if (( ${_ED_N:-0} == 0 )); then _ac_lab Editing; printf '\r\033[K%s%s' "$REPLY" "$1"; else printf '\r\033[K%13s%s' '' "$1"; fi
}
_ed_row () {
	if (( _ED_NL == 1 )); then _ac_lab Editing; printf '%s%s\n' "$REPLY" "$_ED_LAST"; else printf '%11s%s %s\n' '' "$_KT_SEP" "$_ED_LAST"; fi
}
_ed_add () {
	local plain="$1" col="$2" cols=${_KT_I:-0} pad=0
	(( cols > 0 )) || cols=${COLUMNS:-80}
	_kt_pad ${_ED_LP:-0}; pad=$REPLY
	if (( ${_ED_N:-0} == 0 )); then
		_ED_LAST="$col"; _ED_W=${#plain}; _ED_LP=${#plain}; _ED_NL=1
		printf '\r\033[K'; _ed_row
	elif [ "$3" = 1 ] || [ "${_ED_FAIL:-0}" = 1 ] || (( 13 + _ED_W + pad + 3 + ${#plain} > cols - 1 )); then
		_ED_LAST="$col"; _ED_W=${#plain}; _ED_LP=${#plain}; _ED_NL=$(( _ED_NL + 1 ))
		printf '\r\033[K'; _ed_row
	else
		_ED_LAST="${_ED_LAST}${(l:$pad:: :)} ${_KT_SEP} ${col}"; _ED_W=$(( _ED_W + pad + 3 + ${#plain} )); _ED_LP=${#plain}
		printf '\r\033[K\033[1A\r\033[K'; _ed_row
	fi
	_ED_FAIL=${3:-0}
	_ED_N=$(( ${_ED_N:-0} + 1 ))
}

_ed_persen () {
	local B="${TMPDIR:-/tmp}" v="" p="" tg="" tot=${ED_TOT:-0}
	case "$1" in
		"Rendering")
			v=$(tail -c 4000 "$HOME/.cache/clipper/edit/last/ff.err" 2>/dev/null | grep -oE 'time=[0-9]{2}:[0-9]{2}:[0-9]{2}' | tail -1)
			if [ -n "$v" ] && [ "${tot:-0}" -gt 0 ]; then
				v=${v#time=}; p=$(( (10#${v[1,2]} * 3600 + 10#${v[4,5]} * 60 + 10#${v[7,8]}) * 100 / tot ))
			elif [ "${tot:-0}" -gt 0 ]; then p=0; fi ;;
		"Face tracking")
			[ -s "$BIDIK_PROG" ] || return 1
			read -r p tg < "$BIDIK_PROG"; p=${p//[^0-9]/}; p=${p:-0} ;;
		"Preparing")
			[ -s "$TPL_PROG" ] || return 1
			read -r p tg < "$TPL_PROG"; p=${p//[^0-9]/}; p=${p:-0}
			if [ "$tg" = "Encoding" ] && [ "${tot:-0}" -gt 0 ]; then
				v=$(tail -c 4000 "$HOME/.cache/clipper/edit/last/ff.err" 2>/dev/null | grep -oE 'time=[0-9]{2}:[0-9]{2}:[0-9]{2}' | tail -1)
				if [ -n "$v" ]; then
					v=${v#time=}; p=$(( (10#${v[1,2]} * 3600 + 10#${v[4,5]} * 60 + 10#${v[7,8]}) * 100 / tot ))
				else
					p=0
				fi
			fi ;;
		*) return 1 ;;
	esac
	[ -n "$p" ] || return 1
	(( p > 99 )) && p=99
	local _lp='('
	local grp="${tg%%"$_lp"*}"
	[ "$tg" != "$_PS_TAG" ] && _PS_TAG="$tg"
	[ "$grp" != "$_PS_GRP" ] && { _PS_GRP="$grp"; _PS_MAX=0; _PS_T0=$SECONDS; }
	if [ -n "$tg" ] && (( p == 0 )) && [ "$tg" != "Encoding" ] && [ "$1" != "Rendering" ]; then
		_PS_P=0
		REPLY="$tg"
		return 1
	fi
	(( p < _PS_MAX )) && p=$_PS_MAX
	_PS_MAX=$p
	_PS_P=$p
	REPLY="${tg:+$tg }${p}%"
}

_ed_spin () {
	setopt local_options local_traps
	local pid=$1 label=$2 t0=$SECONDS rc run _PS_MAX=0 _PS_TAG="" _PS_GRP="__INIT__" _PS_P=0 _PS_T0=$SECONDS dt=0 dtt=0
	trap '_ED_INT=1; kill -TERM -$pid 2>/dev/null; sleep 0.15; kill -KILL -$pid 2>/dev/null; wait $pid 2>/dev/null; _wl_unlock; printf "\r\033[K"; return 130' INT
	while kill -0 $pid 2>/dev/null; do
		dt=$(( SECONDS - t0 ))
		if _ed_persen "$label"; then
			if [ -n "$_PS_TAG" ]; then
				run="$REPLY"
			else
				run="$label $REPLY"
			fi
		else
			if [ -n "$_PS_TAG" ]; then
				dtt=$(( SECONDS - _PS_T0 ))
				run="$_PS_TAG $(_kt_waktu $dtt)"
			else
				run="$label $(_kt_waktu $dt)"
			fi
		fi
		_ed_run "${ED_NO} ${run}"
		sleep 0.4
	done
	wait $pid 2>/dev/null; rc=$?
	_ed_run "${ED_NO} ..."
	return $rc
}

_ed_namaunik () {
	local d="$1" b="$2" c="$2" n=2
	while [ -e "$d/$c.mp4" ]; do c="$b $n"; n=$(( n + 1 )); done
	printf '%s' "$d/$c.mp4"
}

_ed_probe () {
	python - "$1" <<'PY'
import json, subprocess, sys
out = subprocess.run(
    ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,avg_frame_rate:format=duration", "-of", "json", sys.argv[1]],
    capture_output=True, text=True,
).stdout
d = json.loads(out or "{}")
dur = float((d.get("format") or {}).get("duration") or 0)
has_v = has_a = 0
fps = 30.0
for s in d.get("streams") or []:
    t = s.get("codec_type")
    if t == "video" and not has_v:
        has_v = 1
        fr = s.get("avg_frame_rate") or "30/1"
        try:
            a, b = fr.split("/")
            r = float(a) / float(b) if float(b) > 0 else float(a)
            fps = r if 10 <= r <= 60 else 30.0
        except Exception:
            fps = 30.0
    elif t == "audio":
        has_a = 1
print(f"{dur:.3f} {fps:.3f} {has_v} {has_a}")
PY
}

_ed_satu () {
	setopt local_options no_monitor null_glob local_traps
	local in="$1" judul="$2" hook="$3" src_clip="$4"
	local srt="${1%.*}.srt" T="$HOME/.cache/clipper/edit/last" FD="$AC_DIR/edit/fonts"
	local INDIR="$HOME/storage/shared/Movies/shorts"
	local dur fps has_v has_a _FG="null" rc=0
	local handle="$AC_SUMBER" kanal="$AC_KANAL" vin="$in"
	local VWB VHD VXO VYO CRR FT BIDIK_ZOOM BIDIK_Y
	local BIDIK_CROP="" _MFPS="" nm out
	local -a AUD=()
	local -x BIDIK_PROG="$T/bidik.prog" TPL_PROG="$T/tpl.prog"

	[ -n "$src_clip" ] && [ "$ED_SRC_AUTO" = 1 ] && handle="$src_clip"
	[ -z "${hook//[[:space:]]/}" ] && hook="$judul"
	[ -f "$in" ] || { printf '\033[31m%s\033[0m\n' "File tidak ditemukan: $in"; return 1; }
	mkdir -p "$T" "$INDIR"
	rm -f "$BIDIK_PROG" "$TPL_PROG" "$T/prep.out" "$T/tpl.err" "$T/inputs.txt" "$T/fc.txt" "$T/aidx.txt" "$T/thumb.jpg" "$T/ff.err" "$T/cc.ass" "$T/bg.mp4" "$T/ready.mp4" "$T/detail.txt" "$T/caption.txt" "$T/bidik.mp4" "$T/bidik.cmd" "$T/bidik.log" "$T/bidik.err"

	local tpl_py="$AC_DIR/edit/tpl/${AC_TPL}.py"
	[ -f "$tpl_py" ] || { [ "$_KT_ST" = R ] && { printf '\r\033[K'; _KT_ST=P; }; printf '\033[31m%s\033[0m\n' "Template tidak ada: $AC_TPL"; return 1; }

	read -r dur fps has_v has_a <<< "$(_ed_probe "$in")"
	[ "$has_v" = 1 ] || [ "$has_a" = 1 ] || { [ "$_KT_ST" = R ] && { printf '\r\033[K'; _KT_ST=P; }; printf '\033[31m%s\033[0m\n' "Input bukan video/audio valid"; return 1; }
	if [ "$has_v" != 1 ] && ! grep -Eq "['\"]audio['\"][[:space:]]*:[[:space:]]*True" "$tpl_py" 2>/dev/null; then
		[ "$_KT_ST" = R ] && { printf '\r\033[K'; _KT_ST=P; }; printf '\033[31m%s\033[0m\n' "Template $AC_TPL butuh file video (.mp4)"; return 1
	fi
	ED_TOT=$(awk -v d="$dur" 'BEGIN{printf "%d", int(d + 0.5)}')
	awk -v r="$fps" 'BEGIN{exit !(r>30.5)}' && _FG="fps=30"

	if [ ! -s "$srt" ]; then
		if [ ! -f "$AC_DIR/secretkey/groq_srt.py" ] || { [ -z "${GROQ_API_KEY:-}" ] && [ ! -s "$AC_DIR/secretkey/.groq_key" ]; }; then
			[ "$_KT_ST" = R ] && { printf '\r\033[K'; _KT_ST=P; }; printf '\033[31m%s\033[0m\n' "GROQ_API_KEY / .groq_key belum diisi"; return 1
		fi
		_ac_spawn python "$AC_DIR/secretkey/groq_srt.py" "$in" "$srt" "${AC_SUB_LANG:-id}" word > "$T/groq.log" 2>&1 &
		_ed_spin $! "Transcribing"
		rc=$?
		[ $rc -eq 130 ] || [ -n "$_ED_INT" ] && return 130
		if [ $rc -ne 0 ] || [ ! -s "$srt" ]; then
			rm -f -- "$srt"
			[ "$_KT_ST" = R ] && { printf '\r\033[K'; _KT_ST=P; }; printf '\033[31m%s\033[0m\n' "GAGAL: subtitle Groq tidak terbuat"
			tail -n 3 "$T/groq.log" 2>/dev/null; return 1
		fi
	fi

	nm="$(_judulfile "$judul")"
	out=$(_ed_namaunik "$INDIR" "$nm")
	_ac_spawn python "$tpl_py" "$T" "$in" "$srt" "$dur" "$FD" "$hook" "$handle" "$kanal" > "$T/prep.out" 2> "$T/tpl.err" &
	_ed_spin $! "Preparing"
	rc=$?
	[ $rc -eq 130 ] || [ -n "$_ED_INT" ] && return 130
	if [ $rc -ne 0 ] || [ ! -s "$T/prep.out" ] || { [ ! -s "$T/cc.ass" ] && [ ! -s "$T/fc.txt" ] && [ ! -s "$T/ready.mp4" ]; }; then
		[ "$_KT_ST" = R ] && { printf '\r\033[K'; _KT_ST=P; }; printf '\033[31m%s\033[0m\n' "Gagal menyiapkan template $AC_TPL"
		tail -n 5 "$T/tpl.err" 2>/dev/null; return 1
	fi
	read -r VWB VHD VXO VYO CRR FT BIDIK_ZOOM BIDIK_Y < "$T/prep.out"

	if [ "$FT" = "1" ]; then
		local bkey=$(python -c 'import hashlib,os,sys; p,s=sys.argv[1:3]; st,sst=os.stat(p),os.stat(s); print(hashlib.sha1(f"{os.path.basename(p)}|{st.st_size}|{st.st_mtime_ns}|{sst.st_mtime_ns}|{sys.argv[3]}".encode()).hexdigest()[:16])' "$in" "$srt" "${VWB}x${VHD}_${BIDIK_ZOOM}_${BIDIK_Y}")
		local bdir="$HOME/.cache/clipper/edit/bidik_${bkey}"
		local mk="$bdir/bidik.mp4"
		if [ ! -f "$bdir/done" ]; then
			rm -rf -- "$bdir"; mkdir -p "$bdir"
			BIDIK_ZOOM="$BIDIK_ZOOM" BIDIK_Y="$BIDIK_Y" BIDIK_CMD="$bdir/bidik.cmd" \
				_ac_spawn python "$AC_DIR/edit/bidik.py" "$in" "$mk" "$srt" 0 0 "$VWB" "$VHD" > "$bdir/bidik.log" 2> "$bdir/bidik.err" &
			_ed_spin $! "Face tracking"
			rc=$?
			[ $rc -eq 130 ] || [ -n "$_ED_INT" ] && { rm -rf -- "$bdir"; return 130; }
			if [ $rc -ne 0 ]; then
				[ "$_KT_ST" = R ] && { printf '\r\033[K'; _KT_ST=P; }; printf '\033[31m%s\033[0m\n' "GAGAL: deteksi wajah"
				tail -n 5 "$bdir/bidik.err" 2>/dev/null; rm -rf -- "$bdir"; return 1
			fi
			touch "$bdir/done"
		fi
		if grep -q '^SKIP' "$bdir/bidik.log"; then
			FT=0
		elif grep -q '^CMD ' "$bdir/bidik.log"; then
			local -a _cm; _cm=($(grep '^CMD ' "$bdir/bidik.log" | head -n 1))
			if [ -s "$bdir/bidik.cmd" ]; then
				BIDIK_CROP="sendcmd=f=${bdir}/bidik.cmd,crop@bidik=w=${_cm[2]}:h=${_cm[3]}:x=${_cm[4]}:y=${_cm[5]}"
			else
				BIDIK_CROP="crop=w=${_cm[2]}:h=${_cm[3]}:x=${_cm[4]}:y=${_cm[5]}"
			fi
			_MFPS="${_cm[6]}"; FT=0
		elif [ -s "$mk" ]; then
			vin="$mk"
		else
			[ "$_KT_ST" = R ] && { printf '\r\033[K'; _KT_ST=P; }; printf '\033[31m%s\033[0m\n' "GAGAL: output face tracking kosong"
			tail -n 5 "$bdir/bidik.err" 2>/dev/null; rm -rf -- "$bdir"; return 1
		fi
	fi

	local _FGC="crop='min(iw,ih*${CRR})':'min(ih,iw/(${CRR}))',scale=${VWB}:${VHD}:flags=bilinear"
	[ -n "$BIDIK_CROP" ] && _FGC="${BIDIK_CROP},scale=${VWB}:${VHD}:flags=bilinear"
	[ -n "$_MFPS" ] && _FG="fps=${_MFPS}"
	[ "$FT" = "1" ] && _FGC="null"

	[ "$has_a" = 1 ] && [ "$LOUD" != "0" ] && AUD=(-af "loudnorm=I=${LUFS:--14}:TP=-1.5:LRA=11" -ar 48000)

	if [ -s "$T/ready.mp4" ]; then
		mv -f -- "$T/ready.mp4" "$out"
		rc=$?
	else
		if [ -s "$T/inputs.txt" ] && [ -s "$T/fc.txt" ]; then
			local -a _ff_in=()
			local _line="" _aidx="1"
			while IFS= read -r _line; do _ff_in+=("$_line"); done < "$T/inputs.txt"
			[ -s "$T/aidx.txt" ] && _aidx=$(<"$T/aidx.txt")
			local _fc=$(<"$T/fc.txt")
			local _amap="${_aidx}:a?"
			local -a _aud_opt=("${AUD[@]}")
			if [[ $_aidx == \[*\] ]]; then
				_amap="$_aidx"
				_aud_opt=(-ar 48000)
			fi
			_ac_spawn ffmpeg -nostdin -y -v error -stats "${_ff_in[@]}" \
				-filter_complex "$_fc" -map "[v]" -map "$_amap" "${_aud_opt[@]}" -t "$dur" \
				-c:v libx264 -crf 21 -preset ultrafast -pix_fmt yuv420p -c:a aac -b:a 160k "$out" 2> "$T/ff.err" &
		else
			local F="[0:v]${_FG},${_FGC},pad=1080:1920:${VXO}:${VYO}:black,setsar=1,format=yuv420p,subtitles=${T}/cc.ass:fontsdir=${FD}[v]"
			_ac_spawn ffmpeg -nostdin -y -v error -stats -i "$vin" \
				-filter_complex "$F" -map "[v]" -map "0:a?" "${AUD[@]}" -t "$dur" \
				-c:v libx264 -crf 21 -preset ultrafast -pix_fmt yuv420p -c:a aac -b:a 160k "$out" 2> "$T/ff.err" &
		fi
		_ed_spin $! "Rendering"
		rc=$?
	fi
	[ $rc -eq 130 ] || [ -n "$_ED_INT" ] && { rm -f -- "$out"; return 130; }
	if [ $rc -eq 0 ] && [ -s "$out" ]; then
		_galeri "$out"
		[ -s "$T/thumb.jpg" ] && cp -f "$T/thumb.jpg" "${out%.*}.jpg" 2>/dev/null && _galeri "${out%.*}.jpg"
		EDITCLIP_OUT="$out"
		return 0
	fi
	rm -f -- "$out"
	[ "$_KT_ST" = R ] && { printf '\r\033[K'; _KT_ST=P; }
	printf '\033[31m%s\033[0m\n' "GAGAL (kode $rc)"
	tail -n 5 "$T/ff.err" 2>/dev/null
	return 1
}

_ac_edit () {
	setopt local_options no_monitor null_glob local_traps
	trap '_kt_tutup; _cancelled; return 130' INT
	local D="$HOME/storage/shared/sc/file-editing/raw"
	local cfg="$AC_DIR/edit/.klip_nama"
	local x t a b i rc t1 t_all=0 ok=0 gagal=0 batal=0 g=$'\033[32m' rd=$'\033[31m' r=$'\033[0m'
	local _lw=$(( ${COLUMNS:-76} - 6 )) _nm mf AC_TPL AC_FT AC_RASIO AC_SUB_LANG="id"
	local AC_KANAL="" AC_SUMBER="" ED_SRC_AUTO=0 s_def="" s_first=""
	local -a list pick vid nm hk srcs
	(( _lw < 20 )) && _lw=20

	for x in "$D"/*.mentah.mp4(.om); do list+=("$x"); done
	for x in "$D"/*.mp4(.om); do [[ $x == *.mentah.mp4 ]] || { [ -f "${x%.*}.srt" ] && list+=("$x"); }; done
	(( ${#list} )) || { echo "Tidak ada bahan di file-editing/raw"; return 1; }

	_kt_judul "Edit Clips"
	for (( i = 1; i <= ${#list}; i++ )); do
		_nm="${${list[i]:t:r}%.mentah}"
		(( ${#_nm} > _lw )) && _nm="${_nm[1,$(( _lw - 4 ))]}…"
		printf '%2d. %s\n' $i "$_nm"
	done
	_ac_input "Select" "1 3 4 or 1-4" || { _kt_tutup; _cancelled; return 130; }
	for x in ${=_AC_ANS//,/ }; do
		if [[ $x == <->-<-> ]]; then a=${x%-*}; b=${x#*-}; elif [[ $x == <-> ]]; then a=$x; b=$x; else a=0; b=0; fi
		if (( a < 1 || b > ${#list} || a > b )); then _kt_tutup; echo "Pilihan salah: $x"; return 1; fi
		for (( i = a; i <= b; i++ )); do (( ${pick[(Ie)$i]} )) || pick+=($i); done
	done
	(( ${#pick} )) || { _kt_tutup; echo "Tidak ada yang dipilih"; return 1; }

	local AC_AUDIO_ONLY=0
	for i in $pick; do
		x="${list[i]}"
		[[ ${x:l} == *.mp3 || ${x:l} == *.m4a ]] && AC_AUDIO_ONLY=1
		t="${${x:t:r}%.mentah}"
		vid+=("$x")
		local tf="" _hk1="" _src1=""
		[ -s "${x%.*}.txt" ] && tf="${x%.*}.txt"
		[ -z "$tf" ] && [ -s "$D/$t.txt" ] && tf="$D/$t.txt"
		if [ -n "$tf" ]; then
			IFS= read -r _hk1 < "$tf"
			_src1=$(sed -n '2p' "$tf")
		fi
		if [ -n "${_hk1//[[:space:]]/}" ]; then
			nm+=("$t"); hk+=("$_hk1")
		else
			_nm="$t"; (( ${#_nm} > _lw - 9 )) && _nm="${_nm[1,$(( _lw - 13 ))]}…"
			_ac_lab File; printf '%s%s\n' "$REPLY" "$_nm"
			_ac_input "Title" "Enter = filename" || { _kt_tutup; _cancelled; return 130; }
			nm+=("${_AC_ANS:-$t}")
			_ac_input "Hook" "Enter = same as title" || { _kt_tutup; _cancelled; return 130; }
			hk+=("$_AC_ANS")
		fi
		if [ -n "${_src1//[[:space:]]/}" ]; then
			s_def="${_src1//$'\n'/}"
			srcs+=("$s_def")
			[ -z "$s_first" ] && s_first="$s_def"
		else
			srcs+=("")
		fi
	done

	mf=$(mktemp "${TMPDIR:-/tmp}/menu.XXXXXX") || { _kt_tutup; return 1; }
	AC_KLIP_N=${#vid} AC_SUB_LANG="$AC_SUB_LANG" AC_AUDIO_ONLY="$AC_AUDIO_ONLY" python "$AC_DIR/edit/menu.py" "$mf"
	rc=$?
	if [ $rc -ne 0 ]; then
		rm -f "$mf"; _kt_tutup
		[ $rc -eq 130 ] && { _cancelled; return 130; }
		return 1
	fi
	read -r AC_TPL AC_FT AC_RASIO < "$mf"
	rm -f "$mf"

	local cols=${COLUMNS:-0}; [ "$cols" -gt 0 ] 2>/dev/null || cols=$(tput cols 2>/dev/null || echo 80)
	[ -t 1 ] && [ "$cols" -ge 40 ] && { _KT_I=$cols; _KT_BUKA=1; _KT_ST=P; }

	local k_hist="" s_hist=""
	[ -f "$cfg" ] && { IFS= read -r k_hist < "$cfg"; s_hist=$(sed -n 2p "$cfg"); }
	AC_KANAL="${k_hist:-$_ED_KANAL_DEF}"
	s_hist="${s_hist#@}"; s_hist="${s_hist:-$_ED_SUMBER_DEF}"
	s_def="${s_first:-$s_hist}"

	_ac_input "Channel" "$AC_KANAL" 1 || { _kt_tutup; _cancelled; return 130; }
	AC_KANAL="${_AC_ANS:-$AC_KANAL}"
	_ac_input "Source" "$s_def" 1 || { _kt_tutup; _cancelled; return 130; }
	AC_SUMBER="${_AC_ANS:-$s_def}"
	AC_SUMBER="${AC_SUMBER// /}"; AC_SUMBER="${AC_SUMBER#@}"; AC_SUMBER="${AC_SUMBER:-$s_def}"
	[ "$AC_SUMBER" = "$s_def" ] && [ -n "$s_first" ] && ED_SRC_AUTO=1

	printf '%s\n%s\n' "$AC_KANAL" "${s_hist}" > "$cfg" 2>/dev/null
	if [ "$ED_SRC_AUTO" = 0 ]; then
		printf '%s\n%s\n' "$AC_KANAL" "$AC_SUMBER" > "$cfg" 2>/dev/null
	fi

	if [ -t 1 ] && [ "$cols" -ge 40 ] && (( 13 + ${#AC_KANAL} + 3 + ${#AC_SUMBER} + 1 < cols - 1 )); then
		_kt_kol "$AC_KANAL" $'\033[90m'"@${AC_SUMBER}"$'\033[0m'
		printf '\033[2A\r\033[K\033[97m%-11s\033[0m%s %s\n\033[J' Channel "$_KT_SEP" "$REPLY"
	fi

	local AC_WAKE=1 ED_TOT=0 EDITCLIP_OUT="" _ED_INT="" ED_NO=""
	command -v termux-wake-lock >/dev/null 2>&1 && termux-wake-lock 2>/dev/null
	{
		mkdir -p "$HOME/.cache/clipper/edit/last"; _ed_reset
		t_all=$SECONDS
		for (( i = 1; i <= ${#vid}; i++ )); do
			x="${vid[i]}"
			ED_NO="${(l:2::0:)i}"
			EDITCLIP_OUT=""
			_ed_run "${ED_NO} ..."
			t1=$SECONDS
			_ed_satu "$x" "${nm[i]}" "${hk[i]}" "${srcs[i]}"; rc=$?
			if [ $rc -eq 130 ] || [ -n "$_ED_INT" ]; then _cancelled; batal=1; break; fi
			if [ $rc -eq 0 ] && [ -f "$EDITCLIP_OUT" ]; then
				ok=$(( ok + 1 )); t="$(_kt_waktu $(( SECONDS - t1 )))"
				_ed_add "${ED_NO} ${t}" "${ED_NO} ${g}${t}${r}"
				local _det="$HOME/.cache/clipper/edit/last/detail.txt" _cap="$HOME/.cache/clipper/edit/last/caption.txt"
				if [ -s "$_cap" ] || [ -n "${hk[i]//[[:space:]]/}" ] || [ -s "$_det" ]; then
					{
						if [ -s "$_cap" ]; then
							cat "$_cap"
						elif [ -n "${hk[i]//[[:space:]]/}" ]; then
							printf '%s\n' "${hk[i]//\*/}"
						fi
						[ -s "$_det" ] && { printf '%s\n' "---DETAIL---"; cat "$_det"; }
					} > "${EDITCLIP_OUT%.*}.txt"
				else
					rm -f -- "${EDITCLIP_OUT%.*}.txt"
				fi
				# raw & cache dipertahankan; bersihkan lewat `ac clean`
			else
				gagal=$(( gagal + 1 )); _ed_add "${ED_NO} failed" "${ED_NO} ${rd}gagal${r}" 1
			fi
		done
	} always {
		command -v termux-wake-unlock >/dev/null 2>&1 && termux-wake-unlock 2>/dev/null
	}
	[ $batal -eq 1 ] && { _kt_tutup; return 130; }
	_kt_kol "$ok ok" "$gagal failed" $'\033[32m'"$(_kt_waktu $(( SECONDS - t_all )))"$'\033[0m'
	_ac_row Result "$REPLY"
	_kt_tutup
	[ $gagal -eq 0 ]
}
