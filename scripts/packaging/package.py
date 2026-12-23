# SPDX-License-Identifier: MIT
"""package | committed extension archives and verified installation."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile
import tempfile


def run(*arguments: str, **options) -> bytes:
    return subprocess.run(arguments, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **options).stdout


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def read_json(path: Path) -> dict:
    def unique(pairs: list[tuple]) -> dict:
        result = {}
        for key, value in pairs:
            require(key not in result, f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    value = json.loads(path.read_bytes(), object_pairs_hook=unique)
    require(isinstance(value, dict), f"Expected a JSON object: {path}")
    return value


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def digest(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def safe_name(value: str) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value) is not None


def version(value: str) -> tuple[int, int, int]:
    require(isinstance(value, str) and re.fullmatch(r"\d+\.\d+\.\d+", value) is not None,
            f"Expected a numeric release version: {value}")
    return tuple(int(part) for part in value.split("."))


def compatible(requirement: str, target: str) -> None:
    match = re.fullmatch(r">=\s*(\d+\.\d+\.\d+)", requirement)
    require(match is not None, f"Unsupported requirement (reference verifier accepts >= floors): {requirement}")
    require(version(target) >= version(match[1]), f"Target {target} does not satisfy {requirement}")


def build(arguments: argparse.Namespace) -> None:
    repository = str(arguments.repository.resolve())
    commit = run("git", "-C", repository, "rev-parse", f"{arguments.commit}^{{commit}}").decode().strip()
    configuration_path = arguments.configuration
    # build rules come from the same revision as the runtime files
    configuration = json.loads(run("git", "-C", repository, "show", f"{commit}:{configuration_path}"))
    extension = configuration["extension"]
    require(safe_name(extension) and safe_name(configuration["package_name"]), "Invalid package identity")
    manifest = json.loads(run("git", "-C", repository, "show", f"{commit}:extension.json"))
    composer = json.loads(run("git", "-C", repository, "show", f"{commit}:composer.json"))
    require(manifest["name"] == extension, "Manifest and runtime allowlist identities differ")
    version(manifest["version"])
    if arguments.kind == "release":
        require(arguments.ref == f"v{manifest['version']}", "Release tag must match the manifest version")
        tag_commit = run("git", "-C", repository, "rev-parse", f"{arguments.ref}^{{commit}}").decode().strip()
        require(tag_commit == commit, "Release tag does not point to the packaged commit")
        package_version = manifest["version"]
    else:
        require(arguments.ref == configuration["snapshot_branch"], "Unexpected snapshot branch")
        require(re.fullmatch(r"[1-9]\d*", arguments.pipeline_id) is not None, "Expected a positive pipeline ID")
        package_version = f"snapshot-{arguments.pipeline_id}-g{commit[:12]}"
    require(re.fullmatch(r"[1-9]\d*", arguments.pipeline_id) is not None, "Expected a positive pipeline ID")
    output = arguments.output
    output.mkdir(parents=True, exist_ok=False)
    archive = output / f"{extension}.tar.zst"
    timestamp = int(run("git", "-C", repository, "show", "-s", "--format=%ct", commit))
    records = run("git", "-C", repository, "ls-tree", "-rz", commit).split(b"\0")
    selected = []
    for record in filter(None, records):
        header, path_bytes = record.split(b"\t", 1)
        path = path_bytes.decode("utf-8")
        if any(path == allowed or (allowed.endswith("/") and path.startswith(allowed))
               for allowed in configuration["paths"]):
            mode, kind, object_id = header.decode().split()
            require(kind == "blob" and mode in ("100644", "100755"), f"Unsupported runtime file: {path}")
            selected.append((path, object_id, mode))
    for allowed in configuration["paths"]:
        require(any(path == allowed or (allowed.endswith("/") and path.startswith(allowed))
                    for path, _, _ in selected), f"Empty runtime allowlist entry: {allowed}")
    with tempfile.TemporaryDirectory() as temporary:
        tar_path = Path(temporary) / "runtime.tar"
        with tarfile.open(tar_path, "w", format=tarfile.USTAR_FORMAT) as stream:
            for path, object_id, mode in sorted(selected):
                data = run("git", "-C", repository, "cat-file", "blob", object_id)
                member = tarfile.TarInfo(f"{extension}/{path}")
                member.size = len(data)
                member.mode = 0o755 if mode == "100755" else 0o644
                member.mtime = timestamp
                stream.addfile(member, io.BytesIO(data))
        run("zstd", "-q", "-19", "-T1", "--no-progress", str(tar_path), "-o", str(archive))
    source = {"repository": configuration["repository"], "commit": commit, "ref": arguments.ref}
    if arguments.kind == "snapshot":
        source["branch"] = arguments.ref
    metadata = {
        "contract_version": 1, "extension": extension, "extension_version": manifest["version"],
        "package_name": configuration["package_name"], "package_version": package_version,
        "kind": arguments.kind, "source": source,
        "requirements": {"mediawiki": manifest["requires"]["MediaWiki"], "php": composer["require"]["php"]},
        "archive": {"file": archive.name, "root": f"{extension}/", "sha256": digest(archive)},
        "pipeline": {"id": int(arguments.pipeline_id), "url": arguments.pipeline_url},
    }
    write_json(output / "package.json", metadata)
    print(f"Built {package_version}: {archive.stat().st_size} bytes, sha256={digest(archive)}")


def sign(directory: Path, secret_key: Path, public_key: Path) -> None:
    metadata = read_json(directory / "package.json")
    require(safe_name(metadata["extension"]), "Invalid extension identity")
    require(metadata["archive"]["file"] == f"{metadata['extension']}.tar.zst", "Unexpected archive filename")
    for name in (metadata["archive"]["file"], "package.json"):
        path = directory / name
        try:
            run("minisign", "-S", "-W", "-s", str(secret_key), "-m", str(path), stdin=subprocess.DEVNULL)
        except subprocess.CalledProcessError as error:
            # keep raw key parser output out of job logs
            diagnostic = (error.stderr or b"").lower()
            if b"secret key" in diagnostic or b"base64" in diagnostic or b"password" in diagnostic:
                raise ValueError("Minisign could not load the signing key. Check NOVA_SIGNING_KEY_B64 or NOVA_SIGNING_KEY for the complete "
                                 "unencrypted two-line secret key file, including the comment line.") from None
            raise ValueError(f"Minisign signing failed for {name} (exit {error.returncode}). "
                             "Check the noninteractive key and output directory permissions.") from None
        try:
            verify_signature(path, public_key)
        except subprocess.CalledProcessError:
            raise ValueError(f"Minisign signed {name} but verification failed. Check that NOVA_SIGNING_PUBLIC_KEY "
                             "contains the complete matching public key file.") from None


def verify_signature(path: Path, public_key: Path) -> None:
    run("minisign", "-V", "-q", "-H", "-p", str(public_key), "-m", str(path),
        "-x", f"{path}.minisig", stdin=subprocess.DEVNULL)


def validate_metadata(metadata: dict, pin: dict, mediawiki: str, php: str) -> None:
    require(type(metadata["contract_version"]) is int and metadata["contract_version"] == 1,
            "Unsupported package contract version")
    for field in ("extension", "package_name", "package_version"):
        require(safe_name(metadata[field]) and metadata[field] == pin[field], f"Unexpected {field}")
    source = metadata["source"]
    require(source["repository"] == pin["repository"], "Unexpected source repository")
    require(isinstance(source["commit"], str) and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", source["commit"]) is not None,
            "Invalid full source commit")
    require(source["commit"] == pin["commit"], "Unexpected source commit")
    version(metadata["extension_version"])
    require(isinstance(source["ref"], str) and bool(source["ref"]), "Missing source ref")
    require(type(metadata["pipeline"]["id"]) is int and metadata["pipeline"]["id"] > 0, "Invalid pipeline ID")
    require(isinstance(metadata["pipeline"]["url"], str) and metadata["pipeline"]["url"].startswith("https://"),
            "Expected HTTPS pipeline URL")
    if metadata["kind"] == "release":
        require(metadata["package_version"] == metadata["extension_version"] and
                source["ref"] == f"v{metadata['extension_version']}", "Release version mismatch")
    else:
        require(metadata["kind"] == "snapshot", "Unknown package kind")
        require(source["branch"] == source["ref"], "Snapshot ref mismatch")
        expected = f"snapshot-{metadata['pipeline']['id']}-g{source['commit'][:12]}"
        require(metadata["package_version"] == expected, "Snapshot version mismatch")
    archive = metadata["archive"]
    require(archive["file"] == f"{metadata['extension']}.tar.zst" and
            archive["root"] == f"{metadata['extension']}/", "Unexpected archive filename or root")
    require(isinstance(archive["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", archive["sha256"]) is not None,
            "Invalid archive digest")
    require(archive["sha256"] == pin["sha256"], "Archive digest differs from pin")
    compatible(metadata["requirements"]["mediawiki"], mediawiki)
    compatible(metadata["requirements"]["php"], php)


def extract(archive: Path, destination: Path, metadata: dict) -> None:
    require(not destination.exists(), f"Installation destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        temporary_path = Path(temporary)
        tar_path = temporary_path / "runtime.tar"
        run("zstd", "-q", "-d", str(archive), "-o", str(tar_path))
        staging = temporary_path / "tree"
        staging.mkdir()
        with tarfile.open(tar_path, "r:") as stream:
            members = stream.getmembers()
            seen = set()
            root = metadata["extension"]
            require(bool(members), "Empty archive")
            for member in members:
                parts = member.name.rstrip("/").split("/")
                require(parts[0] == root and all(part not in ("", ".", "..") for part in parts)
                        and "\\" not in member.name and not PurePosixPath(member.name).is_absolute(),
                        f"Unsafe archive path: {member.name}")
                require(member.isfile() or member.isdir(), f"Unsupported archive member: {member.name}")
                require(member.name.rstrip("/") not in seen, f"Duplicate archive member: {member.name}")
                require(not member.mode & 0o7000, f"Unsafe archive permissions: {member.name}")
                seen.add(member.name.rstrip("/"))
            # validate every member before creating any archive paths
            for member in members:
                target = staging / member.name
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with stream.extractfile(member) as source, target.open("xb") as output:
                        shutil.copyfileobj(source, output)
                    target.chmod(member.mode & 0o777)
        manifest = read_json(staging / root / "extension.json")
        require(manifest["name"] == root and manifest["version"] == metadata["extension_version"],
                "Shipped manifest identity/version differs from metadata")
        require(manifest["requires"]["MediaWiki"] == metadata["requirements"]["mediawiki"],
                "Shipped MediaWiki requirement differs from metadata")
        composer_path = staging / root / "composer.json"
        if composer_path.exists():
            require(read_json(composer_path)["require"]["php"] == metadata["requirements"]["php"],
                    "Shipped Composer PHP requirement differs from metadata")
        else:
            require("php" in manifest["requires"].get("platform", {}), "Missing shipped PHP requirement")
        if "platform" in manifest["requires"] and "php" in manifest["requires"]["platform"]:
            require(manifest["requires"]["platform"]["php"] == metadata["requirements"]["php"],
                    "Shipped PHP requirement differs from metadata")
        os.rename(staging / root, destination)


def verify(directory: Path, public_key: Path, pin: dict, mediawiki: str, php: str,
           destination: Path | None = None) -> dict:
    verify_signature(directory / "package.json", public_key)
    metadata = read_json(directory / "package.json")
    validate_metadata(metadata, pin, mediawiki, php)
    archive = directory / metadata["archive"]["file"]
    verify_signature(archive, public_key)
    require(digest(archive) == metadata["archive"]["sha256"], "Archive digest mismatch")
    if destination is None:
        with tempfile.TemporaryDirectory() as temporary:
            extract(archive, Path(temporary) / metadata["extension"], metadata)
    else:
        extract(archive, destination, metadata)
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    builder = commands.add_parser("build")
    builder.add_argument("--repository", type=Path, default=Path("."))
    builder.add_argument("--configuration", default="scripts/packaging/runtime.json")
    builder.add_argument("--commit", default="HEAD")
    builder.add_argument("--kind", choices=("release", "snapshot"), required=True)
    builder.add_argument("--ref", required=True)
    builder.add_argument("--pipeline-id", required=True)
    builder.add_argument("--pipeline-url", required=True)
    builder.add_argument("--output", type=Path, required=True)
    signer = commands.add_parser("sign")
    signer.add_argument("--directory", type=Path, required=True)
    signer.add_argument("--secret-key", type=Path, required=True)
    signer.add_argument("--public-key", type=Path, required=True)
    verifier = commands.add_parser("verify")
    verifier.add_argument("--directory", type=Path, required=True)
    verifier.add_argument("--public-key", type=Path, required=True)
    verifier.add_argument("--pin", type=Path, required=True)
    verifier.add_argument("--mediawiki", required=True)
    verifier.add_argument("--php", required=True)
    verifier.add_argument("--destination", type=Path)
    arguments = parser.parse_args()
    if arguments.command == "build":
        build(arguments)
    elif arguments.command == "sign":
        sign(arguments.directory, arguments.secret_key, arguments.public_key)
    else:
        metadata = verify(arguments.directory, arguments.public_key, read_json(arguments.pin),
                          arguments.mediawiki, arguments.php, arguments.destination)
        print(f"Verified {metadata['extension']} {metadata['package_version']} at {metadata['source']['commit']}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, tarfile.TarError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Package operation failed: {error}") from error
