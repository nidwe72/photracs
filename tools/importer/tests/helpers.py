"""Test helpers: a copy of the UI-test snapshot with V0039 applied, and
small export folders written from dicts."""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
IMPORTER = os.path.dirname(HERE)
REPO = os.path.dirname(os.path.dirname(IMPORTER))  # the repo holding tools/importer and its A scripts
MIGRATIONS_APP = os.path.join(REPO, 'src', 'main', 'resources', 'db', 'migrations-app')


def find_workspace():
    """The workspace (cyrodracs_docs dev/howtos.md, "Find the workspace from a
    script or test"): $CYRODRACS_WORKSPACE, else the first folder above these
    tests that holds cyrodracs_db/."""
    env = os.environ.get('CYRODRACS_WORKSPACE')
    if env:
        return os.path.abspath(env)
    d = HERE
    while not os.path.isdir(os.path.join(d, 'cyrodracs_db')):
        if os.path.dirname(d) == d:
            raise RuntimeError(f'workspace not found (no cyrodracs_db/ above {HERE}; set CYRODRACS_WORKSPACE)')
        d = os.path.dirname(d)
    return d


WORKSPACE = find_workspace()
SNAPSHOT = os.path.join(WORKSPACE, 'photracs_tests_ui', 'snapshot', 'photracs.db')
V0039 = os.path.join(MIGRATIONS_APP, 'A0039__sources_and_key_history.py')
PILOT = os.path.join(IMPORTER, 'exports', 'pilot-2026-12-17')
sys.path.insert(0, IMPORTER)


def snapshot_copy(folder, with_v0039=True):
    """A copy of the snapshot (never the snapshot itself); V0039 applied to the
    copy when the snapshot does not have it yet."""
    path = os.path.join(folder, 'db.db')
    src = sqlite3.connect(f'file:{SNAPSHOT}?mode=ro', uri=True)
    dst = sqlite3.connect(path)
    src.backup(dst)
    src.close()
    has = dst.execute("SELECT 1 FROM db_migration WHERE version = 'V0039'").fetchone()
    dst.close()
    if with_v0039 and not has:
        subprocess.run([sys.executable, V0039, path], check=True, stdout=subprocess.DEVNULL)
    return path


def write_export(folder, files):
    """files: {name: [records]} or {name: {'records': [...], extra lists}}."""
    os.makedirs(folder, exist_ok=True)
    for name, body in files.items():
        data = {'export': name, 'format_version': 1, 'generated': '2026-12-17', 'makers': ['leitz']}
        data.update(body if isinstance(body, dict) else {'records': body})
        with open(os.path.join(folder, name), 'w', encoding='utf-8') as f:
            yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
    return folder


class TempDir:
    def __enter__(self):
        self.path = tempfile.mkdtemp(prefix='lens-import-test-')
        return self.path

    def __exit__(self, *a):
        shutil.rmtree(self.path, ignore_errors=True)
