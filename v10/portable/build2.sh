#!/usr/bin/env bash
set -euo pipefail
source env.sh
mode=${1:-all}
case "$mode" in all|cpu|service) ;; *) echo "build2.sh all|cpu|service"; exit 64;; esac
(cd publicsrc/task2;sha256sum -c SHA256SUMS >/dev/null)
echo "63e7d61037849fa1ed644f0398d21740ee9f880b9bf81f017c65eebe1d42c02b  archives/ispc-v1.30.0-linux.tar.gz" | sha256sum -c -
mkdir -p ext
if [[ ! -x ext/ispc-v1.30.0-linux/bin/ispc ]];then tar -xzf archives/ispc-v1.30.0-linux.tar.gz -C ext;fi
grep -qw avx512f /proc/cpuinfo || { echo "requires Xeon with AVX-512";exit 3; }
if [[ "$mode" == service ]];then tree=service47;else tree=fork47;fi
if [[ ! -f "$tree/client.sha256" ]];then bash reuse/build.sh "$tree";fi
if [[ "$mode" != cpu && ! -x vmos5/broker ]];then
 if [[ -e "$tree/engine.sha256" ]];then echo "use service mode in a fresh tree";exit 4;fi
 if [[ ! -f vmos3/vector.sha256 ]];then VOPT=slimvec ISPC_TARGET=avx512spr-x8 bash devices5/compile.sh vmos3;fi
 bash devices5/mbbuild.sh vmos5 vmos3 "$tree"
fi
if [[ "$mode" != cpu && ! -e mixed1/client.sha256 ]];then
 bash mix/build.sh mixed1
fi
if [[ "$mode" != cpu && ! -f fleet1/client.sha256 ]];then
 bash fleet/build.sh fleet1 mixed1
fi
if [[ "$mode" != service && ! -f factor1/engine.sha256 ]];then
 if [[ ! -f wide16full/vector.sha256 ]];then bash engine/objects.sh wide16full vector;fi
 if [[ ! -f strict16/vector.sha256 ]];then bash engine/objects.sh strict16 exact;fi
 if [[ ! -f lvec1/fields.sha256 ]];then bash engine/lower.sh lvec1 wide16full guardstore "$tree";fi
 if [[ ! -f lex1/fields.sha256 ]];then bash engine/lower.sh lex1 strict16 guardstore "$tree";fi
 bash engine/hybrid.sh factor1 lvec1obj lex1obj "$tree"
 sha256sum -c factor1/engine.sha256 >/dev/null
fi
if [[ "$mode" != service && ! -f align1/engine.sha256 && "${WITH_ALIGNED:-1}" == 1 ]];then
 ALIGNED_MATH=1 bash engine/hybrid.sh align1 lvec1obj lex1obj "$tree"
 sha256sum -c align1/engine.sha256 >/dev/null
fi
if [[ "$mode" != service && "${WITH_SNAPSHOT:-0}" == 1 && ! -f cohort1/engine.sha256 ]];then
 test -f align1_obj/vector.sha256
 H2_DC_FORK=1 H2_FALLBACK=1 bash engine/build.sh cohort1 "$tree" align1_obj vector
 sha256sum checkpoint/*.inc checkpoint/patch.py >>cohort1/engine.sha256
 sha256sum -c cohort1/engine.sha256 >/dev/null
fi
if [[ "$mode" != cpu && "${WITH_TRACES:-0}" == 1 && ! -f trace1/client.sha256 ]];then
 bash mix/tracebuild.sh trace1 service47
fi
echo BUILD2_OK
