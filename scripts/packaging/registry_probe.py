# SPDX-License-Identifier: MIT
"""Exercise a checked snapshot against the distribution project's registry."""

import os
from pathlib import Path
import tempfile
from urllib.error import HTTPError
from urllib.request import Request

import package
import registry


def check_duplicate(writer: registry.Registry, pin: dict, data: bytes) -> None:
    # retry identical bytes to preserve the package even if duplicates are allowed
    url = f"{writer.base}/{writer.path(pin, 'package.json')}"
    request = Request(url, method="PUT", data=data,
                      headers={**writer.headers, "Content-Type": "application/octet-stream"})
    try:
        with writer.opener.open(request, timeout=60) as response:
            raise ValueError(f"Duplicate accepted, HTTP {response.status}")
    except HTTPError as error:
        body = error.read(4096).lower()
        package.require(error.code in (400, 409, 422) and
                        any(message in body for message in (b"duplicate", b"already exists", b"already been taken")),
                        f"Duplicate rejection not confirmed, HTTP {error.code}")
        print(f"Duplicate filename rejected, HTTP {error.code}")


def probe(directory: Path, writer: registry.Registry, reader: registry.Registry) -> None:
    metadata = package.read_json(directory / "package.json")
    package.require(metadata["kind"] == "snapshot" and metadata["source"]["ref"] == "REL1_46"
                    and metadata["source"]["commit"] == os.environ["CI_COMMIT_SHA"]
                    and metadata["pipeline"]["id"] == int(os.environ["CI_PIPELINE_ID"]),
                    "Expected this pipeline's checked snapshot")
    pin = registry.pin_from_metadata(metadata)
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        secret = root / "disposable.key"
        public = root / "disposable.pub"
        package.run("minisign", "-G", "-W", "-s", str(secret), "-p", str(public))
        package.sign(directory, secret, public)
        secret.unlink()
        targets = (public, (directory / "mediawiki-version.txt").read_text().strip(),
                   (directory / "php-version.txt").read_text().strip())
        registry.publish(writer, directory, *targets)
        check_duplicate(writer, pin, (directory / "package.json").read_bytes())
        registry.download(reader, pin, root / "anonymous", *targets)
        print("Anonymous download, signatures, SHA-256 and extraction verified")


if __name__ == "__main__":
    project = os.environ["NOVA_PACKAGE_PROJECT_ID"]
    api = os.environ["NOVA_PACKAGE_API_URL"]
    package.require(project != os.environ["CI_PROJECT_ID"] and os.environ["NOVA_PUBLISH_ENABLED"] == "false",
                    "Expected a separate registry with production publishing disabled")
    probe(Path(".build/checked"), registry.Registry(api, project, os.environ["CI_JOB_TOKEN"]),
          registry.Registry(api, project, None))
