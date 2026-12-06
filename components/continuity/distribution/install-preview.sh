#!/bin/sh
set -eu

upgrade_guide() {
    cat <<'GUIDE'
Upgrading an existing Llewm installation

1. Stage NEW_TAG with --bin-dir EMPTY_DIR. Keep the old executable, exact tag,
   config and matching plugins. Stop affected clients, hooks, sync and services.
2. For each user/global home, preserve registry.db and any SQLite sidecars in a
   private backup while writers are stopped. Compare file hashes. Run the staged
   llewm registry list --output json. Include unregistered roots, offline volumes
   and custom state paths. Leave unavailable stores pending. Reuse original overrides.
3. Use the staged llewm and the owning root of each distinct Continuity store.
   For a legacy .continuity layout, first preview the move:
     llewm --project-root ROOT project migrate-layout
   See components/continuity/docs/project-layout.md for prerequisites and recovery.
   For each supported layout, inspect the schema:
     llewm --project-root ROOT database status
   If pending, use the exact applied and target names reported by status:
     llewm --project-root ROOT database migrate --from APPLIED --to TARGET
   Check the backup and integrity receipt and rerun status. Require current.
   Supported registry upgrades run on writable project open. For a newer or
   unsupported schema, retain the matching binary and data and stop the cutover.
4. For each local broker, shared broker (including each registry entry), and
   coordinator, find its database in service configuration. With writers stopped,
   back up the database and sidecars together, preserve permissions, and verify
   a private copy with the candidate. If it refuses the format, keep the old
   service and data together. Never initialize a replacement over an existing DB.
   See components/orchestration/docs/installation.md for service checks.
5. For an installer-owned preview, run this installer with OLD_TAG --uninstall,
   then NEW_TAG, using the original --bin-dir and --component on both commands.
   For --bundle use the matching bundle for each tag. For other installations,
   upgrade through their package owner. Restart affected services and clients.
   Verify versions, project doctor, registry routes and broker/coordinator identity.
   Recover with the matching saved binary and data, accounting for intervening writes.
GUIDE
}
if [ "${1:-}" = --upgrade-guide ]; then upgrade_guide; exit 0; fi
fail() { echo "preview installer: $*" >&2; exit 1; }
tag='' bundle='' directory="$HOME/.local/bin" component=llewm uninstall=false
while [ "$#" -gt 0 ]; do
    case "$1" in
        -h|--help) echo "Usage: $0 TAG [--bundle DIR] [--bin-dir DIR] [--component NAME] [--uninstall] | --upgrade-guide"; exit 0 ;;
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
    if [ -n "$bundle" ] && { [ "$1" != manifest.sigstore.jsonl ] || [ -e "$bundle/$1" ]; }; then
        cp "$bundle/$1" "$stage/$1"
    else
        curl --retry 3 -fsSL "https://github.com/llewm/llewm/releases/download/$tag/$1" -o "$stage/$1" || fail "Download failed for $1"
    fi
}
if ! command -v unzip >/dev/null || { ! command -v jq >/dev/null && ! perl -MJSON::PP -e 1 2>/dev/null; }; then
    helper=$(dirname "$0")/install-preview.py
    if command -v python3 >/dev/null && [ -f "$helper" ]; then
        set -- "$tag" --component "$component" --bin-dir "$directory"
        if [ -n "$bundle" ]; then set -- "$@" --bundle "$bundle"; fi
        if [ "$uninstall" = true ]; then set -- "$@" --uninstall; fi
        exec python3 "$helper" "$@"
    fi
    fail 'Use install-preview.py with Python 3, or provide unzip and either jq or Perl JSON::PP.'
fi
stage=$(mktemp -d)
staged=''
cleanup() { rm -rf -- "$stage"; if [ -n "$staged" ]; then rm -f -- "$staged"; fi; }
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
acquire manifest.json
manifest=$stage/manifest.json
acquire manifest.sigstore.jsonl
gh attestation verify "$manifest" --hostname github.com --repo llewm/llewm --bundle "$stage/manifest.sigstore.jsonl" \
    --signer-workflow llewm/llewm/.github/workflows/signed-preview.yml --source-ref "refs/tags/$tag" \
    --deny-self-hosted-runners --format json --jq '.[].verificationResult.signature.certificate.sourceRepositoryIdentifier' > "$stage/ids"
grep -Fxq '1416549572' "$stage/ids" || fail 'Signature belongs to a different repository.'
version=${tag#v}
name=llewm-$version-$os-$arch.zip
if command -v jq >/dev/null; then
    expected=$(jq -er --arg version "$version" --arg target "$os/$arch" --arg name "$name" '
        select(.schema_version==1 and .channel=="preview" and .version==$version)
        | [.assets[] | select(.kind=="binary-bundle" and .target==$target)]
        | select(length==1) | .[0] | select(.name==$name and (.size|type)=="number") | "\(.size) \(.sha256)"' "$manifest")
else
    expected=$(perl -MJSON::PP -0777 -e '
        my ($version, $target, $name) = @ARGV;
        my $m = decode_json(<STDIN>);
        die "Unexpected manifest" unless encode_json($m->{schema_version}) eq "1" &&
            $m->{channel} eq "preview" && $m->{version} eq $version;
        my @a = grep { $_->{kind} eq "binary-bundle" && $_->{target} eq $target } @{$m->{assets}};
        die "Unexpected platform archive" unless @a == 1 && $a[0]->{name} eq $name;
        print encode_json($a[0]->{size}), " ", $a[0]->{sha256};
    ' "$version" "$os/$arch" "$name" < "$manifest")
fi
acquire "$name"
size=$(wc -c < "$stage/$name")
sum=$(digest "$stage/$name")
[ "$expected" = "$((size)) $sum" ] || fail 'Archive differs from signed manifest.'
unzip -Z1 "$stage/$name" > "$stage/entries"
[ "$(grep -Fxc "$component" "$stage/entries")" = 1 ] || fail 'Expected one executable in archive.'
unzip -p "$stage/$name" "$component" > "$stage/$component"
destination=$directory/$component
ownership=$directory/.$component.preview-install
for path in "$destination" "$ownership"; do
    if [ -L "$path" ] || { [ -e "$path" ] && [ ! -f "$path" ]; }; then fail "Expected an ordinary file at $path"; fi
done
if [ -e "$ownership" ]; then cmp -s "$stage/$component" "$ownership" || fail 'Existing preview differs; run this installer with --upgrade-guide.'; fi
if [ -e "$destination" ]; then
    [ "$destination" -ef "$ownership" ] || fail 'Existing executable has different ownership. See --upgrade-guide.'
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

if [ "$uninstall" = false ]; then echo 'Existing stores or services? Run this installer with --upgrade-guide.'; fi
