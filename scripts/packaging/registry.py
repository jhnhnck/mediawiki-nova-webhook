# SPDX-License-Identifier: MIT
"""registry | immutable GitLab package publication and pinned consumption."""

import argparse
import json
import os
import re
from pathlib import Path
import subprocess
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

import package


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


class Registry:
    def __init__(self, api_url: str, project_id: str, token: str | None = None,
                 token_header: str = "JOB-TOKEN") -> None:
        parsed = urlsplit(api_url)
        package.require(parsed.scheme == "https" and bool(parsed.netloc) and not parsed.username
                        and not parsed.password and not parsed.query and not parsed.fragment,
                        "Expected an HTTPS API URL without embedded credentials, query, or fragment")
        package.require(project_id.isascii() and project_id.isdigit() and not project_id.startswith("0"), "Expected numeric GitLab project ID")
        package.require(token_header in ("JOB-TOKEN", "DEPLOY-TOKEN", "PRIVATE-TOKEN"), "Unsupported token header")
        self.base = f"{api_url.rstrip('/')}/projects/{project_id}"
        self.headers = {token_header: token} if token else {}
        self.opener = build_opener(NoRedirect())

    def request(self, method: str, path: str, data: bytes | None = None,
                content_type: str = "application/octet-stream") -> bytes | None:
        request = Request(f"{self.base}/{path}", data=data, method=method,
                          headers={**self.headers, "Content-Type": content_type})
        try:
            with self.opener.open(request, timeout=60) as response:
                expected = 200 if method == "GET" else 201
                package.require(response.status == expected, f"Registry {method} returned unexpected HTTP status")
                return response.read()
        except HTTPError as error:
            if method == "GET" and error.code == 404:
                return None
            raise ValueError(f"Registry {method} failed: HTTP {error.code}; no files were overwritten") from None
        except URLError:
            raise ValueError(f"Registry {method} connection failed") from None

    @staticmethod
    def path(pin: dict, filename: str) -> str:
        components = [pin["package_name"], pin["package_version"], filename]
        package.require(all(package.safe_name(value) for value in components), "Unsafe registry identity or filename")
        return "packages/generic/" + "/".join(quote(value, safe="") for value in components)

    def get(self, pin: dict, filename: str) -> bytes | None:
        return self.request("GET", self.path(pin, filename))

    def put(self, pin: dict, filename: str, data: bytes) -> None:
        self.request("PUT", self.path(pin, filename), data)


def pin_from_metadata(metadata: dict) -> dict:
    pin = {field: metadata[field] for field in ("extension", "package_name", "package_version")}
    pin.update(repository=metadata["source"]["repository"], commit=metadata["source"]["commit"],
               sha256=metadata["archive"]["sha256"])
    return pin


def required_download(registry: Registry, pin: dict, filename: str, directory: Path) -> None:
    data = registry.get(pin, filename)
    package.require(data is not None, f"Incomplete registry package: missing {filename}")
    (directory / filename).write_bytes(data)


def latest_release(registry: Registry, track: dict) -> dict:
    name = track["package_name"]
    major = track["major"]
    package.require(package.safe_name(name) and package.safe_name(track["extension"]), "Invalid package identity")
    package.require(type(major) is int and major >= 0, "Expected a nonnegative integer major version")
    best = None
    page = 1
    while True:
        path = f"packages?package_type=generic&package_name={name}&per_page=100&page={page}"
        response = registry.request("GET", path)
        package.require(response is not None, "Missing package listing")
        rows = json.loads(response)
        package.require(isinstance(rows, list), "Invalid package listing")
        for row in rows:
            # GitLab's package_name filter is fuzzy
            if row["name"] != name or row["package_type"] != "generic" or row["status"] != "default":
                continue
            value = row["version"]
            if not isinstance(value, str) or not re.fullmatch(rf"{major}\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", value):
                continue
            if best is None or package.version(value) > package.version(best):
                best = value
        if len(rows) < 100:
            break
        page += 1
    package.require(best is not None, f"No stable {name} release in {major}.x")
    return dict(extension=track["extension"], repository=track["repository"], package_name=name, package_version=best)


def download(registry: Registry, pin: dict, directory: Path, public_key: Path,
             mediawiki: str, php: str, destination: Path | None = None, *, track_latest: bool = False) -> dict:
    if track_latest:
        pin = latest_release(registry, pin)
    package.require(package.safe_name(pin["extension"]), "Unsafe pinned extension identity")
    directory.mkdir(parents=True, exist_ok=False)
    for filename in ("package.json", "package.json.minisig"):
        required_download(registry, pin, filename, directory)
    package.verify_signature(directory / "package.json", public_key)
    metadata = package.read_json(directory / "package.json")
    if track_latest:
        package.require(metadata["kind"] == "release", "Expected a signed release")
        pin.update(commit=metadata["source"]["commit"], sha256=metadata["archive"]["sha256"])
    package.validate_metadata(metadata, pin, mediawiki, php)
    archive = metadata["archive"]["file"]
    for filename in (archive, f"{archive}.minisig"):
        required_download(registry, pin, filename, directory)
    return package.verify(directory, public_key, pin, mediawiki, php, destination)


