#!/usr/bin/env bash
# Semaphore task body for template `build-test-image`: build one library image, then put the new images.yml on a branch
# for review. Env: PROJECT (survey variable), the builder env of builder/live.py, REPO_DIR (checkout of this repo).
# Never touches main; never prints a token. A refused build exits 2 and changes nothing.
set -Eeuo pipefail
: "${PROJECT:?}" "${REPO_DIR:?}"
export PATH="$HOME/.local/bin:$PATH"   # the aws CLI on Hermes is a per-user install; a task shell is not a login shell
cd "$REPO_DIR"
git fetch -q origin stc-01-test-broker
git checkout -q -B "images/$PROJECT" origin/stc-01-test-broker
python3 -m builder build "$PROJECT"
if git diff --quiet -- config/images.yml; then echo "no change to config/images.yml"; exit 0; fi
git add config/images.yml
git -c user.name=lab-image-builder -c user.email=lab-image-builder@users.noreply.github.com \
  commit -q -m "images: $PROJECT $(python3 -c "import yaml;print(yaml.safe_load(open('config/images.yml'))['images']['$PROJECT']['file'])")"
git push -q origin "HEAD:refs/heads/images/$PROJECT"
echo "pushed images/$PROJECT; merge it to record the new image"
