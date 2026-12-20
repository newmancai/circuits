#!/usr/bin/env bash
set -eu
# Use the exact public source revisions used by the local checks. No sudo.
deps=${DEPS:-$PWD}
ns=${NGSPICE_DIR:-$CKTSO_DIR/ngspice-47}
if [[ ! -f "$ns/src/maths/KLU/amd_order.c" ]];then
  ns=$PWD/ngspice-47
  if [[ ! -f "$ns/src/maths/KLU/amd_order.c" ]];then
    echo "894e649651f1838a14095e5a5439e7d3aa63e87ede14d283173fda4fcdef675f  $deps/ngspice-47.tar.gz" | sha256sum -c -
    tar -xzf "$deps/ngspice-47.tar.gz" ngspice-47/src/maths/KLU ngspice-47/src/include/ngspice
  fi
fi
if [[ ! -f libamd810.so ]];then
  gcc -O3 -std=gnu11 -fPIC -shared -I"$ns/src/include" "$ns"/src/maths/KLU/amd_*.c -lm -o libamd810.so
fi
if [[ ! -f libnd810.so ]];then
  echo "76faebe03f6c963127dbb73c13eab58c9a3faeae48779f049066a21c087c5db2  $deps/metis-5.1.0.tar.gz" | sha256sum -c -
  mkdir -p ext
  tar -xzf "$deps/metis-5.1.0.tar.gz" -C ext metis-5.1.0/GKlib metis-5.1.0/include metis-5.1.0/libmetis
  m=ext/metis-5.1.0
  gcc -std=gnu11 -O3 -fPIC -shared -DNDEBUG -DNDEBUG2 -DLINUX -I"$m/GKlib" -I"$m/include" -I"$m/libmetis" "$m"/GKlib/*.c "$m"/libmetis/*.c -lm -o libnd810.so
fi
sha256sum libamd810.so libnd810.so
