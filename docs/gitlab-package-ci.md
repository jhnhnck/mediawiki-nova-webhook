# GitLab package CI

The pipeline in .gitlab-ci.yml implements the [package contract](mediawiki-extension-package-contract.md). Verification is enabled; publishing defaults to disabled. The [plan](plans/gitlab-extension-packages/plan.md) distinguishes local test results from live runner/registry verification.

## runner and checks

The `verify` job requires a runner tagged `docker`. The checked-in connection uses a job-local Docker-in-Docker service on port 2375, with no host port publication. It needs the runner's existing support for privileged DinD. The first job runs docker info and docker compose version. If the configured runner instead supplies a host socket, remove the DinD service and set DOCKER_HOST to that socket; use the same Compose isolation rules. These are connection choices, not runner installation instructions. GitLab documents the [Docker connection options](https://docs.gitlab.com/ci/docker/using_docker_build/).

The verify job runs package tests, source integration tests, Composer checks/Phan, reproducibility/signature checks with a disposable key, and archive-only MediaWiki tests. No production signing key is required. Eligible release tags and REL1_46 snapshots then produce the checked archive and metadata as seven-day job artifacts. Publishing uses those exact archive bytes rather than rebuilding. Wiki build mode never selects the extension version.

Compose names include project, pipeline, and job IDs. Tests copy their input through Docker build contexts, so the daemon does not need host bind access to the runner's checkout. after_script removes only those named projects. Core and Composer installation still follow the existing development fixture; the logs record the actual core/PHP versions, and the verifier uses them rather than assuming a moving branch version.

## distribution project

