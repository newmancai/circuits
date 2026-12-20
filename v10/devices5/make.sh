#!/usr/bin/env bash
source env.sh
v=$1
test ! -e "$v"
bash devices5/compile.sh "$v"
bash devices5/link.sh "$v" "${2:-sim47}"
if [[ $# -ge 4 ]];then bash devices5/run.sh "$3" "$4" "$v";fi
