_ac_cari () {
	setopt local_options no_monitor null_glob local_traps
	trap '_cancelled; _kt_tutup; return 130' INT
	local url="" want="id" kat="" x work="" rc=0 t0=$SECONDS
	local -a r

	for x in "$@"; do
		case "${x:l}" in
			id|en) want="${x:l}" ;;
			http*) [ -n "$url" ] && { echo 'Cukup 1 link video per perintah'; return 1; }; url="$x" ;;
			*) echo "Tidak dikenal: $x"; return 1 ;;
		esac
	done

	_kt_judul "Transcript"
	if [ -z "$url" ]; then
		_ac_input "URL" "Tempel link YouTube lalu Enter" || { _cancelled; _kt_tutup; return 130; }
		url="$_AC_ANS"
	fi
	[ -n "$url" ] || { _kt_tutup; echo 'URL kosong'; return 1; }

	_linkvideo "$url"
	case $? in
		1) _kt_tutup; printf '\033[31m%s\033[0m\n' "Link harus diawali http(s)"; return 1 ;;
		2) _kt_tutup; printf '\033[31m%s\033[0m\n' "Ini link channel/playlist, butuh link satu video"; return 1 ;;
	esac
	[[ $url == *tiktok.com/* ]] && { _kt_tutup; printf '\033[31m%s\033[0m\n' "Transkrip khusus untuk link video YouTube"; return 1; }
	[ -f "$AC_DIR/cari/transkrip.py" ] || { _kt_tutup; echo "transkrip.py tidak ditemukan"; return 1; }

	_ac_pilih "Category" podcast komedi motivasi umum
	rc=$?
	[ $rc -eq 0 ] || { _cancelled; _kt_tutup; return 130; }
	kat="$REPLY"

	mkdir -p "$HOME/.cache" || { _kt_tutup; return 1; }
	work=$(mktemp -d "$HOME/.cache/transkrip.XXXXXX") || { _kt_tutup; return 1; }
	{
		_ac_spawn python "$AC_DIR/cari/transkrip.py" "$url" "$want" "$kat" > "$work/out" 2> "$work/err" &
		_ac_wait $! "Process"
		rc=$?
		[ $rc -eq 130 ] && { _cancelled; _kt_tutup; return 130; }
		if [ $rc -ne 0 ]; then
			_ac_row Process $'\033[31mFailed '"($(_kt_waktu $(( SECONDS - t0 ))))"$'\033[0m'
			_kt_tutup
			printf '\033[31m%s\033[0m\n' "$(tail -n 5 "$work/err")"
			return 1
		fi

		r=("${(@f)$(<"$work/out")}")
		_ac_potong "${r[2]}"
		_ac_row Title "$REPLY"
		_kt_kol "${r[4]} line" "${r[5]} heatmap" "${r[6]} comment"
		_ac_row Detail "$REPLY"
		_kt_kol "${r[1]:t}" "Done "$'\033[32m'"$(_kt_waktu $(( SECONDS - t0 )))"$'\033[0m'
		_ac_row File "$REPLY"

		if [ -s "${r[1]}" ]; then
			if ! command -v termux-clipboard-set >/dev/null 2>&1; then
				_ac_row Clipboard $'\033[33mtermux-clipboard-set not found\033[0m'
			elif [ "$(wc -c < "${r[1]}" 2>/dev/null || echo 0)" -gt 450000 ]; then
				_ac_row Clipboard $'\033[33mtoo big, open '"${r[1]:t}"$'\033[0m'
			elif ! timeout 5 termux-clipboard-set < "${r[1]}" 2>/dev/null; then
				_ac_row Clipboard $'\033[33mcopy failed, open '"${r[1]:t}"$'\033[0m'
			fi
		fi
		_kt_tutup
	} always {
		rm -rf -- "$work"
	}
}
