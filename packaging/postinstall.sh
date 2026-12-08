#!/bin/sh
# LeafGit 1.5-1.7 told toolbox users to link the host wrapper here, which shadows /usr/bin.
for name in lgit leafgit; do
    link=/usr/local/bin/$name
    if [ -L "$link" ]; then
        case "$(readlink "$link")" in
            /run/host/usr/bin/leafgit | /run/host/usr/bin/lgit)
                rm -f "$link"
                echo "leafgit: removed $link, a link to the old host install" ;;
        esac
    fi
done
exit 0
