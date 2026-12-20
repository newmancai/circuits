#!/bin/bash
source env.sh
test -z "$(nvidia-smi -i "$CUDA_VISIBLE_DEVICES" --query-compute-apps=pid --format=csv,noheader)"
mkdir ablate
for p in 1 2 3;do
 for tag in default original row_scale row_back old_panel cpu_map pageable no_graph;do
  vars=()
  case $tag in
    original) vars=(OLD_NORM=1 OLD_BACK=1 OLD_PANEL=1 CPU_MAP=1 NO_GRAPH=1 PAGEABLE=1);;
    row_scale) vars=(OLD_NORM=1);;
    row_back) vars=(OLD_BACK=1);;
    old_panel) vars=(OLD_PANEL=1);;
    cpu_map) vars=(CPU_MAP=1);;
    pageable) vars=(PAGEABLE=1);;
    no_graph) vars=(NO_GRAPH=1);;
  esac
  env "${vars[@]}" ./solver "$MTX_DIR/ASIC_100k.mtx" 7 auto 0 8 7 static > "ablate/$tag-$p.log"
  echo "$p $tag $(tail -1 ablate/$tag-$p.log)"
 done
done
bash trace.sh trace5 5 0 0
bash trace.sh trace6 6 0 2048
bash trace.sh trace7 7 auto 0
grep DMMA code.sass > mma.txt
ldd ./solver > linked.txt
