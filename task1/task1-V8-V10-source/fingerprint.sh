#!/bin/bash
source env.sh
folder=$1
for exe in solver v10_open;do
  src="$folder/$exe"
  printf "%s GPU_sass " "$exe";cuobjdump -sass "$src" |sha256sum
  printf "%s CPU_text " "$exe";objdump -j .text -s "$src" |tail -n +5 |sha256sum
  printf "%s host_rodata " "$exe";objdump -j .rodata -s "$src" |tail -n +5 |sha256sum
done