def publish(registry: Registry, directory: Path, public_key: Path, mediawiki: str, php: str) -> dict:
    local = package.read_json(directory / "package.json")
    pin = pin_from_metadata(local)
    package.verify(directory, public_key, pin, mediawiki, php)
    archive = local["archive"]["file"]
    order = (archive, f"{archive}.minisig", "package.json.minisig", "package.json")
    with tempfile.TemporaryDirectory() as temporary:
        remote_directory = Path(temporary)
        existing_metadata = registry.get(pin, "package.json")
        if existing_metadata is not None:
            # an existing completion marker binds the original provenance, including on later pipelines
            verified = download(registry, pin, remote_directory / "complete", public_key, mediawiki, php)
            package.require(verified["extension_version"] == local["extension_version"] and
                            verified["requirements"] == local["requirements"] and
                            verified["source"]["ref"] == local["source"]["ref"], "Existing package metadata conflicts")
            print(f"Reused verified immutable package {pin['package_version']}")
            return verified
        existing = {filename: registry.get(pin, filename) for filename in order[:-1]}
        for filename, data in existing.items():
            if data is None:
                continue
            if filename == archive:
                package.require(data == (directory / filename).read_bytes(), "Existing archive conflicts; publication stopped")
            else:
                target_name = filename.removesuffix(".minisig")
                (remote_directory / target_name).write_bytes((directory / target_name).read_bytes())
                (remote_directory / filename).write_bytes(data)
                package.verify_signature(remote_directory / target_name, public_key)
        for filename in order:
            if filename in existing and existing[filename] is not None:
                continue
            data = (directory / filename).read_bytes()
            registry.put(pin, filename, data)
            package.require(registry.get(pin, filename) == data, f"Registry read-back differs: {filename}")
        verified = download(registry, pin, remote_directory / "read-back", public_key, mediawiki, php)
        print(f"Published and verified {pin['package_version']} sha256={pin['sha256']}")
        return verified


def announce_release(registry: Registry, metadata: dict, *, packages: Registry | None = None) -> None:
    package.require(metadata["kind"] == "release", "Only release packages get release links")
    tag = metadata["source"]["ref"]
    release_path = f"releases/{quote(tag, safe='')}"
    archive = metadata["archive"]["file"]
    pin = pin_from_metadata(metadata)
    packages = packages or registry
    links = [{"name": filename, "url": f"{packages.base}/{packages.path(pin, filename)}"}
             for filename in (archive, f"{archive}.minisig", "package.json", "package.json.minisig")]
    existing = registry.request("GET", release_path)
    if existing is None:
        body = {"tag_name": tag, "name": tag, "description": "Verified extension package; see signed package.json for provenance.",
                "assets": {"links": links}}
        registry.request("POST", "releases", json.dumps(body).encode(), "application/json")
    else:
        current = json.loads(existing)["assets"]["links"]
        for link in links:
            matches = [item for item in current if item["name"] == link["name"]]
            if matches:
                package.require(len(matches) == 1 and matches[0]["url"] == link["url"], "Existing release link conflicts")
            else:
                registry.request("POST", f"{release_path}/assets/links", json.dumps(link).encode(), "application/json")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("publish", "fetch"))
    parser.add_argument("--api-url", required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--public-key", type=Path, required=True)
    parser.add_argument("--mediawiki", required=True)
    parser.add_argument("--php", required=True)
    parser.add_argument("--token-env")
    parser.add_argument("--token-header", choices=("JOB-TOKEN", "DEPLOY-TOKEN", "PRIVATE-TOKEN"), default="JOB-TOKEN")
    parser.add_argument("--directory", type=Path)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--pin", type=Path)
    selection.add_argument("--track", type=Path, help="JSON package identity and major version for automatic updates")
    parser.add_argument("--resolved-pin", type=Path)
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--provenance", type=Path)
    parser.add_argument("--announce-release", action="store_true")
    parser.add_argument("--release-project-id")
    arguments = parser.parse_args()
    token = os.environ[arguments.token_env] if arguments.token_env else None
    package.require(not arguments.token_env or bool(token), "The selected token environment variable is empty")
    registry = Registry(arguments.api_url, arguments.project_id, token, arguments.token_header)
    if arguments.command == "publish":
        package.require(arguments.directory is not None and token is not None, "Publishing requires a directory and token")
        releases = Registry(arguments.api_url, arguments.release_project_id or arguments.project_id,
                            token, arguments.token_header)
        metadata = publish(registry, arguments.directory, arguments.public_key, arguments.mediawiki, arguments.php)
        if arguments.announce_release:
            announce_release(releases, metadata, packages=registry)
    else:
        selection_path = arguments.track or arguments.pin
        package.require(selection_path is not None and arguments.destination is not None,
                        "Fetching requires --track or --pin and a new installation destination")
        if arguments.resolved_pin:
            package.require(arguments.resolved_pin.resolve() != selection_path.resolve(), "Cannot overwrite selection")
        with tempfile.TemporaryDirectory() as temporary:
            metadata = download(registry, package.read_json(selection_path), Path(temporary) / "package",
                                arguments.public_key, arguments.mediawiki, arguments.php, arguments.destination,
                                track_latest=arguments.track is not None)
        if arguments.resolved_pin:
            package.write_json(arguments.resolved_pin, pin_from_metadata(metadata))
        if arguments.provenance:
            package.write_json(arguments.provenance, metadata)
        print(f"Installed verified {metadata['extension']} {metadata['package_version']}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Registry operation failed: {error}") from error
