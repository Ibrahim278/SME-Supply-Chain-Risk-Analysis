#!/bin/sh
# Install srmf from volume-mounted source (editable installs break with volume mounts)
pip install --no-cache-dir -e lib/srmf/
exec "$@"
