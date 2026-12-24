"""Set values in ``Configuration()`` for the time of a test."""
from copy import deepcopy
from typing import Any, Dict, Tuple

from ovos_config.config import Configuration

Snapshot = Tuple[Dict[str, Any], Dict[str, Any]]


def patch_section(section: str, values: Dict[str, Any]) -> Snapshot:
    """Set keys of a section, such as ``intents``, in the runtime patch.

    ``Configuration()[section][key] = value`` is not enough: the next write to
    any top key merges the config files again, and the value is lost.

    Returns:
        The section before the write, for ``restore_section``.
    """
    cfg = Configuration()
    patched = Configuration._Configuration__patch.get(section) or {}
    before = deepcopy((patched, cfg[section] or {}))
    cfg[section] = {**patched, **values}
    return before


def restore_section(section: str, before: Snapshot) -> None:
    """Undo ``patch_section``."""
    patched, merged = deepcopy(before)
    cfg = Configuration()
    cfg[section] = patched
    # a merge that does not copy the layers has written the patch into the first
    # layer that has the section, and the merged section is that same dict
    live = cfg[section]
    live.clear()
    live.update(merged)
