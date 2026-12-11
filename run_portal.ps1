$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\osean_neo4j\web_portal"
python server.py --host 127.0.0.1 --port 8080
