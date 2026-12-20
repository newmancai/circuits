#!/usr/bin/env bash
source env.sh
d=$1
v=$2
bash front/compile.sh "$d" "$v"
python3 -B front/probe.py "$v" "$v" "$3"
sha256sum "$v"/*.tsv front/{probe.py,check.sh} > "$v/probe.sha256"
