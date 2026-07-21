#!/bin/sh
# Start a local Grafana with the Hall D validation dashboard provisioned.
#
#     sh grafana/run_grafana.sh
#
# Opens on http://localhost:3000 with anonymous read access. The container
# reads results/validations.sqlite from this repo (read-only), so panels
# update as validations run. Stop and remove with:
#
#     docker rm -f halld-grafana

REPO="$(cd "$(dirname "$0")/.." && pwd)"

docker run -d --name halld-grafana -p 3000:3000 \
    -e GF_INSTALL_PLUGINS=frser-sqlite-datasource \
    -e GF_AUTH_ANONYMOUS_ENABLED=true \
    -e GF_AUTH_ANONYMOUS_ORG_ROLE=Viewer \
    -v "$REPO/grafana/provisioning:/etc/grafana/provisioning:ro" \
    -v "$REPO/grafana/dashboards:/etc/grafana/dashboards:ro" \
    -v "$REPO/results:/var/lib/halld-results:ro" \
    grafana/grafana-oss:11.6.0