Keep NovaWebhook source, release tags, GitLab releases and the tools image in project 12. Store generic packages in [pkgs/mediawiki-extensions](https://gitlab.xffxe4.lol/pkgs/mediawiki-extensions), project 17. Use ID 17 for both CI and wiki downloads.

1. For anonymous downloads, keep the `pkgs` group and distribution project public and enable the project Package Registry for everyone. The tools image stays in the existing Container Registry.
2. In the group, open Settings > Packages and registries. In Duplicate packages, disable Allow duplicates for Generic and clear exceptions that match NovaWebhook. This applies throughout the group. See [GitLab duplicate settings](https://docs.gitlab.com/user/packages/generic_packages/#disable-publishing-duplicate-package-names).
3. In the distribution project, open Settings > CI/CD > Job token permissions. Add only `jhn/mediawiki-nova-webook` to the [job token allowlist](https://docs.gitlab.com/ci/jobs/ci_job_token/). If using [fine-grained permissions](https://docs.gitlab.com/ci/jobs/fine_grained_permissions/), grant package reads and writes (READ_PACKAGES and ADMIN_PACKAGES). The user running the job needs permission to publish in the destination.
4. In NovaWebhook, set `NOVA_PACKAGE_PROJECT_ID` to `17` as a protected variable scoped to all environments. The runner and wiki builder need HTTPS access to the internal GitLab API. Anonymous access here means no GitLab token within the reachable network.
5. With publishing disabled, start a new web pipeline on protected `REL1_46`. After verification, run the optional manual `registry-probe` job. Check the job itself for success. It signs the checked snapshot with a temporary key, publishes it, attempts an identical duplicate upload and verifies an anonymous download. It has no production signing environment. Never pin this snapshot for a wiki. Use a new pipeline for another attempt because the key is discarded.

## tools and signing setup

Build .dev/package-tools.Dockerfile, store the resulting image in your chosen image registry, and set NOVA_PACKAGE_TOOLS_IMAGE to its immutable image digest. Use that same digest for verification and publication. This image contains Python, Git, zstd, minisign, Docker CLI, and Compose. Archive construction has no third-party Python dependencies. The default Docker CLI image can bootstrap tools for check-only pipelines, but the publisher refuses that bootstrap image. Record tool versions with each build; retain the tool image for reproducibility. Building or pushing the tools image is a separate operator action from this local implementation.

Configure these GitLab variables and protections before enabling publication:

| setting | required value |
| --- | --- |
| NOVA_PACKAGE_PROJECT_ID | `17` for `pkgs/mediawiki-extensions` |
| NOVA_PACKAGE_API_URL | Defaults to https://gitlab.auroch-vector.ts.net/api/v4 for package operations and source release API requests |
| NOVA_PACKAGE_TOOLS_IMAGE | Built tools image pinned as image@sha256:digest |
| NOVA_SIGNING_KEY_B64 | Protected, masked **variable** with expansion disabled. Encode the entire unencrypted CI key file as one Base64 line |
| NOVA_SIGNING_PUBLIC_KEY | Protected **file** variable containing the corresponding public key |
| Signing variable environment scope | package-publish; verify jobs have no such environment |
| NOVA_PUBLISH_ENABLED | false until the registry/key probes pass; true enables manual publish jobs |
| Protected refs | REL1_46 and the intended v* release tag pattern |
| Registry duplicate filenames | Disabled; verify rejection on this actual instance |

The key's public half must also reach consumers through their independently reviewed trust configuration. Do not generate a production key in a pipeline or copy a host key without authorization. The implementation uses minisign's noninteractive unencrypted-key mode; encrypted keys need an explicitly chosen secret-decryption setup before use. GitLab explains [file and protected variables](https://docs.gitlab.com/ci/variables/).

The publish job is manual, accepts only push pipelines on the nominated protected refs, and uses the package-publish environment with action prepare. It does not deploy a wiki. Keep signing variables environment-scoped, protected, and unavailable to merge request jobs. It requires a prior successful verify job and checked metadata matching its exact commit, pipeline, kind, and ref. One resource group serializes publication. A release tag must be v<committed extension version>; neither scripts nor jobs create source commits or tags.

## masked signing key

On a trusted workstation, encode the complete CI key file, including its comment and original line break. On Wayland with `wl-copy` installed, copy the value directly to the clipboard.

```sh
base64 < "$HOME/.minisign/minisign-ci.key" | tr -d '\r\n' | wl-copy
```

Paste into `NOVA_SIGNING_KEY_B64` in the source project. Choose type Variable, masked visibility, protected access, scope `package-publish` and disable expansion. Clear the clipboard after pasting. Base64 is reversible. Treat the encoded value as a private key and keep both forms out of logs and artifacts. Leave `NOVA_SIGNING_PUBLIC_KEY` as a file variable with the complete matching public key.

The publisher decodes the value into a private temporary file and removes it after signing, before upload. If the variable is absent, the publisher accepts the older `NOVA_SIGNING_KEY` file variable containing the original two lines. An empty or malformed Base64 variable stops publication even when the legacy variable exists.

A retry uses the original commit's scripts. The original `v4.0.0` tag requires the legacy file variable. Use a new protected push containing `ci_sign.py` to test masked signing. Signing and local verification run before any upload.

## registry proof and recovery

Before production publication, authorize a disposable snapshot version on the distribution project and prove actual upload/download, snapshot naming, duplicate rejection, and anonymous reads or the intended private read-token flow. Use a temporary test key and unreferenced version for the probe, keeping production signing variables disabled. Run the package and registry regression tests against the chosen tools image first. The local in-memory registry tests do not establish actual GitLab behavior.

The publisher uses CI_JOB_TOKEN and the [Generic Package Registry endpoints](https://docs.gitlab.com/user/packages/generic_packages/). It uploads archive, archive signature, metadata signature, then package.json as the completion marker; it downloads and verifies the completed package before creating release links. Snapshots get no release announcement. Four-file publication is not an atomic server transaction.

Retry the same job with its original verify artifacts after interruption. Already present archive bytes must match; existing signatures must verify the intended original contents. A partial metadata signature from a different provenance cannot be overwritten; recover using the original artifacts. A complete matching release reuses the original signed metadata, including its original pipeline URL. A conflicting version fails without deleting or replacing remote data. Failed read-back leaves the version unannounced for investigation. Do not delete an active version to make a pipeline green.

Retain every package and tool image referenced by an active or rollback wiki build. Maintain an inventory of those pins before configuring snapshot cleanup. Changing the source version requires a deliberate source commit/tag; the former host-calendar version manager is not invoked.

## wiki consumption

Copy `scripts/packaging/package.py` and `registry.py` into the wiki build tools at a reviewed revision. Install Python, `zstd` and `minisign`, and the trusted public key in the build stage. Save the following configuration as `build/NovaWebhook.track.json`.

```json
{
  "extension": "NovaWebhook",
  "package_name": "novawebhook",
  "major": 4,
  "repository": "https://gitlab.xffxe4.lol/jhn/mediawiki-nova-webook"
}
```

Run this step fresh on each build so a cached image layer cannot hide new releases. The [selection rules](mediawiki-extension-package-contract.md#automatic-minor-and-patch-updates) follow stable `4.x` releases. The builder needs Tailscale access to project 17.

```sh
python3 build/extension-packages/registry.py fetch \
    --api-url https://gitlab.auroch-vector.ts.net/api/v4 --project-id 17 \
    --track build/NovaWebhook.track.json --public-key build/keys/extension-packages.pub \
    --mediawiki 1.46.3 --php 8.4.28 \
    --destination /verified/NovaWebhook --provenance /verified/NovaWebhook.package.json \
    --resolved-pin /verified/NovaWebhook.pin.json
```

Save the generated pin with the build artifacts. For rollback or an exact rebuild, restore a known-good pin and replace `--track build/NovaWebhook.track.json` with `--pin build/NovaWebhook.pin.json` in the same command. This skips discovery and verifies the exact version, source commit and archive digest. Resume `--track` for automatic updates.

Use the actual target versions. Private downloads add --token-env and --token-header DEPLOY-TOKEN; pass the read_package_registry token through a BuildKit secret mount in that single build step. The tool refuses redirects and credential-bearing URLs. Copy only /verified/NovaWebhook and its provenance into the final image, then use wfLoadExtension('NovaWebhook') once and run the wiki's smoke checks. Other extensions substitute project/package identity, source repository, tracked major, compatibility requirements, install root, and key. The reference verifier's supported constraint syntax is documented in the [local workflow](extension-package-workflow.md).

Keep the previous verified pin for rollback. The existing local publisher and old download service must remain until an actual consuming wiki build and rollback supply the phase 2 evidence. No external wiki has been changed by adding this CI configuration.
