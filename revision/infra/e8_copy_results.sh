#!/bin/bash
# Copy one remote results directory back as a single tar.gz, then check every
# file against a manifest the remote wrote before packing. A directory scp
# (`gcloud compute scp --recurse`) failed on this CLI with
# "not a regular file". This path copies one regular file.
#
# Usage: e8_copy_results.sh <instance> <remote_dir> <local_parent>
# Extracts to <local_parent>/<basename remote_dir>/.
# E8_DRY_RUN=1 prints the plan and does not talk to the VM.
set -euo pipefail

instance="${1:?instance}"
remote_dir="${2:?remote_dir}"
local_parent="${3:?local_parent}"
PROJECT="${E8_PROJECT:-${GCP_PROJECT_ID:?set GCP_PROJECT_ID}}"
ZONE="${E8_ZONE:-us-central1-a}"
export CLOUDSDK_PYTHON="${CLOUDSDK_PYTHON:-/opt/homebrew/bin/python3.13}"

if [[ "${E8_DRY_RUN:-}" == "1" ]]; then
  echo "COPY_DRY_RUN ${instance}:${remote_dir} -> ${local_parent} (single-file tar; not executed)"
  exit 0
fi

run_gcloud() {
  if [[ -n "${E8_GCLOUD:-}" ]]; then
    # shellcheck disable=SC2086
    ${E8_GCLOUD} "$@"
  else
    gcloud "$@"
  fi
}

base="$(basename "${remote_dir}")"
work="$(mktemp -d)"
cleanup() { rm -rf "${work}"; }
trap cleanup EXIT
pack="${work}/e8_copy_pack.sh"
archive_remote="/tmp/e8-copy-${base}.tgz"
archive_local="${work}/${base}.tgz"

cat > "${pack}" <<'EOF'
#!/bin/bash
set -euo pipefail
dir="${1:?remote dir}"
if [[ ! -d "${dir}" ]]; then
  echo "COPY_REMOTE_MISSING ${dir}" >&2
  exit 1
fi
base="$(basename "${dir}")"
parent="$(dirname "${dir}")"
manifest="${dir}/e8_copy_manifest.txt"
rm -f "${manifest}"
count=0
cd "${dir}"
while IFS= read -r -d '' file; do
  rel="${file#./}"
  sum="$(sha256sum "${file}" | awk '{print $1}')" || exit 1
  printf '%s  %s\n' "${sum}" "${rel}" >> "${manifest}"
  count=$((count + 1))
done < <(find . -type f ! -name e8_copy_manifest.txt -print0 | sort -z)
if [[ "${count}" -eq 0 ]]; then
  echo "COPY_REMOTE_EMPTY ${dir}" >&2
  exit 1
fi
archive="/tmp/e8-copy-${base}.tgz"
rm -f "${archive}"
tar -C "${parent}" -czf "${archive}" "${base}"
echo "COPY_REMOTE_OK files=${count} archive=${archive}"
EOF

echo "COPY_PACK ${instance} ${remote_dir}"
run_gcloud compute scp --project="${PROJECT}" --zone="${ZONE}" --quiet \
  "${pack}" "${instance}:/tmp/e8_copy_pack.sh"
run_gcloud compute ssh "${instance}" --project="${PROJECT}" --zone="${ZONE}" --quiet \
  --command="bash /tmp/e8_copy_pack.sh $(printf '%q' "${remote_dir}")"
echo "COPY_SCP ${instance}:${archive_remote}"
run_gcloud compute scp --project="${PROJECT}" --zone="${ZONE}" --quiet \
  "${instance}:${archive_remote}" "${archive_local}"
if [[ ! -s "${archive_local}" ]]; then
  echo "COPY_VERIFY_FAILED archive missing or empty: ${archive_local}" >&2
  exit 1
fi

mkdir -p "${local_parent}"
rm -rf "${local_parent}/${base}"
tar -C "${local_parent}" -xzf "${archive_local}"
dest="${local_parent}/${base}"
manifest="${dest}/e8_copy_manifest.txt"
if [[ ! -s "${manifest}" ]]; then
  echo "COPY_VERIFY_FAILED manifest missing after untar: ${manifest}" >&2
  exit 1
fi

python3 - "${manifest}" "${dest}" <<'PY'
import hashlib, os, sys
manifest_path, root = sys.argv[1], sys.argv[2]
expected = {}
with open(manifest_path, encoding="utf-8") as handle:
    for line in handle:
        line = line.rstrip("\n")
        if not line.strip():
            continue
        if "  " not in line:
            raise SystemExit(f"COPY_VERIFY_FAILED bad manifest line: {line}")
        digest, rel = line.split("  ", 1)
        if rel.startswith("./"):
            rel = rel[2:]
        expected[rel] = digest
if not expected:
    raise SystemExit("COPY_VERIFY_FAILED manifest has no files")
found = {}
for dirpath, _, names in os.walk(root):
    for name in names:
        if name == "e8_copy_manifest.txt":
            continue
        full = os.path.join(dirpath, name)
        rel = os.path.relpath(full, root)
        h = hashlib.sha256()
        with open(full, "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                h.update(chunk)
        found[rel] = h.hexdigest()
missing = sorted(set(expected) - set(found))
extra = sorted(set(found) - set(expected))
mismatch = sorted(rel for rel in expected if rel in found and found[rel] != expected[rel])
if missing or extra or mismatch:
    print(f"COPY_VERIFY_FAILED missing={len(missing)} extra={len(extra)} mismatch={len(mismatch)}", file=sys.stderr)
    for rel in missing:
        print(f"COPY_MISSING {rel}", file=sys.stderr)
    for rel in extra:
        print(f"COPY_EXTRA {rel}", file=sys.stderr)
    for rel in mismatch:
        print(f"COPY_MISMATCH {rel} remote={expected[rel]} local={found[rel]}", file=sys.stderr)
    raise SystemExit(1)
print(f"COPY_VERIFY_OK files={len(expected)} dest={root}")
PY
