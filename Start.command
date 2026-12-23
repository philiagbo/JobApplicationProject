#!/bin/bash
# The macOS twin of Start.bat: double-click it in Finder.
cd "$(dirname "$0")" || exit 1

fail() {
    echo
    printf '%s\n' "$@"
    echo
    read -r -p "Press Enter to close this window." _
    exit 1
}

[ -f api/app.py ] || fail "Job Helper cannot find its files. Keep Start.command in the Job Helper folder, next to the api folder."

# ponytail: only python3 on PATH is probed; add explicit /usr/local/bin and /opt/homebrew/bin paths if a Mac's Terminal PATH ever misses them.
if ! python3 -c "import sys; sys.exit(sys.version_info < (3, 9))" </dev/null >/dev/null 2>&1; then
    open "https://www.python.org/downloads/macos/"
    fail "Python is not installed (Job Helper needs Python 3.9 or newer)." \
        "1. In the web page that just opened, download the macOS installer for the latest Python 3." \
        "2. Open the downloaded file and click Continue until the installation is finished." \
        "3. Double-click Start.command again." \
        "If a box offered to install the command line developer tools, clicking Install there works too."
fi

VPY=".venv/bin/python"
if [ -d .venv ] && ! "$VPY" -c pass </dev/null >/dev/null 2>&1; then
    rm -rf .venv
fi
if [ ! -x "$VPY" ]; then
    echo "Setting up Job Helper for the first time. This can take a few minutes."
    python3 -m venv .venv || fail "Could not set up Job Helper in this folder. Move the folder somewhere you can write to, like Documents, and try again."
fi

if ! cmp -s api/requirements.txt .venv/requirements.done; then
    echo "Installing what Job Helper needs. Keep this window open."
    "$VPY" -m pip install --disable-pip-version-check -r api/requirements.txt || fail "Could not install what Job Helper needs. Check your internet and try again."
    cp api/requirements.txt .venv/requirements.done
fi

# Python from python.org has no root certificates until its "Install Certificates" script is run, so every https and Gmail
# connection fails; use the list macOS keeps instead. Certificates are still checked.
if [ -z "$SSL_CERT_FILE" ] && [ -f /etc/ssl/cert.pem ] \
    && ! "$VPY" -c "import ssl, sys; sys.exit(not ssl.create_default_context().get_ca_certs())" </dev/null >/dev/null 2>&1; then
    export SSL_CERT_FILE=/etc/ssl/cert.pem
fi

echo
echo "Job Helper is starting. Your browser will open in a moment."
echo "Close this window to stop Job Helper."
echo
# ponytail: a second start (already running) leaves this Terminal window at [Process completed]; close it with osascript if that ever confuses the person.
JOBHELPER_OPEN=1 "$VPY" api/app.py || fail "Job Helper stopped because of a problem. Read the message above." \
    "If it mentions port 8765, another program is using it, or Job Helper is already open in another window."
