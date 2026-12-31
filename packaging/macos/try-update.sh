#!/bin/bash
# Lets Sanderling.app update itself in /Applications: twice, by restarting and by quitting, and then
# back from a version that does not start.
#
#     packaging/macos/try-update.sh PROGRAMS REPORT
#
# PROGRAMS has sanderling-0.9.1, -0.9.2 and -0.9.3, built with SANDERLING_RELEASE and the feature
# test-updates, and sanderling-release with that feature. REPORT gets pictures of the screen.
# Removes Sanderling and its data of this user: only for machines that are thrown away afterwards.
set -u
[ "${CI:-}" = true ] || { echo "this removes Sanderling's data, so it only runs on a build machine"; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
programs=$1 report=$2 work=$(mktemp -d)
app=/Applications/Sanderling.app
data="$HOME/Library/Application Support/Sanderling"
chmod +x "$programs"/*

fail() {
    echo "FAILED: $1"
    state
    ls -laR "$data/updates" | head -60
    pgrep -fl anderling
    screencapture -x "$report/failed.png"
    log show --last 5m --style compact --predicate 'process == "sanderling" OR eventMessage CONTAINS "anderling"' > "$report/system.txt"
    exit 1
}
state() { tr -d '\n' < "$(ls "$data"/updates/*/state.json | head -1)"; echo; }
version() { "$app/Contents/MacOS/sanderling" --version | sed 's/.* //'; }
running() { pgrep -f "$app/Contents/MacOS/sanderling" > /dev/null; }
# until 90 "what it is waited for" command...
until_() {
    local left=$1 what=$2; shift 2
    until "$@"; do
        left=$((left - 1)); [ $left -gt 0 ] || fail "$what"
        sleep 1
    done
    echo "ok: $what"
}
stopped() { ! running; }
is() { [ "$(version)" = "$1" ]; }
has() { state | grep -q "$1"; }
waits() { ls -d "$data"/updates/*/next > /dev/null 2>&1; }

make_app() { # version, folder
    local to=$2/Sanderling.app
    rm -rf "$to"
    mkdir -p "$to/Contents/MacOS" "$to/Contents/Resources"
    cp "$programs/sanderling-$1" "$to/Contents/MacOS/sanderling"
    sed "s/0\.0\.0/$1/" "$here/Info.plist" > "$to/Contents/Info.plist"
    cp "$here/sanderling.icns" "$to/Contents/Resources/"
    cp -R "$here/../../lists" "$to/Contents/Resources/lists"
    codesign --force --options runtime --timestamp=none --sign - --entitlements "$here/entitlements.plist" "$to"
}
# The program asks for the password of its key in a terminal.
with_password() {
    python3 - "$@" <<'END'
import os, pty, sys
pid, fd = pty.fork()
if pid == 0:
    os.execv(sys.argv[1], sys.argv[1:])
seen = answered = 0
text = b""
while True:
    try:
        part = os.read(fd, 1000)
    except OSError:
        break
    if not part:
        break
    text += part
    asked = text.lower().count(b"password: ") + text.count(b"time): ")
    while answered < asked:
        os.write(fd, b"throwaway\n")
        answered += 1
print(text.decode())
sys.exit(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]))
END
}
announce() { # version
    make_app "$1" "$work/files"
    package=$work/site/sanderling-$1-macos-arm64.tar.zst
    "$programs/sanderling-release" pack "$work/files" "$package"
    "$programs/sanderling-release" announce "$1" 0.9.0 http://127.0.0.1:8123 "$package"
    with_password "$programs/sanderling-release" sign "$work/test.key" "$work/site/announcement.json" | tail -4
}
# Clicks at a place in the window that is given from its right and upper edge.
click() {
    osascript -e "tell application \"System Events\" to tell (first process whose name is \"sanderling\")
        set frontmost to true
        set {x, y} to position of window 1
        set {w, h} to size of window 1
        do shell script \"$work/click \" & (x + w - $1) & \" \" & (y + $2)
    end tell"
}
cat > "$work/click.swift" <<'END'
import CoreGraphics
import Foundation
let at = CGPoint(x: Double(CommandLine.arguments[1])!, y: Double(CommandLine.arguments[2])!)
for kind in [CGEventType.mouseMoved, .leftMouseDown, .leftMouseUp] {
    CGEvent(mouseEventSource: nil, mouseType: kind, mouseCursorPosition: at, mouseButton: .left)!.post(tap: .cghidEventTap)
    usleep(200_000)
}
END
swiftc -o "$work/click" "$work/click.swift" || exit 1

rm -rf "$app" "$data"
mkdir -p "$work/site" "$work/files"
echo '<title>One</title><h1>one' > "$work/site/1.html"
(cd "$work/site" && exec python3 -m http.server 8123 --bind 127.0.0.1) > "$report/requests.txt" 2>&1 &
trap 'kill %1' EXIT
with_password "$programs/sanderling-release" keygen "$work/test.key" | tail -2
# For apps that the system opens.
launchctl setenv SANDERLING_TEST_UPDATES http://127.0.0.1:8123/preview.txt
launchctl setenv SANDERLING_TEST_UPDATE_KEYS "$(sed -n 2p "$work/test.pub")"
launchctl setenv SANDERLING_USAGE 0

make_app 0.9.1 /Applications
announce 0.9.2
is 0.9.1 || fail "the first version"
open "$app" --args http://127.0.0.1:8123/1.html
until_ 150 "0.9.2 waits" waits
is 0.9.1 || fail "it was replaced while it runs"
sleep 3
# A page of another site gets a process of its own, from the old app.
"$app/Contents/MacOS/sanderling" http://localhost:8123/1.html
sleep 5
screencapture -x "$report/1-ready.png"
click 108 60
sleep 2
screencapture -x "$report/2-menu.png"
click 114 148
until_ 30 "0.9.2 is in place" is 0.9.2
until_ 30 "it runs again" running
sleep 14
screencapture -x "$report/3-restarted.png"
has '"is_proven": true' || fail "it did not start well"
ls "$data"/updates/*/previous > /dev/null 2>&1 && fail "the old one is still there"
[ "$(ls -A /Applications | grep -ci sanderling)" = 1 ] || fail "something was left next to the app"

announce 0.9.3
until_ 90 "0.9.3 waits" waits
osascript -e 'tell application id "com.sanderlingbrowser.Sanderling" to quit' || pkill -TERM -f "$app/Contents/MacOS/sanderling"
until_ 20 "it quits" stopped
until_ 5 "0.9.3 is in place" is 0.9.3
for round in 1 2 3; do
    open "$app"
    until_ 20 "start $round" has "\"tries\": $round"
    pkill -KILL -f "$app/Contents/MacOS/sanderling"
    until_ 10 "killed" stopped
    sleep 2
done
open "$app"
until_ 30 "it goes back to 0.9.2" is 0.9.2
sleep 14
running || fail "the old one does not run"
screencapture -x "$report/4-back.png"
has '"failed": "0.9.3"' || fail "it did not note which one failed"
codesign --verify --strict "$app" || fail "the signature"
sleep 60
waits && fail "it fetched the broken one again"
state
echo "All of it works."
