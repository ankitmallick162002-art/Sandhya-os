#!/usr/bin/env bash
# Puts one built file on the "desktop-latest" GitHub Release, making the release first if needed.
# The website links to https://github.com/<owner>/<repo>/releases/latest/download/<file name>.
set -euo pipefail
file="$1"
tag="${RELEASE_TAG:-desktop-latest}"
notes="Download Sandhya OS:
- Windows 10 or 11: Sandhya-OS-Setup.exe
- Mac with an Apple chip (M1 and newer): Sandhya-OS-Mac-AppleSilicon.dmg
- Mac with an Intel chip: Sandhya-OS-Mac-Intel.dmg

Built from ${GITHUB_SHA:-this commit}."
for attempt in 1 2 3; do
  if gh release view "$tag" >/dev/null 2>&1 || gh release create "$tag" --title "Sandhya OS desktop app" --notes "$notes" --target "${GITHUB_SHA}" --latest; then
    break
  fi
  sleep $((attempt * 5))  # another build may be making the release at the same moment
done
gh release upload "$tag" "$file" --clobber
echo "Published $(basename "$file") to release $tag"
