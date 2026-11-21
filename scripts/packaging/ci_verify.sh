#!/bin/sh
# SPDX-License-Identifier: MIT
set -eu

test -n "${CI_PROJECT_ID:-}"
test -n "${CI_PIPELINE_ID:-}"
test -n "${CI_JOB_ID:-}"
test -n "${CI_COMMIT_SHA:-}"
test "$(git rev-parse HEAD)" = "$CI_COMMIT_SHA"

mkdir -p .build
{ python3 --version; zstd --version; minisign -v; docker version; apk info -v; } > .build/tool-versions.txt
python3 -m unittest discover -s tests/packaging -p 'test_*.py' -v

source_project="nw-${CI_PROJECT_ID}-${CI_PIPELINE_ID}-${CI_JOB_ID}-source"
archive_project="nw-${CI_PROJECT_ID}-${CI_PIPELINE_ID}-${CI_JOB_ID}-archive"
docker compose -p "$source_project" -f .dev/docker-compose.yml run --build --quiet-build --rm job-tests
docker compose -p "$source_project" -f .dev/docker-compose.yml -f .dev/check-compose.yml run --build --quiet-build --rm --no-deps job-tests

mediawiki_version="$(docker compose -p "$source_project" -f .dev/docker-compose.yml run --rm --no-deps --entrypoint php job-tests -r 'require "/app/mediawiki/vendor/autoload.php"; require "/app/mediawiki/includes/AutoLoader.php"; require "/app/mediawiki/includes/Defines.php"; echo MW_VERSION;')"
php_version="$(docker compose -p "$source_project" -f .dev/docker-compose.yml run --rm --no-deps --entrypoint php job-tests -r 'echo PHP_VERSION;')"
python3 scripts/packaging/local_proof.py --output .build/local-proof \
    --destination .build/package-install/NovaWebhook --mediawiki "$mediawiki_version" --php "$php_version"
docker compose -p "$archive_project" -f .dev/docker-compose.yml -f .dev/package-compose.yml run --build --quiet-build --rm job-tests

kind=snapshot
ref=REL1_46
if [ -n "${CI_COMMIT_TAG:-}" ]; then
    kind=release
    ref="$CI_COMMIT_TAG"
fi
if [ "${CI_COMMIT_BRANCH:-}" = REL1_46 ] || [ "$kind" = release ]; then
    python3 scripts/packaging/package.py build --commit "$CI_COMMIT_SHA" --kind "$kind" --ref "$ref" \
        --pipeline-id "$CI_PIPELINE_ID" --pipeline-url "$CI_PIPELINE_URL" --output .build/checked
    cmp .build/local-proof/package/NovaWebhook.tar.zst .build/checked/NovaWebhook.tar.zst
    printf '%s\n' "$mediawiki_version" > .build/checked/mediawiki-version.txt
    printf '%s\n' "$php_version" > .build/checked/php-version.txt
fi
