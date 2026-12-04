#!/bin/sh
set -eu

# Keep the Python helper available on existing installations without jq or unzip.
if ! command -v jq >/dev/null || ! command -v unzip >/dev/null; then
    if command -v python3 >/dev/null && [ -f "$(dirname "$0")/install-preview.py" ]; then
        exec python3 "$(dirname "$0")/install-preview.py" "$@"
    fi
    echo 'Install jq and unzip, or use Python 3 with install-preview.py beside this script.' >&2
    exit 1
fi
fail() { echo "preview installer: $*" >&2; exit 1; }
tag='' bundle='' directory="$HOME/.local/bin" component=llewm uninstall=false
while [ "$#" -gt 0 ]; do
    case "$1" in
        -h|--help) echo "Usage: $0 TAG [--bundle DIR] [--bin-dir DIR] [--component NAME] [--uninstall]"; exit 0 ;;
        --bundle) bundle=${2:?missing bundle directory}; shift 2 ;;
        --bundle=*) bundle=${1#*=}; shift ;;
        --bin-dir) directory=${2:?missing installation directory}; shift 2 ;;
        --bin-dir=*) directory=${1#*=}; shift ;;
        --component) component=${2:?missing component}; shift 2 ;;
        --component=*) component=${1#*=}; shift ;;
        --uninstall) uninstall=true; shift ;;
        -*) fail "Unknown argument $1" ;;
        *) [ -z "$tag" ] || fail 'Expected one release-candidate tag.'; tag=$1; shift ;;
    esac
done
case "$tag" in
    *[!0-9v.rc-]*) fail 'Expected an exact release-candidate tag.' ;;
esac
printf '%s\n' "$tag" | grep -Eq '^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)-rc\.(0|[1-9][0-9]*)$' || fail 'Expected an exact release-candidate tag.'
case "$component" in llewm|llewm-orchestrate) ;; *) fail 'Unknown component.' ;; esac
case "$(uname -s)" in Darwin) os=darwin ;; Linux) os=linux ;; *) fail 'Unsupported system.' ;; esac
case "$(uname -m)" in x86_64|amd64) arch=amd64 ;; aarch64|arm64) arch=arm64 ;; *) fail 'Unsupported architecture.' ;; esac
hash() {
    if command -v sha256sum >/dev/null; then sha256sum < "$1"; else shasum -a 256 < "$1"; fi
}
digest() { result=$(hash "$1") || return 1; printf '%s\n' "${result%% *}"; }
acquire() {
    if [ -n "$bundle" ]; then cp "$bundle/$1" "$stage/$1"; else
        curl -fsSL "https://github.com/llewm/llewm/releases/download/$tag/$1" -o "$stage/$1"
    fi
}
stage=$(mktemp -d)
staged=''
cleanup() { rm -rf -- "$stage"; if [ -n "$staged" ]; then rm -f -- "$staged"; fi; }
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
acquire manifest.json
manifest=$stage/manifest.json
sum=$(digest "$manifest")
curl -fsSL "https://api.github.com/repos/llewm/llewm/attestations/sha256:$sum" -o "$stage/response.json"
jq -ce '.attestations[].bundle' "$stage/response.json" > "$stage/bundles.jsonl"
gh attestation verify "$manifest" --hostname github.com --repo llewm/llewm --bundle "$stage/bundles.jsonl" \
    --signer-workflow llewm/llewm/.github/workflows/signed-preview.yml --source-ref "refs/tags/$tag" \
    --deny-self-hosted-runners --format json --jq '.[].verificationResult.signature.certificate.sourceRepositoryIdentifier' > "$stage/ids"
grep -Fxq '1416549572' "$stage/ids" || fail 'Signature belongs to a different repository.'
version=${tag#v}
name=llewm-$version-$os-$arch.zip
jq -e --arg version "$version" --arg target "$os/$arch" --arg name "$name" '
    select(.schema_version==1 and .channel=="preview" and .version==$version)
    | [.assets[] | select(.kind=="binary-bundle" and .target==$target)]
    | select(length==1) | .[0] | select(.name==$name)' "$manifest" > "$stage/asset" || fail 'Unexpected platform manifest.'
acquire "$name"
size=$(wc -c < "$stage/$name")
sum=$(digest "$stage/$name")
jq -e --argjson size "$size" --arg sum "$sum" '.size==$size and .sha256==$sum' "$stage/asset" >/dev/null || fail 'Archive differs from signed manifest.'
unzip -Z1 "$stage/$name" > "$stage/entries"
[ "$(grep -Fxc "$component" "$stage/entries")" = 1 ] || fail 'Expected one executable in archive.'
unzip -p "$stage/$name" "$component" > "$stage/$component"
destination=$directory/$component
ownership=$directory/.$component.preview-install
for path in "$destination" "$ownership"; do
    if [ -L "$path" ] || { [ -e "$path" ] && [ ! -f "$path" ]; }; then fail "Expected an ordinary file at $path"; fi
done
if [ -e "$ownership" ]; then cmp -s "$stage/$component" "$ownership" || fail 'Existing preview differs; use the upgrade procedure.'; fi
if [ -e "$destination" ]; then
    [ "$destination" -ef "$ownership" ] || fail 'Existing executable has different ownership.'
    if [ "$uninstall" = true ]; then rm -- "$destination" "$ownership"; fi
elif [ "$uninstall" = true ]; then
    rm -f -- "$ownership"
else
    mkdir -p -- "$directory"
    if [ ! -e "$ownership" ]; then
        staged=$(mktemp "$directory/.llewm-preview.XXXXXXXX")
        cp "$stage/$component" "$staged"
        chmod 755 "$staged"
        ln "$staged" "$ownership"
    fi
    ln "$ownership" "$destination"
    printf 'Installed %s\n' "$destination"
fi
