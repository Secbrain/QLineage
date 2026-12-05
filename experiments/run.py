"""Run the configured benchmark from the project directory."""
import os
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
env = dict(os.environ, PYTHONPATH=str(root / "src"))
subprocess.run([sys.executable, "-m", "qlineage", "benchmark", *sys.argv[1:]],
               cwd=root, env=env, check=True)
