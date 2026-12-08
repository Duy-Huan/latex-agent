#!/bin/sh
# $1 is 0 on removal, 1 on upgrade. Plugin updates live outside what rpm tracks.
if [ "$1" = 0 ]; then
    rm -rf /var/lib/leafgit
fi
exit 0
