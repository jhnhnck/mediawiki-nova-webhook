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
