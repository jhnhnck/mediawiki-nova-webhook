# SPDX-License-Identifier: MIT
"""test_package | package contract integration and rejection cases."""

import argparse
import base64
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("extension_package", ROOT / "scripts/packaging/package.py")
package = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(package)


class PackageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.workspace = tempfile.TemporaryDirectory()
        cls.base = Path(cls.workspace.name)
        cls.repository = cls.base / "source"
        cls.repository.mkdir()
        configuration = json.loads((ROOT / "scripts/packaging/runtime.json").read_text())
        for name in configuration["paths"] + ["scripts/packaging/runtime.json"]:
            source = ROOT / name
            destination = cls.repository / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, destination)
            else:
                shutil.copyfile(source, destination)
        cls.git("init", "-q")
        cls.git("add", ".")
        cls.git("-c", "user.name=Package Test", "-c", "user.email=package@example.test", "commit", "-qm", "fixture")
        cls.commit = cls.git("rev-parse", "HEAD").decode().strip()
        cls.public = cls.base / "key.pub"
        cls.secret = cls.base / "key.secret"
        package.run("minisign", "-G", "-W", "-p", str(cls.public), "-s", str(cls.secret))
        cls.original = cls.base / "original"
        cls.build(cls.original)
        package.sign(cls.original, cls.secret, cls.public)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.workspace.cleanup()

    @classmethod
    def git(cls, *arguments: str) -> bytes:
        return package.run("git", "-C", str(cls.repository), *arguments)

    @classmethod
    def build(cls, destination: Path, **overrides) -> None:
        options = dict(repository=cls.repository, commit=cls.commit, configuration="scripts/packaging/runtime.json",
                       kind="snapshot", ref="REL1_46", pipeline_id="123",
                       pipeline_url="https://example.test/pipelines/123", output=destination)
        options.update(overrides)
        package.build(argparse.Namespace(**options))

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name) / "package"
        shutil.copytree(self.original, self.directory)
        self.metadata = package.read_json(self.directory / "package.json")
        self.pin = dict(extension=self.metadata["extension"], package_name=self.metadata["package_name"],
                        package_version=self.metadata["package_version"], repository=self.metadata["source"]["repository"],
                        commit=self.metadata["source"]["commit"], sha256=self.metadata["archive"]["sha256"])

    def verify(self, **overrides) -> dict:
        options = dict(directory=self.directory, public_key=self.public, pin=self.pin,
                       mediawiki="1.46.3", php="8.4.28")
        options.update(overrides)
        return package.verify(**options)

    def resign(self) -> None:
        package.write_json(self.directory / "package.json", self.metadata)
        package.sign(self.directory, self.secret, self.public)

    def replace_archive(self, members: list[tuple[tarfile.TarInfo, bytes]]) -> None:
        tar_path = Path(self.temporary.name) / "replacement.tar"
        with tarfile.open(tar_path, "w") as stream:
            for member, content in members:
                stream.addfile(member, io.BytesIO(content))
        archive = self.directory / self.metadata["archive"]["file"]
        archive.unlink(missing_ok=True)
        package.run("zstd", "-q", str(tar_path), "-o", str(archive))
        self.metadata["archive"]["sha256"] = package.digest(archive)
        self.pin["sha256"] = self.metadata["archive"]["sha256"]
        self.resign()

    def test_reproducible_runtime_archive(self) -> None:
        other = Path(self.temporary.name) / "rebuild"
        self.build(other, pipeline_id="456", pipeline_url="https://example.test/pipelines/456")
        self.assertEqual(package.digest(other / "NovaWebhook.tar.zst"), self.pin["sha256"])
        destination = Path(self.temporary.name) / "installation"
        self.verify(destination=destination)
        self.assertTrue((destination / "includes/WebhookAlert.php").is_file())
        self.assertFalse((destination / "tests").exists())
        self.assertFalse((destination / "scripts").exists())

    def test_rejects_wrong_pins(self) -> None:
        for field in self.pin:
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.verify(pin={**self.pin, field: "wrong"})

    def test_rejects_incompatible_or_unsupported_requirements(self) -> None:
        for target in ({"mediawiki": "1.45.9"}, {"php": "8.2.9"}):
            with self.subTest(target=target), self.assertRaises(ValueError):
                self.verify(**target)
        self.metadata["requirements"]["php"] = "^8.3"
        self.resign()
        with self.assertRaises(ValueError):
            self.verify()

    def test_tampered_files(self) -> None:
        for name in ("package.json", "NovaWebhook.tar.zst"):
            path = self.directory / name
            original = path.read_bytes()
            path.write_bytes(original + b"tamper")
            with self.subTest(file=name), self.assertRaises(subprocess.CalledProcessError):
                self.verify()
            path.write_bytes(original)

    def test_incomplete_sets(self) -> None:
        for name in ("package.json", "package.json.minisig", "NovaWebhook.tar.zst", "NovaWebhook.tar.zst.minisig"):
            path = self.directory / name
            original = path.read_bytes()
            path.unlink()
            with self.subTest(file=name), self.assertRaises((OSError, subprocess.CalledProcessError)):
                self.verify()
            path.write_bytes(original)

    def test_wrong_trust_key(self) -> None:
        public = Path(self.temporary.name) / "other.pub"
        package.run("minisign", "-G", "-W", "-p", str(public), "-s", str(public.with_suffix(".secret")))
        with self.assertRaises(subprocess.CalledProcessError):
            self.verify(public_key=public)

    def test_ci_signing_inputs(self) -> None:
        root = Path(self.temporary.name)
        checked = root / ".build/checked"
        checked.parent.mkdir()
        encoded = base64.b64encode(self.secret.read_bytes()).decode("ascii")
        for variables, success in [
            ({"NOVA_SIGNING_KEY": str(self.secret)}, True),
            ({"NOVA_SIGNING_KEY_B64": encoded, "NOVA_SIGNING_KEY": "unused"}, True),
            ({"NOVA_SIGNING_KEY_B64": "invalid!secret", "NOVA_SIGNING_KEY": str(self.secret)}, False),
            ({"NOVA_SIGNING_KEY_B64": ""}, False),
            ({}, False),
        ]:
            with self.subTest(inputs=list(variables), success=success):
                shutil.copytree(self.directory, checked, dirs_exist_ok=True)
                for signature in checked.glob("*.minisig"):
                    signature.unlink()
                result = subprocess.run([sys.executable, str(ROOT / "scripts/packaging/ci_sign.py")],
                                        cwd=root, capture_output=True, text=True,
                                        env=dict(variables, PATH=os.environ["PATH"], NOVA_SIGNING_PUBLIC_KEY=str(self.public)))
                self.assertEqual(result.returncode == 0, success, result.stderr)
                for value in (encoded, "invalid!secret", self.secret.read_text().splitlines()[1]):
                    self.assertFalse(value in result.stdout + result.stderr)
                if success:
                    self.verify(directory=checked)
                else:
                    self.assertFalse(list(checked.glob("*.minisig")))

    def test_signing_rejects_incomplete_secret_without_logging_contents(self) -> None:
        incomplete = self.directory / "incomplete.key"
        incomplete.write_bytes(self.secret.read_bytes().splitlines()[1])
        with self.assertRaisesRegex(ValueError, "NOVA_SIGNING_KEY") as caught:
            package.sign(self.directory, incomplete, self.public)
        self.assertNotIn(incomplete.read_text(), str(caught.exception))

    def test_signing_reports_mismatched_public_key(self) -> None:
        other = self.directory / "other.pub"
        package.run("minisign", "-G", "-W", "-p", str(other), "-s", str(other.with_suffix(".key")))
        with self.assertRaisesRegex(ValueError, "NOVA_SIGNING_PUBLIC_KEY"):
            package.sign(self.directory, self.secret, other)

    def test_rejects_signed_invalid_metadata(self) -> None:
        original = copy.deepcopy(self.metadata)
        for field, value in (("contract_version", 2), ("kind", "unknown"), ("extension_version", "9.0.0")):
            self.metadata = copy.deepcopy(original)
            self.metadata[field] = value
            self.resign()
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.verify()

    def test_rejects_unsafe_members(self) -> None:
        for name in ("../escape", "/absolute", "NovaWebhook/../escape", "Other/file", "NovaWebhook/./file"):
            with self.subTest(name=name):
                self.replace_archive([(tarfile.TarInfo(name), b"")])
                with self.assertRaises(ValueError):
                    self.verify()
        for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE, tarfile.CHRTYPE):
            member = tarfile.TarInfo("NovaWebhook/link")
            member.type = kind
            member.linkname = "../../escape"
            self.replace_archive([(member, b"")])
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.verify()

    def test_manifest_mismatch(self) -> None:
        manifest = json.dumps(dict(name="Other", version=self.metadata["extension_version"], requires={"MediaWiki": ">= 1.46.0"})).encode()
        member = tarfile.TarInfo("NovaWebhook/extension.json")
        member.size = len(manifest)
        self.replace_archive([(member, manifest)])
        with self.assertRaisesRegex(ValueError, "manifest identity"):
            self.verify()

    def test_duplicate_json_keys(self) -> None:
        path = Path(self.temporary.name) / "duplicate.json"
        path.write_text('{"contract_version": 1, "contract_version": 2}')
        with self.assertRaises(ValueError):
            package.read_json(path)

    def test_release_tag_must_match_and_point_to_commit(self) -> None:
        with self.assertRaises(ValueError):
            self.build(Path(self.temporary.name) / "invalid", kind="release", ref="v9.0.0")
        version = self.metadata["extension_version"]
        tag = f"v{version}"
        self.git("tag", tag, self.commit)
        output = Path(self.temporary.name) / "release"
        self.build(output, kind="release", ref=tag)
        self.assertEqual(version, package.read_json(output / "package.json")["package_version"])
        self.git("-c", "user.name=Package Test", "-c", "user.email=package@example.test", "commit", "--allow-empty", "-qm", "other commit")
        self.git("tag", "-f", tag, "HEAD")
        with self.assertRaises(ValueError):
            self.build(Path(self.temporary.name) / "wrong-tag-commit", kind="release", ref=tag)
        self.git("-c", "user.name=Package Test", "-c", "user.email=package@example.test", "commit", "--allow-empty", "-qm", "later")
        self.git("tag", "-f", tag, "HEAD")
        with self.assertRaisesRegex(ValueError, "does not point"):
            self.build(Path(self.temporary.name) / "wrong-tag-commit", kind="release", ref=tag)

    def test_snapshot_is_distinct_from_extension_version(self) -> None:
        self.assertNotEqual(self.metadata["extension_version"], self.metadata["package_version"])
        self.assertEqual("REL1_46", self.metadata["source"]["branch"])
        with self.assertRaises(ValueError):
            self.build(Path(self.temporary.name) / "bad-branch", ref="trunk")

    def test_second_extension_identity(self) -> None:
        self.metadata["extension"] = "ExampleExtension"
        self.metadata["package_name"] = "example-extension"
        self.metadata["archive"]["file"] = "ExampleExtension.tar.zst"
        self.metadata["archive"]["root"] = "ExampleExtension/"
        self.pin.update(extension="ExampleExtension", package_name="example-extension")
        manifest = json.dumps(dict(name="ExampleExtension", version=self.metadata["extension_version"], requires={
            "MediaWiki": ">= 1.46.0", "platform": {"php": ">=8.3.0"}})).encode()
        member = tarfile.TarInfo("ExampleExtension/extension.json")
        member.size = len(manifest)
        self.replace_archive([(member, manifest)])
        self.verify()


if __name__ == "__main__":
    unittest.main()
