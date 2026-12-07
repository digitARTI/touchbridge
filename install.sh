#!/bin/sh
# Installs Touchbridge for this user and puts an icon on the Desktop. No administrator rights.
# Run it again to update.
set -eu

# Everything is inside a function: a download cut in half must not run half a script.
install_touchbridge() {
    source_url="${TOUCHBRIDGE_SOURCE:-https://github.com/digitARTI/touchbridge/archive/refs/heads/main.zip}"
    folder="${TOUCHBRIDGE_FOLDER:-$HOME/Desktop}"

    # uv downloads the right Python by itself: https://docs.astral.sh/uv/
    uv="$(command -v uv || true)"
    if [ -z "$uv" ] && [ -x "$HOME/.local/bin/uv" ]; then
        uv="$HOME/.local/bin/uv"
    fi
    if [ -z "$uv" ]; then
        echo "Scarico uv (da astral.sh)..."
        curl -LsSf https://astral.sh/uv/install.sh | UV_NO_MODIFY_PATH=1 sh
        uv="$HOME/.local/bin/uv"
    fi

    echo "Installo Touchbridge: la prima volta serve qualche minuto..."
    # The icon uses the full path: this only silences uv's warning about it.
    PATH="$HOME/.local/bin:$PATH"
    "$uv" tool install --force --reinstall --python 3.12 "$source_url"
    program="$("$uv" tool dir --bin)/touchbridge"

    mkdir -p "$folder"
    icon="$folder/Touchbridge.command"
    # Written here, not downloaded, so macOS opens it without warnings.
    printf '#!/bin/sh\nexec "%s" "$@"\n' "$program" > "$icon"
    chmod +x "$icon"

    echo
    echo "Fatto. Apri Touchbridge con un doppio clic su: $icon"
    echo "La prima volta consenti l'Accessibilita al Terminale:"
    echo "  Impostazioni di Sistema > Privacy e sicurezza > Accessibilita"
}

install_touchbridge
