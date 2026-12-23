# MediaWiki extension package contract

**Contract version 1** defines how extension repositories publish signed GitLab generic packages and how wiki builds verify and install them. The [CI setup guide](gitlab-package-ci.md) covers configuration and recovery. The [migration plan](plans/gitlab-extension-packages/plan.md) tracks production publication and wiki adoption.

## NovaWebhook distribution

| Setting | Value |
| --- | --- |
| Source, tags, pipelines and GitLab releases | [jhn/mediawiki-nova-webook](https://gitlab.xffxe4.lol/jhn/mediawiki-nova-webook), project `12` |
| Generic Package Registry | [pkgs/mediawiki-extensions](https://gitlab.xffxe4.lol/pkgs/mediawiki-extensions), project `17` |
| API base for the runner and wiki builder | `https://gitlab.auroch-vector.ts.net/api/v4` over Tailscale |
| Anonymous reads | No GitLab token required from a builder with network access to that endpoint |
| Production Minisign key ID | `A48A22C26E4034B8` |
| Snapshot branch | `REL1_46` |

**Release status.** The manifest declares `4.0.0`. Production publication is pending. Wait for the signed release before pinning it in the wiki.

[Pipeline 12, job 40](https://gitlab.xffxe4.lol/jhn/mediawiki-nova-webook/-/jobs/40) published `snapshot-12-ge1d2e1e7739b` from project 12 to project 17. GitLab rejected a duplicate filename. The job downloaded all four files anonymously and verified both signatures, the archive digest and extraction. **This snapshot used a disposable key. Never pin it for a wiki.**

## identities and versions

See the [reference workflow](extension-package-workflow.md) for local build, signing, verification, and clean MediaWiki proof commands.

| identity | meaning | NovaWebhook example |
| --- | --- | --- |
| source repository | Canonical project URL | `https://gitlab.xffxe4.lol/jhn/mediawiki-nova-webook` |
| package name | Stable registry identifier, independent of repository slug | `novawebhook` |
| extension name | Installed directory and MediaWiki loading identity | `NovaWebhook` |
| extension version | Committed extension.json version | `4.0.0` |
| package version | Immutable registry version identifying a release or snapshot | `4.0.0` |
| source revision | Full Git commit ID whose source was built | Commit selected by the pipeline |

A release tag is `v<extension-version>`, such as `v4.0.0`. The tag must match the committed manifest. Publishing must preserve the version and commit selected by the tag. Snapshots use `snapshot-<pipeline-id>-g<first-12-commit-hex-digits>` and retain the extension version in extension.json. Snapshot metadata records the source branch.

Package versions are immutable. Pin the package version, full source commit ID and archive SHA-256 together. Resolve any release discovery before building. The wiki's dev/prod image mode does not select an extension version.

## package contents

Each package version contains four files:

| file | purpose |
| --- | --- |
| `<ExtensionName>.tar.zst` | Installable runtime tree |
| `<ExtensionName>.tar.zst.minisig` | Minisign signature over the exact compressed archive |
| `package.json` | Contract identity, compatibility, provenance, and archive digest |
| `package.json.minisig` | Minisign signature over the exact metadata bytes |

The archive has exactly one root directory, `<ExtensionName>/`, containing extension.json, license notices, PHP/runtime code, localization, required assets, and any required runtime dependencies. Each producer declares its runtime file allowlist. For a frontend extension, compiled assets are included; a consuming wiki does not need the producer's development toolchain. Vendor dependencies are included only when required at runtime and built from the producer's declared dependency locks; they are not universally excluded just because NovaWebhook has none to ship.

Git internals, credentials, local settings, tests, caches, development dependency trees, publishing scripts, and internal plan records are excluded. Paths are relative to the single root, with regular files and directories only; absolute paths, parent traversal, symlinks, hard links, and special files are outside this contract. Preserve needed runtime permissions while normalizing ownership, archive ordering, and modification times. Given the same source and pinned build inputs, rebuilding must produce the same archive digest; signature bytes and CI provenance need not be identical across independent pipelines.

## signed metadata

This is a shape example. Replace the example commit, digest, and pipeline ID with the actual values; do not publish placeholder provenance.

```json
{
  "contract_version": 1,
  "extension": "NovaWebhook",
  "extension_version": "4.0.0",
  "package_name": "novawebhook",
  "package_version": "4.0.0",
  "kind": "release",
  "source": {
    "repository": "https://gitlab.xffxe4.lol/jhn/mediawiki-nova-webook",
    "commit": "0123456789abcdef0123456789abcdef01234567",
    "ref": "v4.0.0"
  },
  "requirements": {
    "mediawiki": ">= 1.46.0",
    "php": ">=8.3.0"
  },
  "archive": {
    "file": "NovaWebhook.tar.zst",
    "root": "NovaWebhook/",
    "sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
  },
  "pipeline": {
    "id": 123,
    "url": "https://gitlab.xffxe4.lol/jhn/mediawiki-nova-webook/-/pipelines/123"
  }
}
```

Required fields have the types shown: version and identity fields are strings, contract version and pipeline ID are integers, and the nested records are objects. `kind` is `release` or `snapshot`. Snapshots additionally contain `source.branch`; their `source.ref` is the branch ref. The source commit is a full Git object ID, and archive.sha256 is a lowercase 64-character hexadecimal digest. The requirements must agree with the shipped manifest and the producer's declared PHP floor. For a release, the tag version, extension version, and package version agree. A snapshot's package version is its unique snapshot identifier, not its extension version.

The metadata signature binds the source, intended compatibility, and archive digest. Consumers pin a trusted public key independently of these downloads. A public key delivered inside the same package is not a trust anchor. Breaking changes to field meanings or verification rules require a new contract version; consumers reject unsupported contract versions and tolerate additional descriptive fields within version 1.

## extension publisher setup

1. Declare extension/package identities, the canonical repository, runtime allowlist, dependency/build inputs, and the nominated snapshot branch in the repository
2. Run the project's checks and integration tests before packaging; use the same built artifact for subsequent verification and upload
3. Build the archive in a temporary staging directory from the selected commit; verify its root, contents, manifest version, compatibility, and digest
4. Generate package.json, sign both files, and verify both signatures locally with the public key intended for consumers
5. Install that archive into a clean matching MediaWiki fixture and demonstrate extension loading and one meaningful feature path
6. Upload the four files to the Generic Package Registry, then download them again and repeat verification
7. Create release links only after the complete package passes read-back verification

For NovaWebhook, project 17 allowlists the source project for job token access. The user starting the job needs permission to publish there. The `pkgs` group must disable duplicate generic filenames with no matching exception. Set `NOVA_PACKAGE_PROJECT_ID=17` and `NOVA_PACKAGE_API_URL=https://gitlab.auroch-vector.ts.net/api/v4`. The publisher sends each file as the request body to the [Generic Package Registry](https://docs.gitlab.com/user/packages/generic_packages/).

```text
PUT ${NOVA_PACKAGE_API_URL}/projects/${NOVA_PACKAGE_PROJECT_ID}/packages/generic/${PACKAGE_NAME}/${PACKAGE_VERSION}/${FILE_NAME}
JOB-TOKEN: ${CI_JOB_TOKEN}
```

The [pipeline](../.gitlab-ci.yml) uses three jobs with distinct roles.

- `verify` checks the source and archive. Eligible builds retain the checked archive and metadata for seven days.
- `registry-probe` runs manually on a web pipeline for protected `REL1_46` while `NOVA_PUBLISH_ENABLED=false`. It uses a disposable key. Check the job result directly because this job is optional.
- `publish` runs manually after verification when `NOVA_PUBLISH_ENABLED=true` at pipeline creation. It requires a push to protected `REL1_46` for snapshots or a protected version tag for releases. It signs the checked files without rebuilding. After read-back verification, a release gets four asset links in source project 12 pointing to project 17. Snapshots have no release announcement.

Keep `NOVA_SIGNING_KEY` and `NOVA_SIGNING_PUBLIC_KEY` in protected GitLab file variables scoped to `package-publish`. The publisher requires a noninteractive Minisign key and a tools image pinned by digest. The tools image stays in the source project's Container Registry.

Upload archive and archive signature first, then metadata signature, and package.json last as the completion marker. The registry does not provide an atomic transaction over these four requests. Consumers require the marker and all verification steps; a partially uploaded directory is not a published package for this contract. A release link is an announcement, not storage. [Release asset links](https://docs.gitlab.com/api/releases/links/) point to the completed versioned registry files.

Disable duplicate filenames for immutable versions in registry settings and verify the actual instance rejects conflicting uploads. A retry can reuse already uploaded files only after checking signatures, identities, and digests against the intended build. Reuse the original verified metadata and signatures for an already complete package; a later pipeline must not replace them merely to change its provenance URL. A version collision with a different source or archive is an error, not permission to delete or overwrite a release. Test partial-upload recovery explicitly.

Run tests in a CI-unique Docker Compose project, such as `nw-${CI_PROJECT_ID}-${CI_PIPELINE_ID}`. Clean up only that project's resources. The Docker runner is an assumed prerequisite; runner installation and privileged-mode administration are outside this contract. Resolve its Docker connection during the first pipeline capability check.

## wiki consumer setup

Keep a package reference in the wiki's source or build inputs. It contains the registry base URL, project ID, package name/version, extension name, source commit, archive SHA-256, and trusted public-key identity. Update this reference deliberately for releases, snapshots, or rollback; do not fetch a moving stable/latest archive independently for each download.

For NovaWebhook, a future versioned archive URL is:

```text
https://gitlab.auroch-vector.ts.net/api/v4/projects/17/packages/generic/novawebhook/4.0.0/NovaWebhook.tar.zst
```

Use the independently provisioned full Minisign public key corresponding to `A48A22C26E4034B8`. The key ID alone cannot verify a signature. Once the release is published, review the signed metadata against the release tag and record `source.commit` and `archive.sha256` in the [wiki pin file](gitlab-package-ci.md#wiki-consumption). Keep `source.repository` set to the canonical source URL in project 12 even though downloads use project 17. Each extension sharing the registry needs its own package name, install root and trust configuration.

The build performs these steps in order:

1. Download package.json and its signature from the pinned registry version; an HTTP failure or missing file fails the build
2. Verify the metadata signature using the independently pinned key
3. Check contract version, extension/package identity, source revision, requirements, and archive filename/root against the wiki's package reference; reject unexpected filenames instead of following metadata to another host
4. Download the archive and signature from that same registry version; verify the archive signature and match its digest against both signed metadata and the wiki's pinned reference
5. Validate the archive member paths and types, then extract into a temporary directory and check the shipped extension.json identity, version, and requirements against the signed metadata
6. Confirm the target MediaWiki/PHP versions satisfy the requirements and install the verified directory into `extensions/<ExtensionName>`; a multi-stage image copies only this tree and its provenance into the final image
7. Load the extension once with wfLoadExtension and run the wiki's normal integration/smoke checks

The existing minisign verification interface remains usable:

```sh
minisign -V -H -p /trusted/extension-packages.pub -m package.json -x package.json.minisig
minisign -V -H -p /trusted/extension-packages.pub -m NovaWebhook.tar.zst -x NovaWebhook.tar.zst.minisig
```

These commands cover signatures only; they do not replace identity, compatibility, digest, or archive-member checks. Public downloads can omit authentication. For private packages, supply a deploy token scoped to `read_package_registry` through a [BuildKit secret mount](https://docs.docker.com/build/building/secrets/); tokens must not become Docker build arguments, persisted environment values, image layers, or logged URLs. An in-GitLab consumer may use a scoped job token when the distribution project's allowlist permits it; validate that flow on the instance rather than assuming cross-project access.

Record the package version, source revision, archive digest, and producer pipeline URL in the built wiki's provenance record. Retain the previous verified package reference for rollback. Updating the installed loading name is part of migration: this project installs into NovaWebhook and uses `wfLoadExtension('NovaWebhook')`, even where an old wiki currently refers to NovaDiscord.

## acceptance and retirement

| scenario | required result |
| --- | --- |
| Same commit and pinned build inputs packaged twice | Same archive digest |
| Missing metadata, signature, or archive | Build fails before installation |
| Modified archive or metadata | Signature/digest verification fails |
| Wrong package, extension root, version, or source revision | Build fails before installation |
| Unsafe archive member | Extraction is refused |
| Incompatible MediaWiki/PHP requirement | Extension is not installed/loaded |
| Partial upload and job retry | No announcement until completion; matching existing files safely reused |
| Duplicate release with different bytes | Existing release remains untouched; publishing fails |
| Private package without authorized credentials | Download fails without exposing credentials |
| Canonical or snapshot package adopted by a wiki | Verified directory loads and its smoke test passes |
| Previous package reference restored | Wiki build reproduces the prior verified extension version |

Retain packages referenced by active or rollback wiki builds; cleanup may remove unreferenced snapshots according to a documented retention policy. Do not retire the local publisher or old download service until the consuming wiki's verified build uses the registry reference. Each extension repo adopts this interface independently; sharing a large publishing manager or adding a new package-manager service is not required.
