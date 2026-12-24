#!/bin/bash
set -e
cd "$(dirname "$0")"
./fetch-asset.sh
swiftc -O -emit-library -target arm64-apple-macos12.0 Tools/Hand.swift -o Assets/Plugins/libDay39Hand.dylib
codesign -fs - Assets/Plugins/libDay39Hand.dylib
/Applications/Unity/Hub/Editor/6000.3.23f1/Unity.app/Contents/MacOS/Unity -batchmode -quit -projectPath "$PWD" -executeMethod Make.Azure -logFile /tmp/azurebuild.log
Build/Azure.app/Contents/MacOS/* -screen-fullscreen 0 -screen-width 1280 -screen-height 720 -test4 -logFile /tmp/azureplayer.log
