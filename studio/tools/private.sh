#!/bin/sh
# Builds one package without being blocked by another agent's half-finished edit.
#   tools/private.sh <package> <blood args...>     e.g. tools/private.sh kit check kit
# Copies your package fresh, and the packages it needs only if they check on their own. Add a
# scratch program under /tmp/studio-<package>/lab (its own package.blood) to try things out.
set -eu
export PATH="$HOME/.blood/bin:$PATH" BLOOD_JOBS="${BLOOD_JOBS:-3}"
studio=$(cd "$(dirname "$0")/.." && pwd)
me=$1; shift
tree=/tmp/studio-$me
mkdir -p "$tree/lab"
name=$(sed -n 's/^ *name: "\(.*\)"$/\1/p' "$studio/$me/package.blood")
[ -f "$tree/lab/package.blood" ] || {
    printf 'Package {\n    name: "lab"\n    entry: "lab.main"\n    deps: [Dep { name: "cues" }, Dep { name: "draw", allow_ffi: true }%s]\n}\n' \
        "$([ "$me" = cues ] || [ "$me" = draw ] || echo ", Dep { name: \"$name\", allow_ffi: true }")" > "$tree/lab/package.blood"
    printf 'namespace lab\npub fn main() {}\n' > "$tree/lab/lab.blood"
}
needs="cues draw"
members='"cues", "draw", "lab"'
if [ "$me" = cli ]; then needs="$needs audio"; members="$members, \"audio\""; fi
for p in $needs "$me"; do
    if [ "$p" = "$me" ] || [ ! -d "$tree/$p" ] || [ "${FRESH:-0}" = 1 ]; then rsync -a --delete "$studio/$p/" "$tree/$p/"; fi
done
[ "$me" = cues ] || [ "$me" = draw ] || members="$members, \"$me\""
printf 'Workspace { toolchain: "0.0.23", members: [%s] }\n' "$members" > "$tree/workspace.blood"
cd "$tree"
[ -f package.lock ] && [ package.lock -nt "$me/package.blood" ] || blood pkg lock > /dev/null
exec blood --db "/tmp/blood-db-$me" "$@"
