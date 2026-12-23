# SPDX-License-Identifier: MIT
"""test_registry | immutable publication, recovery, and consumer boundaries."""

import importlib.util
import json
import io
import os
from unittest.mock import Mock, patch
from pathlib import Path
import subprocess
import sys
import unittest
from urllib.error import HTTPError

import test_package

package = test_package.package
sys.modules["package"] = package
SPEC = importlib.util.spec_from_file_location("extension_registry", test_package.ROOT / "scripts/packaging/registry.py")
registry = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(registry)
sys.modules["registry"] = registry
PROBE = importlib.util.spec_from_file_location("registry_probe", test_package.ROOT / "scripts/packaging/registry_probe.py")
probe = importlib.util.module_from_spec(PROBE)
PROBE.loader.exec_module(probe)


class MemoryRegistry:
    def __init__(self) -> None:
        self.files = {}
        self.uploads = []
        self.fail_after = None

    def get(self, pin: dict, filename: str) -> bytes | None:
        return self.files.get(filename)

    def put(self, pin: dict, filename: str, data: bytes) -> None:
        if filename in self.files:
            raise ValueError("Duplicate immutable file")
        self.files[filename] = data
        self.uploads.append(filename)
        if len(self.uploads) == self.fail_after:
            raise ValueError("Simulated interrupted upload")


class RegistryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        test_package.PackageTest.setUpClass()

    @classmethod
    def tearDownClass(cls) -> None:
        test_package.PackageTest.tearDownClass()

    def setUp(self) -> None:
        self.fixture = test_package.PackageTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.remote = MemoryRegistry()

    def publish(self) -> dict:
        return registry.publish(self.remote, self.fixture.directory, self.fixture.public, "1.46.3", "8.4.28")

    def track(self) -> dict:
        return dict(extension="NovaWebhook", package_name="novawebhook", major=4,
                    repository=self.fixture.pin["repository"])

    @staticmethod
    def release_row(version: str) -> dict:
        return dict(name="novawebhook", package_type="generic", status="default", version=version)

    def test_track_uses_numeric_order_and_checks_all_pages(self) -> None:
        first = [self.release_row("4.9.99")] * 100
        second = [self.release_row(value) for value in
                  ("4.10.10", "4.10.9", "4.11.0-rc1", "snapshot-123-gabcd", "5.0.0")]
        second.extend([dict(self.release_row("4.99.0"), name="novawebhook-extra"),
                       dict(self.release_row("4.98.0"), status="processing")])
        self.remote.request = Mock(side_effect=[json.dumps(first), json.dumps(second)])
        result = registry.latest_release(self.remote, self.track())
        self.assertEqual("4.10.10", result["package_version"])
        self.assertIn("&page=2", self.remote.request.call_args.args[1])

    def test_track_requires_a_stable_release(self) -> None:
        self.remote.request = Mock(return_value=json.dumps([self.release_row(self.fixture.pin["package_version"])]))
        with self.assertRaisesRegex(ValueError, "No stable"):
            registry.latest_release(self.remote, self.track())

    def test_track_verifies_signed_identity_and_preserves_rollback_pin(self) -> None:
        version = self.fixture.metadata["extension_version"]
        self.fixture.metadata.update(kind="release", package_version=version)
        self.fixture.metadata["source"] = dict(repository=self.track()["repository"],
                                               commit=self.fixture.pin["commit"], ref=f"v{version}")
        self.fixture.resign()
        self.publish()
        self.remote.request = Mock(return_value=json.dumps([self.release_row(version)]))
        root = Path(self.fixture.temporary.name)
        targets = (self.fixture.public, "1.46.3", "8.4.28")
        result = registry.download(self.remote, self.track(), root / "latest", *targets, track_latest=True)
        pin = registry.pin_from_metadata(result)
        self.assertEqual(self.fixture.metadata, registry.download(self.remote, pin, root / "rollback", *targets))
        self.remote.request.assert_called_once()
        with self.assertRaisesRegex(ValueError, "repository"):
            registry.download(self.remote, dict(self.track(), repository="https://other.test"),
                              root / "wrong", *targets, track_latest=True)
        major, minor, _ = package.version(version)
        newer = self.release_row(f"{major}.{minor + 1}.0")
        self.remote.request.return_value = json.dumps([newer, self.release_row(version)])
        with self.assertRaisesRegex(ValueError, "package_version"):
            registry.download(self.remote, self.track(), root / "mismatch", *targets, track_latest=True)

    def test_round_trip_upload_order_and_pinned_install(self) -> None:
        metadata = self.publish()
        self.assertEqual(["NovaWebhook.tar.zst", "NovaWebhook.tar.zst.minisig", "package.json.minisig", "package.json"],
                         self.remote.uploads)
        destination = Path(self.fixture.temporary.name) / "installed"
        result = registry.download(self.remote, self.fixture.pin,
                                   Path(self.fixture.temporary.name) / "download", self.fixture.public,
                                   "1.46.3", "8.4.28", destination)
        self.assertEqual(metadata, result)
        self.assertTrue((destination / "extension.json").exists())

    def test_retry_at_every_upload_boundary(self) -> None:
        for boundary in range(1, 5):
            with self.subTest(boundary=boundary):
                self.remote = MemoryRegistry()
                self.remote.fail_after = boundary
                with self.assertRaises(ValueError):
                    self.publish()
                self.remote.fail_after = None
                self.publish()
                self.assertEqual(4, len(self.remote.uploads))

    def test_complete_release_keeps_original_provenance(self) -> None:
        metadata = self.fixture.metadata
        version = metadata["extension_version"]
        metadata.update(kind="release", package_version=version)
        metadata["source"]["ref"] = f"v{version}"
        metadata["source"].pop("branch")
        self.fixture.resign()
        original = self.publish()
        metadata["pipeline"] = {"id": 999, "url": "https://example.test/pipelines/999"}
        self.fixture.resign()
        result = self.publish()
        self.assertEqual(original, result)
        self.assertEqual(4, len(self.remote.uploads))

    def test_conflicting_partial_archive_is_preserved(self) -> None:
        self.remote.files["NovaWebhook.tar.zst"] = b"different bytes"
        with self.assertRaises(ValueError):
            self.publish()
        self.assertEqual(b"different bytes", self.remote.files["NovaWebhook.tar.zst"])
        self.assertEqual([], self.remote.uploads)

    def test_partial_metadata_signature_cannot_be_replaced_with_new_provenance(self) -> None:
        self.remote.files["package.json.minisig"] = (self.fixture.directory / "package.json.minisig").read_bytes()
        self.fixture.metadata["pipeline"]["url"] = "https://example.test/different-pipeline"
        self.fixture.resign()
        with self.assertRaises(subprocess.CalledProcessError):
            self.publish()
        self.assertEqual([], self.remote.uploads)

    def test_complete_but_invalid_package_is_never_overwritten(self) -> None:
        self.publish()
        original = dict(self.remote.files)
        self.remote.files["package.json"] += b"tamper"
        with self.assertRaises(subprocess.CalledProcessError):
            self.publish()
        self.assertEqual(4, len(self.remote.uploads))
        self.assertEqual(original["NovaWebhook.tar.zst"], self.remote.files["NovaWebhook.tar.zst"])

    def test_missing_download_never_installs(self) -> None:
        self.publish()
        del self.remote.files["NovaWebhook.tar.zst.minisig"]
        destination = Path(self.fixture.temporary.name) / "missing"
        with self.assertRaises(ValueError):
            registry.download(self.remote, self.fixture.pin, Path(self.fixture.temporary.name) / "download",
                              self.fixture.public, "1.46.3", "8.4.28", destination)
        self.assertFalse(destination.exists())

    def test_authentication_failure_is_not_a_missing_package(self) -> None:
        class Unauthorized:
            def open(self, request, timeout):
                raise HTTPError(request.full_url, 403, "Forbidden secret-token", {}, None)

        client = registry.Registry("https://gitlab.example.test/api/v4", "12", "secret-token")
        client.opener = Unauthorized()
        with self.assertRaisesRegex(ValueError, "HTTP 403") as caught:
            client.get(self.fixture.pin, "package.json")
        self.assertNotIn("secret-token", str(caught.exception))

    def test_disposable_probe_checks_anonymous_download(self) -> None:
        directory = self.fixture.directory
        for signature in directory.glob("*.minisig"):
            signature.unlink()
        (directory / "mediawiki-version.txt").write_text("1.46.3")
        (directory / "php-version.txt").write_text("8.4.28")
        reader = MemoryRegistry()
        reader.files = self.remote.files
        with patch.dict(os.environ, CI_PIPELINE_ID="123", CI_COMMIT_SHA=self.fixture.metadata["source"]["commit"]), \
                patch.object(probe, "check_duplicate") as duplicate, patch.object(reader, "get", wraps=reader.get) as get:
            probe.probe(directory, self.remote, reader)
            duplicate.assert_called_once_with(self.remote, self.fixture.pin, self.remote.files["package.json"])
            self.assertEqual(4, get.call_count)

    def test_duplicate_requires_explicit_rejection(self) -> None:
        client = registry.Registry("https://gitlab.example.test/api/v4", "42", "test-token")
        with patch.object(client.opener, "open") as request:
            request.return_value.__enter__.return_value.status = 201
            with self.assertRaisesRegex(ValueError, "Duplicate accepted"):
                probe.check_duplicate(client, self.fixture.pin, b"same")
            for code, message in [(403, b"duplicate"), (400, b"bad request")]:
                request.side_effect = HTTPError(client.base, code, "", {}, io.BytesIO(message))
                with self.assertRaisesRegex(ValueError, "not confirmed"):
                    probe.check_duplicate(client, self.fixture.pin, b"same")
            request.side_effect = HTTPError(client.base, 400, "", {}, io.BytesIO(b"Duplicate file"))
            probe.check_duplicate(client, self.fixture.pin, b"same")

    def test_redirects_are_refused(self) -> None:
        self.assertIsNone(registry.NoRedirect().redirect_request(None, None, 302, "redirect", {}, "https://other.test"))

    def test_unsafe_endpoints_and_names(self) -> None:
        for url in ("http://gitlab.test/api/v4", "https://user:secret@gitlab.test/api/v4", "https://gitlab.test/api/v4?token=secret"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                registry.Registry(url, "12")
        with self.assertRaises(ValueError):
            registry.Registry.path(self.fixture.pin, "../other")

    def test_release_announcement_is_idempotent_and_preserves_conflicting_links(self) -> None:
        client = registry.Registry("https://gitlab.example.test/api/v4", "12", "test-token")
        packages = registry.Registry("https://gitlab.example.test/api/v4", "42", "test-token")
        current = None
        writes = []

        def request(method, path, data=None, content_type=None):
            nonlocal current
            if method == "GET":
                return json.dumps(current).encode() if current else None
            writes.append((path, json.loads(data)))
            current = json.loads(data)
            return b"{}"

        client.request = request
        metadata = self.fixture.metadata
        version = metadata["extension_version"]
        metadata.update(kind="release", package_version=version)
        metadata["source"]["ref"] = f"v{version}"
        registry.announce_release(client, metadata, packages=packages)
        registry.announce_release(client, metadata, packages=packages)
        self.assertEqual(1, len(writes))
        self.assertEqual(4, len(current["assets"]["links"]))
        self.assertIn(f"/projects/42/packages/generic/novawebhook/{version}/", current["assets"]["links"][0]["url"])
        current["assets"]["links"][0]["url"] = "https://other.example.test/archive"
        with self.assertRaises(ValueError):
            registry.announce_release(client, metadata, packages=packages)
        self.assertEqual(1, len(writes))

    def test_snapshots_cannot_create_release_announcements(self) -> None:
        with self.assertRaises(ValueError):
            registry.announce_release(None, self.fixture.metadata)


if __name__ == "__main__":
    unittest.main()
