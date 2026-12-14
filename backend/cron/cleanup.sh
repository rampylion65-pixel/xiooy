#!/usr/bin/env bash
set -euo pipefail
find /var/lib/xiooy/downloads -mindepth 1 -maxdepth 2 -type f -mmin +180 -delete
find /var/lib/xiooy/downloads -mindepth 1 -maxdepth 1 -type d -empty -delete
