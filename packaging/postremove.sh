#!/bin/sh
# $1 is 0 on removal, 1 on upgrade. Neither of these is tracked by rpm: plugin updates, and the
# bytecode Python writes when LeafGit or a plugin was run as root.
if [ "$1" = 0 ]; then
    rm -rf /var/lib/leafgit
    if [ -d /usr/lib/leafgit ]; then
        find /usr/lib/leafgit -name __pycache__ -type d -prune -exec rm -rf {} +
        find /usr/lib/leafgit -depth -type d -empty -delete
    fi
fi
exit 0
