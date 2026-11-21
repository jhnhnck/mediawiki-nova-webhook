# log - GitLab extension packages

## 2026-11-21 - plan creation

The user supplied the canonical GitLab repository and confirmed the Docker runner can be assumed available. Canonical URL changes are committed in 3883a1c. The SSH origin already targets jhn/mediawiki-nova-webook; no remote configuration change was needed. GitHub remains a separate configured remote.

Read-only GET requests to the instance returned project ID 12, public visibility, and default branch trunk. The Generic package listing returned HTTP 200 and no packages. These observations do not prove uploads, anonymous artifact downloads, signing credentials, duplicate settings, or runner connectivity.

The current publisher still stages archives, signs them, and maintains stable/latest downloads outside GitLab. The consuming wiki Dockerfile still uses packages.xffxe4.lol and NovaDiscord. It was inspected for requirements only; no external repository was edited and no publisher or remote pipeline was run.

Created the generic package contract and three-phase plan. A separate pre-mortem pass moved clean archive consumption and negative verification checks into phase 0, and requires a disposable registry round trip at the beginning of phase 1. Actual consumer adoption and rollback gate publisher retirement. All implementation phases remain not started; writing the specification is not implementation evidence.

Planning assumptions are immutable releases and uniquely named snapshots, a separately pinned trust key, and signed metadata in addition to archive signatures. Production signing access, nominated snapshot ref, instance duplicate controls, and consumer adoption remain execution inputs. No remote writes, secrets changes, package publication, or wiki deployment are authorized by this documentation task.

Verification passed: extension.json parsing and exact canonical URL; contract example JSON parsing and commit/digest lengths; local documentation targets; all phase headings, required fields, and matching initial status rows; all four plan files; and whitespace checks. The active repository URL sweep found only the unrelated author profile on GitHub; historical upgrade evidence was preserved. Application tests were not rerun because these changes affect repository metadata and documentation only.

## 2026-11-21 - phase 0 start

Executing in the existing REL1_46 checkout at 9d015ab. The user authorized implementation of the plan. Phase 0 uses disposable signing keys and the existing Docker integration fixture; no live webhook delivery or remote publication. Host minisign, zstd, Python, PHP, and Docker Compose are installed. Docker socket access requires the normal sandbox escalation. Snapshot ref is REL1_46 for this compatibility branch; source tags must agree with the manifest. No new baseline runtime failures are known.

## 2026-11-21 - phase 0 verification and review

The committed-source builder and generic verifier now implement the runtime allowlist, deterministic USTAR/zstd archive, signed metadata/archive, pinned identity/digest checks, compatibility floors, and staged installation. The snapshot ref is REL1_46. A second extension identity passes the same verifier. Local proof uses disposable keys; no production key was accessed.

Verification: 13 Python contract tests pass, including tampering, absent files, wrong pins/keys, incompatible requirements, unsafe paths/types, signed manifest mismatch, release-tag guards, and duplicate JSON keys. PHP lint, PHP_CodeSniffer (53 files), minus-x, shell syntax, and Compose validation pass. The clean archive-only target passes 2 tests/8 assertions; its runtime directory contains no tests. The full source suite passes 73 tests/523 assertions. Phan passes in the PHP 8.4 container with its actual MediaWiki source. Host PHP 8.5 crashes this Phan version; PHP 8.4 without MW_INSTALL_PATH produces missing-core findings, so neither host invocation is the authoritative check.

The first archive smoke run exposed an incorrect ServiceOptions namespace in the new smoke test; correcting it produced a passing run. The archive fixture was built from a temporary committed copy of the allowlisted runtime source; the post-commit local-proof helper will additionally exercise repository HEAD. The disposable fixture archive was 21,445 bytes; package regression execution took about 0.6 seconds. Python 3.12.14, zstd 1.5.7, minisign 0.12, PHP 8.4.28, and core commit 79ebdef9ad68a4e83cd0c0cdaaa0a8975292ff8c were observed. Docker works locally through the host socket; runner-side capability confirmation remains the first CI job.

