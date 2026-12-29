#!/bin/zsh
# Mirror an iCloud Photos album into photos/icloud/ (adds new photos, removes deleted ones).
set -euo pipefail
ROOT="${0:A:h:h}"
ALBUM="${1:-Photo Frame}"
exec "$ROOT/.venv/bin/osxphotos" export "$ROOT/photos/icloud" \
  --album "$ALBUM" --only-photos --update --cleanup \
  --skip-original-if-edited --convert-to-jpeg --download-missing \
  --filename "{created.strftime,%Y%m%d-%H%M%S}-{original_name}" --no-progress
