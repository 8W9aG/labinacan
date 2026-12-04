"""Keep the social state in the site's R2 bucket (#8871).

The deploy kept the state in the GitHub Actions cache. GitHub evicts a cache when the repo
uses more than 10 GB, and it scopes each cache to the ref that saved it. So a deploy often
found no state, seeded every entry and posted nothing. A paper published then was never
posted. A bucket has no eviction and no ref scope, so the state now stays in the bucket, at
:data:`STATE_KEY`. ``deploy --delete`` never deletes it
(:data:`labinacan.sync.r2.PROTECTED_PREFIXES`).

The state holds only public data: the URLs of the entries and the ids of their posts.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

STATE_KEY = ".social/x.json"  # the state's key in the bucket


def fetch_state(client: Any, bucket: str, path: Path, key: str = STATE_KEY) -> bool:
    """Download the state at ``key`` to ``path``.

    Args:
        client: An S3 client for the bucket.
        bucket: The bucket.
        path: The local state file. Its folder is made if it is missing.
        key: The state's key in the bucket.

    Returns:
        True when the state was downloaded. False when the bucket has none: then ``path``
        is not changed.

    Raises:
        botocore.exceptions.ClientError: On any other error, such as a refused key.
    """
    from botocore.exceptions import ClientError

    try:
        body = client.get_object(Bucket=bucket, Key=key)["Body"].read()
    except ClientError as error:
        if error.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
            return False
        raise
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(body)
    return True


def push_state(client: Any, bucket: str, path: Path, key: str = STATE_KEY) -> None:
    """Upload the state at ``path`` to ``key``.

    Args:
        client: An S3 client for the bucket.
        bucket: The bucket.
        path: The local state file.
        key: The state's key in the bucket.
    """
    client.put_object(
        Bucket=bucket,
        Key=key,
        Body=Path(path).read_bytes(),
        ContentType="application/json",
        CacheControl="no-store",
    )
