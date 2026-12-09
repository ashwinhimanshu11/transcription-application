#!/bin/bash
# macOS double-click launcher (browser mode). First time: right-click > Open.
cd "$(dirname "$0")"
./backend/gts-backend --port 8765 --open-browser
