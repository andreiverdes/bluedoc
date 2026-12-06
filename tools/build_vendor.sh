#!/usr/bin/env bash
# Rebuild bluedoc's HorizonUI vendor (skills/bluedoc/assets/vendor/horizon-ui) from a HorizonUI checkout:
#   tools/build_vendor.sh /path/to/horizon-ui [vendor dir]
# The checkout needs its node_modules installed (npm ci); it is only read. Writes horizon-ui.js, horizon-ui.css,
# LICENSE, NOTICE, licenses/, THIRD_PARTY_NOTICES.md and VERSION; react.js is pinned separately and kept. The same
# checkout always gives byte-identical files.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
[ $# -ge 1 ] || { echo "usage: $0 <horizon-ui checkout> [vendor dir]" >&2; exit 2; }
checkout="$1"
out="${2:-$here/../skills/bluedoc/assets/vendor/horizon-ui}"
[ -d "$checkout/node_modules" ] || { echo "$checkout has no node_modules: run npm ci there first" >&2; exit 2; }
[ -f "$out/react.js" ] || { echo "$out is not the vendor dir (no react.js)" >&2; exit 2; }
exec node "$here/build_vendor.mjs" "$checkout" "$out"
