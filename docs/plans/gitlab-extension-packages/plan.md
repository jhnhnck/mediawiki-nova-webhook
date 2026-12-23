# GitLab extension packages

## goals

- Replace NovaWebhook's bespoke local release build with checked GitLab CI artifacts and immutable Generic Package Registry versions
- Preserve minisign verification and bind each installable archive to signed identity, compatibility, digest, and source provenance
- Make the [package contract](../../mediawiki-extension-package-contract.md) usable by independent extension repositories and wiki image builds
- Demonstrate a pinned wiki installation and rollback before retiring the existing publisher

## non-goals

- Provisioning the Docker runner, deploying a wiki, sending Discord webhooks, or building a shared package-manager service
- Changing webhook behavior or MediaWiki compatibility as part of packaging
- Editing other repositories under this plan's current authorization, rewriting historical upgrade evidence, or removing the existing package service prematurely

## constraints

- Canonical source is https://gitlab.xffxe4.lol/jhn/mediawiki-nova-webook, project ID 12; preserve that exact slug. Extension identity is NovaWebhook
- The Docker runner is available. Discover its actual Docker connection; do not schedule runner installation
- Follow root AGENTS.md and the package contract. Publishing and deployment require separate authorization; local implementation and documentation can proceed without remote writes
- Release packaging reads committed extension.json versions. It must not run the existing publisher's automatic calendar/version bump, source commit, or tag creation
- Use protected signing credentials only for nominated protected refs. The production key and noninteractive signing method remain execution inputs; disposable keys suffice for local verification
- Use project/pipeline-unique Compose names and clean up only resources owned by that job
- Existing wiki consumers still use the old download service and NovaDiscord paths. Changes to that repository and its build require separately scoped work; evidence of actual cutover gates retirement
- Immutable releases and unique snapshots are planning assumptions, not a claim of user confirmation of every naming detail. Wiki dev/prod mode remains independent of package selection

## distribution project decision

Pipeline 10 verified a disposable signed snapshot and anonymous retrieval through the internal API on project 12. The registry accepted the duplicate metadata file with HTTP 201. Project 12 belongs to a personal namespace. Move generic package storage to a group project with duplicate protection, retaining project 12 for source and release announcements. The [setup guide](../../gitlab-package-ci.md) covers cross-project access. The internal API confirmed that project 17 is the public group project `pkgs/mediawiki-extensions`. Its anonymous generic package listing was empty. Cross-project publication, duplicate rejection and anonymous artifact downloads still need a live probe before production publication.

## accepted risks

Cross-project authentication and duplicate rejection still require live verification. Phase 0 proves local production and consumption with disposable keys; phase 1 starts with the smallest authorized registry round trip before release publication. Four-file uploads are not atomic, so signed metadata is uploaded last and consumers reject incomplete sets. Keep the old publisher and rollback packages until phase 2 supplies real consumer evidence. Detailed probes are in [pre-mortem.md](pre-mortem.md).

---

### phase 0 - local package and consumer proof

**scope:** Build a small repository-local packaging and verification path implementing contract v1. Declare the NovaWebhook runtime allowlist and pinned tool inputs; build from a committed revision into temporary staging, with one NovaWebhook/ root and deterministic tar.zst bytes. Produce metadata and both signatures with a disposable key. Install the verified archive into a clean MediaWiki REL1_46 fixture and load NovaWebhook with one in-memory HTTP event test. Reuse the fixture as the later wiki consumer reference. Inspect existing Docker test entry points before adapting them to accept an archive instead of a checkout. Record read-only instance capabilities and the runner's Docker connection, or explicitly defer the runner-side probe to the first phase 1 job. Define the nominated snapshot ref and version syntax before CI rules are written.

**dod:** A documented command builds twice with identical archive digests, verifies metadata/signatures/pins, installs into clean MediaWiki, and passes the feature path without Discord traffic. Negative checks reject modified bytes, mismatched identity/commit/version/requirements, incomplete sets, and unsafe member paths/types before installation. Tests distinguish snapshot package versions from manifest versions. The implementation ships only declared runtime contents and never calls publish-package.zsh. Record archive size and local build/install duration as the initial baseline. Stop and revise the contract if required runtime files cannot fit its archive rules or the clean installation fails.

