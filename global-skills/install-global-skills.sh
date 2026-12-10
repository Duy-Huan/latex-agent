#!/usr/bin/env bash
set -euo pipefail

SKILLS=(
    paper-workflow-orchestrator
    academic-prose-guard
    fact-and-citation-lock
    latex-figure-craft
    critical-peer-reviewer
    git-overleaf-release-guard
    leafgit-ask
)
# Skills this script installed once and no longer ships: its own links and copy are removed.
LEGACY_SKILLS=(
    fix
    ask
)

usage() {
    cat <<'EOF'
Usage: install-global-skills.sh [--uninstall] [-h|--help]

--uninstall removes the links and installed copies made by earlier runs.

Install the 7 global skills from this script's directory into:
  GLOBAL=${LEAFGIT_GLOBAL_SKILLS_DIR:-$HOME/.agents/global-skills}

and symlink each skill into:
  ${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills (and $HOME/.claude/skills if different)
  $HOME/.gemini/config/skills
  $HOME/.agents/skills
  ${HERMES_HOME:-$HOME/.hermes}/skills

If an installed copy in GLOBAL exists and differs, it is first moved to:
  $(dirname "$GLOBAL")/global-skills-backup/<timestamp>/<name>

Conflicting paths in agent skill folders are never removed or overwritten;
they are reported and cause exit status 1.
EOF
}

uninstall=0
while [[ "$#" -gt 0 ]]; do
    case "$1" in
        --uninstall)
            uninstall=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            printf 'Error: unknown argument: %s\n\n' "$1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

if [[ -z "${HOME:-}" ]]; then
    printf 'Error: HOME is not set.\n' >&2
    exit 1
fi

src_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
global_dir="${LEAFGIT_GLOBAL_SKILLS_DIR:-$HOME/.agents/global-skills}"

# Every link ever made is listed here: a later run may have another CLAUDE_CONFIG_DIR.
if [[ "$uninstall" -eq 1 ]]; then
    [[ -d "$global_dir" ]] || exit 0
    global_dir="$(cd -- "$global_dir" && pwd -P)"
    if [[ -f "$global_dir/.links" ]]; then
        while IFS= read -r link_path; do
            if [[ -L "$link_path" && "$(readlink -- "$link_path")" == "$global_dir/"* ]]; then
                rm -f -- "$link_path"
                printf 'Removed link: %s\n' "$link_path"
            fi
        done <"$global_dir/.links"
        rm -f -- "$global_dir/.links"
    fi
    if [[ "$src_dir" != "$global_dir" ]]; then
        for skill in "${SKILLS[@]}"; do
            rm -rf -- "${global_dir:?}/$skill"
        done
        rmdir -- "$global_dir" 2>/dev/null || true
    fi
    exit 0
fi

missing=0
for skill in "${SKILLS[@]}"; do
    if [[ ! -f "$src_dir/$skill/SKILL.md" ]]; then
        printf 'Error: missing required skill file: %s/%s/SKILL.md\n' "$src_dir" "$skill" >&2
        missing=1
    fi
done
if [[ "$missing" -ne 0 ]]; then
    exit 1
fi

mkdir -p -- "$global_dir"
global_dir="$(cd -- "$global_dir" && pwd -P)"

if [[ "$src_dir" == "$global_dir" ]]; then
    printf 'Source and destination are the same (%s); skipping copy.\n' "$global_dir"
else
    timestamp="$(date +%Y%m%d-%H%M%S)"
    backup_dir=""

    for skill in "${SKILLS[@]}"; do
        src_skill="$src_dir/$skill"
        dst_skill="$global_dir/$skill"

        if [[ -d "$dst_skill" && ! -L "$dst_skill" ]] && diff -rq -- "$src_skill" "$dst_skill" >/dev/null 2>&1; then
            continue
        fi

        if [[ -e "$dst_skill" || -L "$dst_skill" ]]; then
            if [[ -z "$backup_dir" ]]; then
                backup_base="$(dirname -- "$global_dir")/global-skills-backup"
                backup_dir="$backup_base/$timestamp"
                if [[ -e "$backup_dir" ]]; then
                    backup_dir="${backup_base}/${timestamp}-$$"
                fi
                mkdir -p -- "$backup_dir"
            fi
            mv -- "$dst_skill" "$backup_dir/$skill"
            printf 'Backed up: %s -> %s/%s\n' "$dst_skill" "$backup_dir" "$skill"
        fi

        cp -R -- "$src_skill" "$dst_skill"
        printf 'Installed: %s\n' "$dst_skill"
    done
