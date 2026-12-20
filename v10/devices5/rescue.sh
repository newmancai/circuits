#!/usr/bin/env bash
source env.sh
v=$1
d=$2
t=${3:-vmos3}
bash devices5/recbuild.sh "$v" "$t"
bash devices5/run.sh "$d" rescue "$v"
