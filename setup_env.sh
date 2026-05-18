#!/usr/bin/env bash
# Setup script for the cloud environment hosting the EasyEssay routine.
# Runs once when the environment is built; the result is cached across runs.
# Paste the contents of this file into the "Setup script" field of the
# cloud environment at https://claude.ai/code/routines
set -euo pipefail

# The repo is not yet cloned at setup-script time, so install our deps directly
# rather than relying on requirements.txt.
pip install --no-cache-dir \
  "pyyaml>=6.0" \
  "requests>=2.31" \
  "feedparser>=6.0" \
  "python-dotenv>=1.0"

# Sanity check: confirm the claude CLI is available (it should be pre-installed
# in the routine sandbox; this just surfaces a clear error if not).
command -v claude >/dev/null || { echo "claude CLI not found in PATH" >&2; exit 1; }

echo "EasyEssay setup complete."