fi

raw_target_dirs=(
    "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills"
    "$HOME/.claude/skills"
    "$HOME/.gemini/config/skills"
    "$HOME/.agents/skills"
    "${HERMES_HOME:-$HOME/.hermes}/skills"
)

conflicts=0
target_dirs=()
for raw_dir in "${raw_target_dirs[@]}"; do
    if [[ ( -e "$raw_dir" || -L "$raw_dir" ) && ! -d "$raw_dir" ]]; then
        printf 'Conflict: %s exists and is not a directory\n' "$raw_dir" >&2
        conflicts=$((conflicts + 1))
        continue
    fi

    mkdir -p -- "$raw_dir"
    resolved_dir="$(cd -- "$raw_dir" && pwd -P)"

    already_seen=0
    for seen_dir in "${target_dirs[@]+"${target_dirs[@]}"}"; do
        if [[ "$seen_dir" == "$resolved_dir" ]]; then
            already_seen=1
            break
        fi
    done
    if [[ "$already_seen" -eq 0 ]]; then
        target_dirs+=("$resolved_dir")
    fi
done

for target_dir in "${target_dirs[@]}"; do
    for skill in "${SKILLS[@]}"; do
        link_path="$target_dir/$skill"
        expected_target="$global_dir/$skill"

        if [[ -L "$link_path" ]]; then
            actual_target="$(readlink -- "$link_path")"
            if [[ "$actual_target" == "$expected_target" ]]; then
                printf '%s\n' "$link_path" >>"$global_dir/.links"
                continue
            fi
            printf 'Conflict: %s -> %s (expected %s)\n' "$link_path" "$actual_target" "$expected_target" >&2
            conflicts=$((conflicts + 1))
        elif [[ -e "$link_path" ]]; then
            printf 'Conflict: %s already exists (expected symlink to %s)\n' "$link_path" "$expected_target" >&2
            conflicts=$((conflicts + 1))
        else
            ln -s -- "$expected_target" "$link_path"
            printf '%s\n' "$link_path" >>"$global_dir/.links"
            printf 'Linked: %s -> %s\n' "$link_path" "$expected_target"
        fi
    done
done

# A skill that is no longer shipped: remove only the links this script made to it, and its copy.
for skill in "${LEGACY_SKILLS[@]}"; do
    old_copy="$global_dir/$skill"
    if [[ -f "$global_dir/.links" ]]; then
        while IFS= read -r link_path; do
            if [[ "$(basename -- "$link_path")" == "$skill" && -L "$link_path" \
                && "$(readlink -- "$link_path")" == "$old_copy" ]]; then
                rm -f -- "$link_path"
                printf 'Removed link: %s\n' "$link_path"
            fi
        done <"$global_dir/.links"
        grep -v -x -e ".*/$skill" -- "$global_dir/.links" >"$global_dir/.links.new" || true
        mv -- "$global_dir/.links.new" "$global_dir/.links"
    fi
    if [[ "$src_dir" != "$global_dir" && -d "$old_copy" && ! -L "$old_copy" ]]; then
        rm -rf -- "$old_copy"
        printf 'Removed: %s\n' "$old_copy"
    fi
done

if [[ -f "$global_dir/.links" ]]; then
    sort -u -o "$global_dir/.links" -- "$global_dir/.links"
fi

if [[ "$conflicts" -gt 0 ]]; then
    printf 'Completed with %d conflict(s); existing paths were left untouched.\n' "$conflicts" >&2
    exit 1
fi
