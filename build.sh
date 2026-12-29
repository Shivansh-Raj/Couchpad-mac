#!/bin/sh
# Builds dist/Couchpad.app. Needs: .venv/bin/pip install -r requirements.txt pyinstaller
set -e
cd "$(dirname "$0")"
.venv/bin/python - <<'PY'
# the app icon: the page's one, with the rounded corners and the margin macOS icons have
from pathlib import Path
from PIL import Image, ImageDraw
Path("build").mkdir(exist_ok=True)
S = 1024
art = Image.open("icon.png").convert("RGB").resize((824, 824), Image.LANCZOS)
mask = Image.new("L", (824 * 4, 824 * 4), 0)
ImageDraw.Draw(mask).rounded_rectangle((0, 0, 824 * 4 - 1, 824 * 4 - 1), 185 * 4, fill=255)
out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
out.paste(art, (100, 100), mask.resize((824, 824), Image.LANCZOS))
out.save("build/Couchpad.icns")
PY
.venv/bin/pyinstaller --noconfirm --log-level WARN Couchpad.spec
# With a certificate of your own called "Couchpad Local", macOS keeps the app's permissions from one build to the next
if security find-certificate -c "Couchpad Local" >/dev/null 2>&1; then
    codesign --force --deep --sign "Couchpad Local" dist/Couchpad.app
fi
codesign --verify --strict dist/Couchpad.app
echo "Built dist/Couchpad.app"
