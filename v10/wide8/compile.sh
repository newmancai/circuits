#!/bin/bash
source env.sh
bash wide8/build.sh
for key in R Q T;do
 dst=plan$key
 if [[ ! -e "$dst/client.sha256" ]];then
   bash stencil/build.sh "$dst" pairs "width${key}_obj"
 fi
 sha256sum --quiet -c "$dst/client.sha256"
done
echo NATIVE_512_OK
