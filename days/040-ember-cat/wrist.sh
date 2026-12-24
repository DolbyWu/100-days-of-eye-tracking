#!/bin/bash
set -e
cd "$(dirname "$0")"
swiftc -O -emit-library -target arm64-apple-macos12.0 Tools/Hand.swift -o Assets/Plugins/libDay39Hand.dylib
codesign -fs - Assets/Plugins/libDay39Hand.dylib
"${UNITY:-/Applications/Unity/Hub/Editor/6000.3.23f1/Unity.app/Contents/MacOS/Unity}" -batchmode -quit -projectPath "$PWD" -executeMethod Make.Wrist -logFile /tmp/wristbuild.log
Build/Wrist.app/Contents/MacOS/"Ember Cat" -screen-fullscreen 0 -screen-width 1280 -screen-height 720 -test4 -logFile /tmp/wristplayer.log
