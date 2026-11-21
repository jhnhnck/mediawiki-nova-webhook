# Pre-mortem - GitLab extension packages

**verdict:** green for plan execution with the probes below; production publication and consumer cutover remain unverified work.

### Risks

- [high] integration - A checkout-mounted test passes while the published archive omits runtime files · probe: phase 0 installs only the built archive into clean REL1_46 and exercises an event through the in-memory HTTP double
- [high] operational - A password-protected host key cannot sign unattended, or an untrusted ref gains signing access · probe: phase 1 proves the chosen noninteractive method on a protected ref and verifies untrusted jobs receive no signing credential before enabling publication
- [high] dependency - Public project metadata does not establish usable registry reads or immutable duplicate behavior · probe: begin phase 1 with an authorized disposable version, then test upload, exact download, conflicting duplicate rejection, and recovery after interruption
- [high] premise - The consuming wiki still expects NovaDiscord and moving stable/latest URLs · probe: phase 0 demonstrates NovaWebhook archive loading, then phase 2 records an actual wiki build using a pinned registry reference and a verified rollback pin before removing the publisher
- [medium] integration - Docker-in-Docker or a socket-mounted runner resolves Compose bind paths differently from the local host · probe: the first phase 1 capability job proves the actual Docker connection, checkout visibility, archive transfer, and isolated Compose cleanup; change the test invocation if mounts do not resolve
- [medium] operational - Four-file uploads and concurrent retries expose partial or conflicting packages · probe: phase 1 interrupts after each upload boundary, retries matching contents, rejects conflicting bytes, and confirms no release announcement appears until full read-back succeeds
- [medium] expertise - Signature verification alone permits wrong identities, unsafe members, or incompatible installs · probe: phase 0's consumer rejects wrong pins/keys, unsupported contracts, unsafe paths/types, metadata/manifest mismatches, and incompatible MediaWiki/PHP before extraction or installation
- [medium] dependency - Registry snapshot naming or cross-project job-token access differs on the installed GitLab version · probe: validate the chosen snapshot identifier in the disposable registry round trip and test the actual consumer credential flow before documenting it as operational
- [medium] scope - Generic support turns into a new bespoke packaging manager or requires edits across many repositories · probe: phase 2 demonstrates the documented substitutions with one second identity in the same fixture; keep external wiki edits separately scoped and expose a pending handoff instead of claiming retirement
- [low] performance - Repeated clean MediaWiki builds make packaging feedback unnecessarily slow · probe: measure phase 0 archive size and build/install duration, then record phase 1 job durations before deciding whether pinned tool images or caches are warranted
- [medium] operational - Cleanup deletes the only package needed for a reproducible rollback · probe: phase 2 inventories active/rollback pins, rebuilds the previous pin, and checks retention exclusions before old distribution is removed

### Walking-skeleton check

Phase 0 crosses source revision, archive construction, signed metadata, consumer verification, and actual MediaWiki loading with disposable keys. Registry transport is the remaining live boundary; the first authorized phase 1 experiment repeats that slice through the real registry before production release jobs are enabled. A local proof must not be reported as proof of GitLab permissions or production key handling.

### Phase-order revisions

| original draft placement | revised placement | reason |
| --- | --- | --- |
| Clean archive installation during consumer cutover | Phase 0 | Detect missing runtime files and wrong installed identity before CI is built around the archive |
| Registry retries and duplicate settings after release jobs | Beginning of phase 1 | Detect instance constraints with disposable data before any production version is written |
| Publisher removal after new CI exists | End of phase 2 after real consumer and rollback evidence | A working publisher does not demonstrate a migrated consumer |

### Definition-of-done additions

- Phase 0 includes reproducible bytes, negative verification cases, and a real in-memory event path. Revise the contract if its member restrictions cannot support the actual extension
- Phase 1 includes runner mount/connection evidence, actual registry authentication and duplicate probes, partial retry tests, and protected signing. Preserve existing files and stop publication if the instance cannot satisfy immutability
- Phase 2 requires real external consumer build evidence and a previously verified rollback baseline. A pending external handoff leaves the phase open and keeps the publisher available

The plan incorporates these revisions. No production key choice, remote write, runner result, or consumer adoption is implied by this review.