Review covered correctness, archive/install boundaries, signature and identity checks, tests, docs, and style. No unresolved important findings remain in phase 0. The reference verifier deliberately rejects unsupported constraint expressions instead of assuming compatibility; the workflow documents this limit. Phase 1 must still prove the actual runner, protected production signing, registry duplicate handling, interrupted uploads, and real read-back before closure.

## 2026-11-21 - phase 0 closure and phase 1 start

Phase 0 content is committed in 5a8dd61 on REL1_46. The helper built that actual repository revision twice with identical SHA-256 d516a5908b25dcc1a45fa3e453384e19dce1bdaf2fbcef2950176d7eea00a12b, signed and installed it successfully in 0.29 seconds; archive size is 21,450 bytes. Production publication remains unverified. Phase 1 starts in the same checkout from 5a8dd61, covering local CI configuration and upload/retry implementation. Actual runner and registry execution, production signing setup, settings changes, and publication still require the documented external inputs/authorization. No push or CI trigger is part of this start record.

## 2026-11-21 - phase 1 local implementation and execution boundary

Added .gitlab-ci.yml, isolated source/check/archive jobs, checked artifact handoff, protected-ref manual publication, a digest-pinned tools-image recipe, noninteractive signing guards, and a generic registry fetch/publish CLI. Publishing defaults to disabled. Signing variables are documented as protected file variables scoped to package-publish, so ordinary verification jobs do not receive them. Runtime/build mode and package selection remain separate. The generic consumer downloads verified metadata first, rejects redirects/unsafe URLs, verifies pinned archive contents, and records provenance.

Registry logic was verified against an in-memory transport: upload order leaves package.json last; interruptions at all four file boundaries recover without duplicate writes; conflicting archives/signatures are preserved; complete releases retain original signed provenance; release announcements are idempotent and reject conflicting links; snapshots cannot announce releases. No real package, release, signing variable, or registry setting was created or modified.

Verification: 25 package/registry tests pass on both host Python and the built Alpine tools image. The image builds successfully. YAML parses with duplicate-key rejection, string-command checks, protected/manual publication guards, and the verify artifact dependency. Shell syntax, Python compilation, Composer JSON, documentation links, and git diff checks pass. The new Docker checks target passes composer check and composer phan under PHP 8.4 with MediaWiki present. Its first check caught generated .build classes being copied/scanned twice; source COPY and check configuration now exclude .build. A bootstrap-free core version probe failed; adding the core vendor/AutoLoader bootstrap produces the actual 1.46.3 version successfully. The actual 5a8dd61 archive passed the clean MediaWiki target again with 2 tests/8 assertions. Source integration remains 73 tests/523 assertions; no extension behavior changed after that run.

Automatic approval review rejected a proposed full local CI rehearsal that mounted /var/run/docker.sock into the tools container, citing broad control over local Docker resources beyond the current authorization. That command did not execute. It was not retried or bypassed. Component checks continued without exposing that socket to a new container. The full CI script and actual DinD runner remain unverified; the preferred next proof is an explicitly authorized check-only pipeline on the configured GitLab runner.

Review covered retry/collision behavior, transport errors, redirect refusal, signature/pin boundaries, secret scope, CI rules/artifact flow, tests, and docs. No known unresolved important code defect remains in the locally implemented portion. Live instance lint, runner connectivity, production tools-image digest/signing setup, actual registry duplicate rejection/authenticated or anonymous reads, and the authorized registry round trip still block phase 1 closure. Phase 2 remains not started; no consumer repo was edited and the old publisher remains in place.

## 2026-11-21 - implementation commits and handoff

Phase 1's locally verified implementation is committed in b82f50f; phase 0 is closed in 5a8dd61. Task-owned Compose containers/networks were removed. The working branch is REL1_46; no push, package upload, release, or deployment was performed.

A read-only git ls-remote origin refs/heads/REL1_46 check failed with Permission denied (publickey) against the preserved canonical SSH origin. No glab client is available, and the current environment cannot access an SSH agent. Do not claim remote branch state or attempt a force push. The next handoff is restored GitLab access plus explicit authorization for a check-only branch push/pipeline; production key setup and registry publication remain separate follow-up gates.
