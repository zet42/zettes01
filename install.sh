R="$(cd "$(dirname "$0")" && pwd)"
[ "$R" = "$HOME/clipper" ] || { echo "Clone harus di ~/clipper"; exit 1; }
pkg update -y && pkg install -y x11-repo && pkg update -y || exit 1
pkg install -y zsh git python ffmpeg termux-api python-numpy python-pillow opencv-python || exit 1
python -m pip install -U "yt-dlp[default]" google-api-python-client google-auth-oauthlib || exit 1
command -v node >/dev/null || pkg install -y nodejs || exit 1
mkdir -p "$HOME/.config/yt-dlp"
grep -qF -- '--js-runtimes node' "$HOME/.config/yt-dlp/config" 2>/dev/null || printf '\n--js-runtimes node\n' >> "$HOME/.config/yt-dlp/config"
[ -d "$HOME/storage/shared" ] || termux-setup-storage
grep -qF 'source ~/clipper/ac.zsh' "$HOME/.zshrc" 2>/dev/null || printf '\nsource ~/clipper/ac.zsh\n' >> "$HOME/.zshrc"
K="$R/secretkey/.groq_key"
if [ -s "$K" ]; then :; else
  printf 'GROQ API key (Enter = lewati): '
  read -rs key; echo
  [ -n "$key" ] && { mkdir -p "$R/secretkey"; printf '%s\n' "$key" > "$K"; chmod 600 "$K"; }
fi
python -c 'import cv2, numpy, PIL, googleapiclient, google_auth_oauthlib' || exit 1
[ -f "$R/edit/facetrack/face_detection_yunet_2026may.onnx" ] || { echo "Model wajah tidak ada"; exit 1; }
chsh -s zsh
echo "Beres. Tutup Termux, buka lagi, ketik: ac"