**merge gate:** Root project instructions and contract v1 are read; no dependency on production signing credentials or publishing authorization. Docker runner availability is assumed. Any desired contract deviation must be documented before implementation relies on it.

---

### phase 1 - CI checks and immutable registry publication

**scope:** Add .gitlab-ci.yml using the phase 0 scripts and existing Composer/MediaWiki checks. Validate merge requests without signing secrets. Package verified commits once, preserve the exact artifacts through signing/upload, and restrict publishing to protected release tags and the nominated protected snapshot ref. Match v<version> tags to the committed manifest; never auto-bump or tag. First exercise a disposable registry version through upload, download, verification, duplicate rejection, and interrupted-upload recovery; then enable immutable release/snapshot publication with package.json last and read-back verification before release links. Declare retention for active and rollback pins. Document required CI variables, registry settings, ref protection, Docker connection, and recovery actions. Update the contract with observed instance constraints rather than assumptions.

**dod:** CI configuration validates on the target GitLab instance. Lint/static analysis and MediaWiki integration pass in isolated Compose projects; parallel jobs cannot remove each other's resources. Noninteractive signing works with the intended production trust key, and unauthorized refs cannot access it. An authorized registry round trip downloads the exact checked archive and passes phase 0's consumer fixture. Prove actual anonymous reads if public, or the required read-token flow if private. Verify snapshot naming, duplicate prevention, same-version retry, partial upload recovery, and failed-check publication prevention. A conflicting existing version is preserved and fails publication; a complete matching version reuses its original signed provenance. Release links appear only after read-back succeeds. Record real job/package URLs and digests, excluding secrets. If registry behavior cannot enforce the contract, pause publication and revise the design; retain the old publisher throughout.

**merge gate:** Phase 0 is closed. Runner Docker capability is confirmed by the first capability job before integration jobs proceed. Local CI implementation does not require publication, but remote test uploads, project settings/secrets changes, release creation, and final publication require explicit authorization under AGENTS.md. Obtain a usable production key, protected-ref policy, and duplicate-file setting before enabling publishing jobs; do not invent or export host signing secrets.

---

### phase 2 - wiki adoption and publisher retirement

**scope:** Finish the generic wiki build example using a pinned package reference, independently trusted public key, safe extraction, manifest compatibility checks, provenance, and optional BuildKit read-token secret. Cover a second extension identity in the reference fixture without creating another service. Prepare the actual consuming wiki's separately scoped change from old NovaDiscord service URLs/loading paths to NovaWebhook registry references. Keep build mode separate from extension version selection. Exercise an adopted package and a prior known-good pin for rollback. Retire scripts/publish-package.zsh, package.conf, and obsolete distribution instructions only once no active consumer still needs them; removal of external services is a separate operator action.

**dod:** Generic publisher and consumer instructions are usable without this checkout's private paths or host calendar configuration. A clean consumer fixture downloads, verifies, installs, and loads the authorized published package; wrong keys/pins and incompatible targets fail before installation. A second identity works using the documented substitutions. The actual consuming wiki's authorized build records its package version, full commit, digest, and pipeline, passes its normal smoke checks, and rebuilds with the previous known-good pin. If no earlier registry version exists, publish and verify a rollback baseline before cutover. Attach the consumer change/build evidence and retention inventory. Only then remove the local publisher and confirm no active references to the old URL or installed directory remain. If external consumer work is not authorized or verified, record the handoff and leave this phase open and the old publisher available.

**merge gate:** Phase 1 is closed with a verified package and trusted key available to consumers. External wiki edits/builds and any deployment or service retirement have their own explicit authorization. Consumer adoption and rollback evidence are required before the publisher-removal portion can merge.

---

## status

| phase | status |
| --- | --- |
| 0 - local package and consumer proof | closed in 5a8dd61 |
| 1 - CI checks and immutable registry publication | in progress |
| 2 - wiki adoption and publisher retirement | not started |
