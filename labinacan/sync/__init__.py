"""Deploy the built site to Cloudflare R2 (the ``deploy`` command, :mod:`labinacan.cli`)."""

from labinacan.sync.r2 import (
    R2Config,
    SyncPlan,
    cache_control_for,
    delete_keys,
    make_client,
    sync_directory,
)

__all__ = [
    "R2Config",
    "SyncPlan",
    "cache_control_for",
    "delete_keys",
    "make_client",
    "sync_directory",
]
