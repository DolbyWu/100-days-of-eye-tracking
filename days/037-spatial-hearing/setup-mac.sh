#!/bin/zsh
set -eu
cd "$(dirname "$0")"
swiftc -O scripts/hand_face.swift -o scripts/hand-face
app='Motion Ears.app'
mkdir -p "$app/Contents/MacOS"
swiftc -O MotionEars.swift -o "$app/Contents/MacOS/MotionEars"
codesign --force --sign - "$app"
