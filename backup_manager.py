"""Review only complete program-only rollback copies. No scheduled deletion."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat
import sys
import threading

from PySide6.QtCore import QFile, QObject, Property, Signal, Slot

_NAME = re.compile(r"\.DesktopStats\.backup-(?:[0-9a-f]{32}|preview\d+-(?:[0-9a-f]{32}|before-preview\d+(?:-[0-9a-f]{12})?))")
_POINTER = re.compile(r"profile-location\.json(?:\.backup-\d{8}-\d{6})?")
_ROOT_FILES = frozenset(("DesktopStats.exe", "Install.cmd", "Uninstall.cmd", "README.md",
                         "CHANGELOG.md", "LICENSE", "LICENSING.md", "NOTICE",
                         "THIRD_PARTY_LICENSES.txt", "THIRD_PARTY_NOTICES.md"))


@dataclass(frozen=True)
class Copy:
    path: Path
    version: tuple
    size: int
    identity: tuple

    @property
    def label(self):
        major, minor, patch, preview = self.version
        return f"{major}.{minor}.{patch} p{preview}"


def _regular(info):
    return (not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            and not stat.S_ISLNK(info.st_mode))


def _check(path, parent):
    if not _NAME.fullmatch(path.name) or path.parent != parent:
        return
    root = path.lstat()
    if not _regular(root) or not stat.S_ISDIR(root.st_mode) or path.resolve(strict=True) != path:
        return
    # scandir never follows a directory not yet checked for reparse attributes.
    stack, files, folders, size = [path], set(), set(), 0
    while stack:
        folder = stack.pop()
        with os.scandir(folder) as entries:
            for entry in entries:
                info = entry.stat(follow_symlinks=False)
                item = Path(entry.path)
                name = item.relative_to(path).as_posix()
                if not _regular(info) or len(files)+len(folders) > 8000:
                    return
                if stat.S_ISDIR(info.st_mode):
                    if name.split("/")[0] not in ("source", "_internal"):
                        return
                    folders.add(name)
                    stack.append(item)
                elif stat.S_ISREG(info.st_mode):
                    if (item.name.casefold() in {"preferences.json", "positions.json", "preferences.backup.json",
                            ".desktopstats-profile.json", "state.txt", "latest.json", "app.log"} or
                            ".sqlite" in name.casefold() and not name.casefold().endswith(".pyd")):
                        return
                    if _POINTER.fullmatch(name):
                        if info.st_size > 2048:
                            return
                        fields = json.loads(item.read_text("utf-8-sig"))
                        if not isinstance(fields, dict) or set(fields) != {"schema","profile_id","directory"}:
                            return
                    elif name == "install-manifest.json":
                        if info.st_size > 2_000_000:
                            return
                    elif name in _ROOT_FILES or name.startswith(("source/", "_internal/")):
                        files.add(name)
                    else:
                        return
                    size += info.st_size
                else:
                    return
    manifest = json.loads((path/"install-manifest.json").read_text("utf-8-sig"))
    if (not isinstance(manifest, list) or not all(isinstance(m, str) for m in manifest)
            or len(manifest) != len(set(manifest))
            or set(manifest)-{"profile-location.json"} != files
            or not {"DesktopStats.exe", "source/product_version.py", "source/app.py"} <= files
            or not any(k.startswith("_internal/") for k in files)
            or folders - {"source/qa-private", "source/qa-private/redesign16"} != {str(p).replace("\\","/") for f in files for p in Path(f).parents if str(p) != "."}):
        return
    product = path/"source/product_version.py"
    if product.stat().st_size > 256:
        return
    match = re.fullmatch(r'VERSION\s*=\s*"(\d+)\.(\d+)\.(\d+)-preview\.(\d+)"',
                         product.read_text("utf-8-sig").strip())
    if match:
        return Copy(path, tuple(map(int, match.groups())), size,
                    (root.st_dev, root.st_ino, root.st_mtime_ns))


def inventory(parent):
    parent = Path(parent).absolute()
    if not _regular(parent.lstat()) or parent.resolve(strict=True) != parent:
        raise ValueError("Unsupported application directory")
    valid, skipped = [], 0
    for folder in parent.iterdir():
        if not folder.name.lstrip(".").startswith(("DesktopStats.backup-", "DesktopStats.failed-", "DesktopStats.update-")):
            continue
        try:
            backup = _check(folder, parent)
        except (OSError, ValueError, RuntimeError, TypeError):
            backup = None
        if backup:
            valid.append(backup)
        else:
            skipped += 1
    valid.sort(key=lambda r:(r.version, r.identity[-1]), reverse=True)
    # Keep all copies of the newest three distinct versions.
    protected = set(list(dict.fromkeys(row.version for row in valid))[:3])
    return ([row for row in valid if row.version in protected],
            [row for row in valid if row.version not in protected], skipped)


def recycle(parent, selected):
    # Re-check the entire protected set, then each exact path right before moving.
    current = inventory(parent)[1]
    if not selected or list(selected) != current:
        raise ValueError("Inventory changed")
    moved = 0
    for copy in selected:
        if _check(copy.path, parent) != copy:
            break
        success, _ = QFile.moveToTrash(str(copy.path))
        if not success:
            break
        moved += 1
    return moved


class BackupManager(QObject):
    changed = Signal()
    _finished = Signal(object)
    state = Property("QVariantMap", lambda self: self._state, notify=changed)

    def __init__(self, parent):
        super().__init__(parent)
        self._state, self._selected = {}, []
        self._finished.connect(self._done)

    @Slot(bool)
    def review(self, confirmed):
        if self._state.get("busy") or confirmed and not self._selected:
            return
        selected, self._selected = self._selected, []
        self._state = dict(busy=True)
        self.changed.emit()

        def work():
            try:
                parent = Path(os.environ["LOCALAPPDATA"])/"Programs"
                if (not getattr(sys, "frozen", False) or os.environ.get("DESKTOP_STATS_DATA")
                        or Path(sys.executable).resolve() != parent/"DesktopStats/DesktopStats.exe"):
                    raise ValueError("Requires a local install")
                if confirmed:
                    moved = recycle(parent, selected)
                    status = dict(moved=moved, requested=len(selected))
                    items = []
                else:
                    keep, items, excluded = inventory(parent)
                    status = dict(kept=", ".join(b.label for b in keep), excluded=excluded,
                                  names=", ".join(b.label for b in items), count=len(items),
                                  gib=f"{sum(b.size for b in items)/1024**3:.2f}")
            except (OSError, RuntimeError, ValueError, KeyError, TypeError):
                status, items = dict(error=True), []
            self._finished.emit((status, items))

        threading.Thread(target=work, name="backup-review", daemon=True).start()

    @Slot(object)
    def _done(self, result):
        self._state, self._selected = result
        self.changed.emit()
