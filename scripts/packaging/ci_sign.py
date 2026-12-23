# SPDX-License-Identifier: MIT
"""Sign checked artifacts with a masked GitLab variable or a legacy file variable."""

import base64
import os
from pathlib import Path
import tempfile

import package


def main() -> None:
    directory = Path(".build/checked")
    public = Path(os.environ["NOVA_SIGNING_PUBLIC_KEY"])
    encoded = os.environ.pop("NOVA_SIGNING_KEY_B64", None)
    if encoded is None:
        secret = os.environ.get("NOVA_SIGNING_KEY")
        package.require(bool(secret) and Path(secret).is_file(), "Missing CI signing key")
        package.sign(directory, Path(secret), public)
        return

    try:
        data = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise ValueError("NOVA_SIGNING_KEY_B64 must contain single-line Base64") from None
    package.require(bool(data), "Empty NOVA_SIGNING_KEY_B64")
    with tempfile.NamedTemporaryFile(dir="/tmp") as secret:
        secret.write(data)
        secret.flush()
        package.sign(directory, Path(secret.name), public)


if __name__ == "__main__":
    try:
        main()
    except (KeyError, OSError, ValueError) as error:
        raise SystemExit(f"CI signing failed: {error}") from error
