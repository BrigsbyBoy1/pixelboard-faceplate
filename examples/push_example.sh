#!/bin/sh
# Push a frame to the Pixel Board bridge and check its health.
#
# Usage:
#   PIXELBOARD_BRIDGE=http://<your-pi-address>:8642 ./push_example.sh frame.gif
# Run it on the Pi itself and the default (127.0.0.1) works as-is.
set -eu

BRIDGE="${PIXELBOARD_BRIDGE:-http://127.0.0.1:8642}"
FRAME="${1:?usage: push_example.sh <frame.gif|frame.png>}"

case "$FRAME" in
  *.png) CT="image/png" ;;
  *)     CT="image/gif" ;;
esac

echo "health before:"
curl -s "$BRIDGE/health"
echo
echo "pushing $FRAME ..."
curl -s -X POST -H "Content-Type: $CT" --data-binary "@$FRAME" "$BRIDGE/show"
echo
echo "health after:"
curl -s "$BRIDGE/health"
echo
