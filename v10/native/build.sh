#!/bin/bash
source env.sh
sha256sum --quiet -c planO/client.sha256
mkdir -p single_cpu
python3 -B native/schema.py single_cpu/model.hpp
g++ -std=c++17 -Wall -Wextra -O3 -ffp-contract=off -Isingle_cpu native/driver.cpp -l:libcrypto.so.3 -o single_cpu/simulate
sha256sum single_cpu/{simulate,model.hpp} native/{schema.py,driver.cpp,build.sh} planO/client planO/client.sha256 >single_cpu/compiled.sha256
echo ONE_INPUT_READY
