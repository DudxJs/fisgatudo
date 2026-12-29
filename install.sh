#!/usr/bin/env sh
# Instalador do FisgaTudo (Termux / Linux)
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/.fisgatudo"

if [ -n "$TERMUX_VERSION" ]; then
    BIN="$PREFIX/bin"
    pkg update -y
    pkg install -y python ffmpeg nodejs clang
    [ -d "$HOME/storage/downloads" ] || termux-setup-storage
else
    BIN="$HOME/.local/bin"
    command -v python3 >/dev/null || { echo "Instale o Python 3.10+ primeiro."; exit 1; }
    command -v ffmpeg >/dev/null || echo "AVISO: instale o ffmpeg (ex.: sudo apt install ffmpeg)"
    command -v deno >/dev/null || command -v node >/dev/null || echo "AVISO: instale Deno ou Node.js 22+ (YouTube)"
fi

PY="$(command -v python3 || command -v python)"
mkdir -p "$APP" "$BIN"
"$PY" -m venv "$APP/venv"
"$APP/venv/bin/python" -m pip install --disable-pip-version-check -U -r "$SRC/requirements.txt"
cp "$SRC/main.py" "$APP/main.py"
rm -rf "$APP/ordenacao"
cp -r "$SRC/ordenacao" "$APP/ordenacao"

cat > "$BIN/fisgatudo" <<WRAPPER
#!/usr/bin/env sh
exec "$APP/venv/bin/python" "$APP/main.py" "\$@"
WRAPPER
chmod +x "$BIN/fisgatudo"

echo "Pronto! Digite: fisgatudo"
case ":$PATH:" in
    *":$BIN:"*) ;;
    *) echo "Adicione ao PATH: export PATH=\"$BIN:\$PATH\"" ;;
esac
