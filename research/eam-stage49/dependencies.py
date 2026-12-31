"""Load the pinned Stage 42–48 dependencies from an explicit checkout map."""

from hashlib import sha256
import json
import os
from pathlib import Path
import sys


def load():
    manifest = json.loads(Path(__file__).with_name("dependencies.json").read_bytes())
    for section, files in manifest.items():
        root = Path(os.environ[section]).resolve(strict=True)
        for name, expected in files.items():
            path = root / name
            if sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError("pinned dependency differs: " + name)
        if section == "STAGE49_RESEARCH":
            os.environ["SRL44_RESEARCH_WORKSPACE"] = str(root)
        for directory in dict.fromkeys(str((root / name).parent) for name in files):
            sys.path.insert(0, directory)
