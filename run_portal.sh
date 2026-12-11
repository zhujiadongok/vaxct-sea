#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/osean_neo4j/web_portal"
python3 server.py --host 127.0.0.1 --port 8080
