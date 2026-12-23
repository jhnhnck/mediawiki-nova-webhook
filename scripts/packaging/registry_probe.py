# SPDX-License-Identifier: MIT
"""One-off registry test against the REL1_46 commit verified by pipeline 8."""

import argparse
import json
import os
from pathlib import Path
import tempfile
from urllib.error import HTTPError
from urllib.request import Request

import package
import registry

SOURCE = "dfbce9acca980e882cd4f3090cd03f0b0f5bddf0"
CI_API = "https://gitlab.xffxe4.lol/api/v4"
API = "https://gitlab.auroch-vector.ts.net/api/v4"


def probe(root, writer, reader):
    output = root / "snapshot"
    secret = root / "disposable.key"
    public = Path("disposable.pub")
    package.build(argparse.Namespace(
        repository=Path("."), configuration="scripts/packaging/runtime.json",
        commit=SOURCE, kind="snapshot", ref="REL1_46", output=output,
        pipeline_id=os.environ["CI_PIPELINE_ID"], pipeline_url=os.environ["CI_PIPELINE_URL"]))
    package.run("minisign", "-G", "-W", "-s", str(secret), "-p", str(public))
    package.sign(output, secret, public)
    secret.unlink()
    metadata = package.read_json(output / "package.json")
    pin = registry.pin_from_metadata(metadata)
    package.write_json(Path("probe-pin.json"), pin)
    targets = (public, "1.46.0", "8.4.29")
    registry.publish(writer, output, *targets)

    # retry identical bytes so an unexpectedly allowed duplicate cannot change the contents
    name = "package.json"
    request = Request(writer.base + "/" + writer.path(pin, name), method="PUT",
                      data=(output / name).read_bytes(),
                      headers={**writer.headers, "Content-Type": "application/octet-stream"})
    rejected = False
    try:
        with writer.opener.open(request, timeout=60) as response:
            print("Duplicate accepted, HTTP", response.status)
    except HTTPError as error:
        body = error.read(4096).lower()
        rejected = error.code in (400, 409, 422) and (
            b"duplicate" in body or b"already" in body or b"taken" in body)
        print("Duplicate PUT HTTP", error.code, "confirmed rejection:", rejected)

    registry.download(reader, pin, root / "anonymous", *targets)
    print("Anonymous download, signatures, SHA-256 and extraction verified")
    package.require(rejected, "Duplicate rejection not confirmed")


if __name__ == "__main__":
    package.require(os.environ["CI_API_V4_URL"] == CI_API and os.environ["CI_PROJECT_ID"] == "12",
                    "Unexpected registry")
    package.require(package.run("git", "merge-base", "HEAD", SOURCE).decode().strip() == SOURCE,
                    "Expected the verified source commit in branch history")
    reader = registry.Registry(API, "12")
    project = json.loads(reader.request("GET", "") or b"{}")
    package.require(project.get("id") == 12 and project.get("path_with_namespace") == "jhn/mediawiki-nova-webook",
                    "Unexpected internal GitLab project")
    with tempfile.TemporaryDirectory() as directory:
        probe(Path(directory), registry.Registry(API, "12", os.environ["CI_JOB_TOKEN"]), reader)
