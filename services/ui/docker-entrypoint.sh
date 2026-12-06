#!/bin/sh
set -eu
API_URL="${API_BASE_URL:-/api}"
cat <<EOF > /usr/share/nginx/html/config.js
window.__APP_CONFIG__ = { API_BASE_URL: "${API_URL}" };
EOF
exec nginx -g "daemon off;"
