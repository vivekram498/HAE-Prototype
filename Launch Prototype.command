#!/bin/bash
# Prepared by Vivek Polisetty - Knowledge & Search / Answer Engine prototype
# Double-click to start the prototype on a Mac. It opens in your web browser.
# First time only: if macOS says it "cannot be opened", right-click this file, choose Open, then Open again.
cd "$(dirname "$0")" || exit 1

PY=""
for c in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /usr/bin/python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
    PY="$c"; break
  fi
done

if [ -z "$PY" ]; then
  echo "Python 3.9 or later is needed to run the prototype (nothing else is)."
  echo "Opening https://www.python.org/downloads/ - install it, then double-click this file again."
  open "https://www.python.org/downloads/"
  read -r -p "Press Return to close this window."
  exit 1
fi

PYTHONUTF8=1 "$PY" launch_prototype.py "$@"
status=$?
if [ $status -ne 0 ]; then
  read -r -p "Something went wrong (see above). Press Return to close this window."
fi
exit $status
