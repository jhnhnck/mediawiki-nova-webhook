#!/bin/sh
# SPDX-License-Identifier: MIT
set -eu

test "${NOVA_PUBLISH_ENABLED:-false}" = true
test "${CI_COMMIT_REF_PROTECTED:-false}" = true
test "${CI_PIPELINE_SOURCE:-}" = push
test -n "${NOVA_SIGNING_KEY:-}"
test -f "$NOVA_SIGNING_KEY"
test -n "${NOVA_SIGNING_PUBLIC_KEY:-}"
test -f "$NOVA_SIGNING_PUBLIC_KEY"
test -n "${CI_JOB_TOKEN:-}"
test -n "${NOVA_PACKAGE_API_URL:-}"
test -n "${NOVA_PACKAGE_PROJECT_ID:-}"
test "$NOVA_PACKAGE_PROJECT_ID" != "$CI_PROJECT_ID"
case "${NOVA_PACKAGE_TOOLS_IMAGE:-}" in
    *"@sha256:"*) ;;
    *) printf '%s\n' 'Publication requires a tools image pinned by digest' >&2; exit 1 ;;
esac
if [ "$NOVA_PACKAGE_TOOLS_IMAGE" = docker:29-cli@sha256:34507eb5069d8be82c95dd3b6987d4250fd5fee49b82e2509b7d7a7030740d6d ]; then
    printf '%s\n' 'Configure the built package-tools image digest before publication' >&2
    exit 1
fi

python3 - <<'PY'
import os
from pathlib import Path
import sys
sys.path.insert(0, 'scripts/packaging')
import package
metadata = package.read_json(Path('.build/checked/package.json'))
package.require(metadata['source']['commit'] == os.environ['CI_COMMIT_SHA'], 'Checked source differs from CI commit')
package.require(metadata['pipeline']['id'] == int(os.environ['CI_PIPELINE_ID']), 'Checked pipeline differs from publishing pipeline')
tag = os.environ.get('CI_COMMIT_TAG')
if tag:
    package.require(metadata['kind'] == 'release' and metadata['source']['ref'] == tag, 'Checked release ref differs')
else:
    package.require(os.environ.get('CI_COMMIT_BRANCH') == 'REL1_46' and metadata['kind'] == 'snapshot'
                    and metadata['source']['ref'] == 'REL1_46', 'Checked snapshot ref differs')
PY

python3 scripts/packaging/package.py sign --directory .build/checked \
    --secret-key "$NOVA_SIGNING_KEY" --public-key "$NOVA_SIGNING_PUBLIC_KEY"

set -- python3 scripts/packaging/registry.py publish --directory .build/checked \
    --api-url "$NOVA_PACKAGE_API_URL" --project-id "$NOVA_PACKAGE_PROJECT_ID" --token-env CI_JOB_TOKEN \
    --public-key "$NOVA_SIGNING_PUBLIC_KEY" \
    --mediawiki "$(cat .build/checked/mediawiki-version.txt)" --php "$(cat .build/checked/php-version.txt)"
if [ -n "${CI_COMMIT_TAG:-}" ]; then
    set -- "$@" --announce-release --release-project-id "$CI_PROJECT_ID"
fi
"$@"
