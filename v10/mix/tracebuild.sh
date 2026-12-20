#!/bin/bash
source env.sh
v=$1
ng=${2:-service47}
if [[ ! -e "$ng/client.sha256" ]];then bash reuse/build.sh "$ng";fi
bash mix/build.sh "$v"
python3 -B mix/events.py "$ng" "$v"
bash devices5/link.sh "$v" "$ng"
sha256sum "$v"/{broker,broker.cu,mix.o,mix.ispc} mix/{generate.py,build.sh,events.py,group.inc} "$ng/ngspice-47/src/maths/ni/niiter.c" >> "$v/client.sha256"
echo TRACE_OK
