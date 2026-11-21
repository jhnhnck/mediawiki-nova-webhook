# Extension package workflow

The [contract](mediawiki-extension-package-contract.md) defines the interface. The tools use Python 3.11 or later, Git, zstd, and minisign. Python is a build dependency only. The runtime allowlist and snapshot branch are committed in scripts/packaging/runtime.json. NovaWebhook ships composer.json to make its PHP requirement verifiable without development dependencies.

## local proof

Run the package regression suite:

```sh
python3 -m unittest discover -s tests/packaging -p 'test_*.py' -v
```

Create a disposable key for local testing. Never use it for published packages. Signing requires an unencrypted key file and never prompts; production CI must obtain its protected key through separate secret setup.

After committing the build inputs, the reproducibility helper creates two archives, signs with a temporary key, verifies, installs, and removes the secret key:

```sh
python3 scripts/packaging/local_proof.py --output .build/local-proof \
    --destination .build/package-install/NovaWebhook --mediawiki 1.46.3 --php 8.4.28
```

Use new output/destination paths for another run. The helper labels its provenance as local test data. For individual build steps, substitute the real pipeline ID and URL in CI:

```sh
mkdir -p .build
minisign -G -W -p .build/test.pub -s .build/test.secret
python3 scripts/packaging/package.py build --kind snapshot --ref REL1_46 \
    --pipeline-id 1 --pipeline-url https://example.test/pipelines/1 --output .build/package
python3 scripts/packaging/package.py sign --directory .build/package \
    --secret-key .build/test.secret --public-key .build/test.pub
```

Output must be a new directory. Build reads the allowlist and files from the selected committed revision, ignoring working-tree files. Releases use `--kind release --ref v4.0.0` and require that existing tag to match the manifest version and packaged commit. The tool never creates tags, commits, or version bumps.

The wiki maintains an independently reviewed reference, for example:

```json
{
  "extension": "NovaWebhook",
  "package_name": "novawebhook",
  "package_version": "snapshot-1-g0123456789ab",
  "repository": "https://gitlab.xffxe4.lol/jhn/mediawiki-nova-webook",
  "commit": "0123456789abcdef0123456789abcdef01234567",
  "sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
}
```

Replace these placeholders with reviewed build outputs and save as .build/reference.json for the local proof. A consumer keeps its reference and trusted public key in the wiki repository, with registry base/project ID in its build inputs. Do not derive a consumer's trusted pin from freshly downloaded unverified metadata.

```sh
python3 scripts/packaging/package.py verify --directory .build/package \
    --public-key .build/test.pub --pin .build/reference.json \
    --mediawiki 1.46.3 --php 8.4.28 --destination .build/package-install/NovaWebhook
docker compose --project-name nova-package-proof \
    --file .dev/docker-compose.yml --file .dev/package-compose.yml \
    run --build --rm job-tests
docker compose --project-name nova-package-proof \
    --file .dev/docker-compose.yml --file .dev/package-compose.yml down
```

Supply the target image's actual MediaWiki and PHP versions. The reference verifier accepts numeric release versions and `>= x.y.z` floors. It rejects unsupported expressions rather than guessing; another extension needing richer constraints must supply a compatible evaluator before adoption. It checks signatures, identity, source, pinned digest, requirements, member safety, and shipped manifest/Composer requirements before installing into a new directory. Installation stages in the same filesystem before renaming the verified tree into place.

The package test target inherits a clean MediaWiki base and copies only the verified runtime into extensions/NovaWebhook. Smoke tests and HTTP doubles live outside the extension. It verifies registration and a real edit's structured webhook payload without contacting Discord. The normal target still tests the checkout. Explicit Compose project names override the local default; concurrent jobs need unique names.

Record Python, zstd, minisign versions, source commit, digest, size, and build/install duration with proof results. Identical source and tool inputs must produce identical archive bytes. CI must pin the selected tools image by digest before production publication; compression upgrades can change bytes and must not overwrite existing versions.

## adoption status

See [GitLab package CI](gitlab-package-ci.md) for runner connection, signing variables, publication recovery, and pinned registry consumption.

The [plan](plans/gitlab-extension-packages/plan.md) tracks verified progress. The old publisher remains available until the consuming wiki adopts a registry package and demonstrates rollback. These commands exercise local packaging; they do not publish or edit another repository.
