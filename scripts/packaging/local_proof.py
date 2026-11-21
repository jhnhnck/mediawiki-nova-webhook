# SPDX-License-Identifier: MIT
"""local_proof | disposable signing and reproducible archive proof."""

import argparse
from pathlib import Path
import subprocess
import tempfile
import time

import package


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--commit", default="HEAD")
    parser.add_argument("--ref", default="REL1_46")
    parser.add_argument("--mediawiki", required=True)
    parser.add_argument("--php", required=True)
    arguments = parser.parse_args()
    package.require(not arguments.output.exists() and not arguments.destination.exists(),
                    "Proof output and installation destination must be new paths")
    started = time.monotonic()
    arguments.output.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as temporary:
        secret_key = Path(temporary) / "disposable.secret"
        public_key = arguments.output / "disposable.pub"
        package.run("minisign", "-G", "-W", "-s", str(secret_key), "-p", str(public_key))
        options = dict(repository=Path("."), configuration="scripts/packaging/runtime.json",
                       commit=arguments.commit, kind="snapshot", ref=arguments.ref, pipeline_id="1",
                       pipeline_url="https://example.test/local-proof")
        first = arguments.output / "package"
        second = arguments.output / "rebuild"
        package.build(argparse.Namespace(**options, output=first))
        package.build(argparse.Namespace(**options, output=second))
        metadata = package.read_json(first / "package.json")
        archive = metadata["archive"]["file"]
        package.require(package.digest(first / archive) == package.digest(second / archive),
                        "Rebuilding produced different archive bytes")
        package.sign(first, secret_key, public_key)
        pin = {field: metadata[field] for field in ("extension", "package_name", "package_version")}
        pin.update(repository=metadata["source"]["repository"], commit=metadata["source"]["commit"],
                   sha256=metadata["archive"]["sha256"])
        package.write_json(arguments.output / "pin.json", pin)
        package.verify(first, public_key, pin, arguments.mediawiki, arguments.php, arguments.destination)
    print(f"Reproducible, signed, verified installation completed in {time.monotonic() - started:.2f}s")
    print("The disposable secret key has been removed; these artifacts are local test data only")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Local proof failed: {error}") from error
