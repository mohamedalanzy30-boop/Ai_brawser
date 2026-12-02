#!/usr/bin/env bash
# Push tools/srq/ladder/kaggle/train.py as a Kaggle notebook and run it on a T4 x2 (needs the kaggle CLI >= 1.8 and a token in
# ~/.kaggle/access_token or KAGGLE_API_TOKEN). Every push = a new version that resumes from the previous version's checkpoints.
#   KUSER=basil64 SLUG=aib-ladder BRANCH=main MODELS="lite lite_s" STEPS= QAT_STEPS= VIDEOS=all bash push.sh
# smoke test: SLUG=aib-ladder-smoke STEPS=300 QAT_STEPS=50 MODELS=lite_s VIDEOS=2 bash push.sh
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
KAGGLE=${KAGGLE:-kaggle}
: "${KUSER:?set KUSER to the Kaggle user name}"
SLUG=${SLUG:-aib-ladder}; D=$(mktemp -d)
python3 - "$HERE/train.py" "$D/train.py" <<'EOF'
import os, re, sys
s = open(sys.argv[1]).read()
for k in ('BRANCH', 'MODELS', 'PRESET', 'STEPS', 'QAT_STEPS', 'EVERY', 'MAX_HOURS', 'VIDEOS'):
    if k in os.environ:
        s = re.sub(r"'%s': '[^']*'" % k, "'%s': '%s'" % (k, os.environ[k]), s, count=1)
open(sys.argv[2], 'w').write(s)
EOF
# the notebook's own previous output is attached as input (resume); not on the very first push
SRC='[]'; $KAGGLE kernels status "$KUSER/$SLUG" >/dev/null 2>&1 && SRC="[\"$KUSER/$SLUG\"]"
cat > "$D/kernel-metadata.json" <<EOF
{"id": "$KUSER/$SLUG", "title": "$SLUG", "code_file": "train.py", "language": "python", "kernel_type": "script",
 "is_private": true, "enable_gpu": true, "enable_internet": true, "dataset_sources": ${DATASETS:-[]}, "kernel_sources": $SRC,
 "competition_sources": []}
EOF
$KAGGLE kernels push -p "$D" --accelerator NvidiaTeslaT4
echo "status: $KAGGLE kernels status $KUSER/$SLUG   log/output: $KAGGLE kernels output $KUSER/$SLUG -p out/"
