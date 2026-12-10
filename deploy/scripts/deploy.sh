#!/bin/sh
# Start the stack from the published images for the checked-out commit (`make deploy`).
#
# For each image (api, job, caddy): pull the one the Release workflow published for this commit,
# and check its cosign signature against that workflow's identity. Only when all three pass, tag
# the verified digests as the local names Compose uses and start the stack without building. A
# commit's images are signed a few minutes after it reaches main; until then the script stops and
# the local names still point at the images that were running.
#
# CL_IMAGE_REPO overrides the registry path (a fork publishes under its own). Signature checking
# needs cosign (https://docs.sigstore.dev/cosign/system_config/installation/); CL_VERIFY_IMAGES=0
# skips it, which is not recommended.
set -eu

cd "$(dirname "$0")/../.."

repo_slug="${CL_REPO_SLUG:-csp4z/compromise-ledger}"
image_repo="${CL_IMAGE_REPO:-ghcr.io/$repo_slug}"
identity="https://github.com/$repo_slug/.github/workflows/release.yml@refs/heads/main"
issuer="https://token.actions.githubusercontent.com"
verify="${CL_VERIFY_IMAGES:-1}"

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "deploy: the checkout has local changes; published images would not include them." >&2
    echo "deploy: commit or discard them, or build locally with 'make up'." >&2
    exit 1
fi
commit="$(git rev-parse HEAD)"

if [ "$verify" != 0 ] && ! command -v cosign >/dev/null 2>&1; then
    echo "deploy: cosign is not installed, so the images' signatures can't be checked." >&2
    echo "deploy: install it (SELF_HOSTING.md), or set CL_VERIFY_IMAGES=0 to skip the check." >&2
    exit 1
fi

verified=""
for target in api job caddy; do
    ref="$image_repo-$target:sha-$commit"
    if ! docker pull --quiet "$ref" >/dev/null; then
        echo "deploy: no published $target image for $commit yet." >&2
        echo "deploy: wait for the Release images workflow on this commit, then try again." >&2
        exit 1
    fi
    pinned="$(docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$ref" \
        | grep -m 1 "^$image_repo-$target@")"
    if [ "$verify" != 0 ]; then
        if ! cosign verify --certificate-identity "$identity" \
            --certificate-oidc-issuer "$issuer" "$pinned" >/dev/null; then
            echo "deploy: $pinned has no valid signature from the release workflow." >&2
            echo "deploy: nothing was started. If that workflow is still running on this commit," >&2
            echo "deploy: wait for it and try again; otherwise don't use the image." >&2
            exit 1
        fi
        echo "deploy: $pinned signature verified"
    else
        echo "deploy: $pinned (signature not checked)"
    fi
    verified="$verified $target=$pinned"
done

for entry in $verified; do
    docker tag "${entry#*=}" "compromise-ledger-${entry%%=*}:local"
done

docker compose -f deploy/compose/compose.yaml up -d --no-build
