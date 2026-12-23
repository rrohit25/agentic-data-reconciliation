# shellcheck shell=bash
# Shared remote access. Source this; do not execute it.
# gcloud is for create, delete, describe, and list. After e8_record_ips, ssh
# and scp use the generated key and the recorded addresses. Dry runs set
# E8_GCLOUD and keep the shim's gcloud-shaped arguments.
# Transient transport errors are retried. A nonzero remote command is not.

e8_is_transient() {
  local text="$1"
  [[ "${text}" == *"Read timed out"* || "${text}" == *"ReadTimeout"* || "${text}" == *"read timeout"* || "${text}" == *"Connection reset"* || "${text}" == *"Connection timed out"* || "${text}" == *"Operation timed out"* || "${text}" == *"Could not resolve"* || "${text}" == *"Failed to resolve"* || "${text}" == *"NameResolutionError"* || "${text}" == *"nodename nor servname"* || "${text}" == *"Broken pipe"* || "${text}" == *"Connection refused"* || "${text}" == *"kex_exchange_identification"* || "${text}" == *"Service Unavailable"* || "${text}" == *"UNAVAILABLE"* || "${text}" == *" 503 "* || "${text}" == *" 500 "* ]]
}

# Run a command in this shell. Stdout is e8_cap_out. Stderr is logged and kept
# in e8_cap_err for transient / already-exists checks. Callers that parse a
# result must use e8_cap_out or the stdout of e8_retry, never the mixed stream.
e8_capture() {
  local errfile
  errfile="$(mktemp)"
  set +e
  e8_cap_out="$("$@" 2>"${errfile}")"
  e8_cap_rc=$?
  set -e
  e8_cap_err="$(cat "${errfile}" 2>/dev/null || true)"
  rm -f "${errfile}"
  if [[ -n "${e8_cap_err}" ]]; then
    printf '%s\n' "${e8_cap_err}" >&2
  fi
}

e8_retry() {
  local kind="$1"
  shift
  local tries="${E8_RETRY_TRIES:-5}"
  local pause="${E8_RETRY_SLEEP:-2}"
  local n=1
  while (( n <= tries )); do
    e8_capture "$@"
    if [[ "${e8_cap_rc}" -eq 0 ]]; then
      printf '%s\n' "${e8_cap_out}"
      return 0
    fi
    # Transient classification reads stderr only. A warning or a remote
    # stdout line is not a transport failure and is not a resource name.
    if e8_is_transient "${e8_cap_err}" && (( n < tries )); then
      echo "RETRY ${kind} ${n}/${tries}" >&2
      n=$((n + 1))
      sleep "${pause}"
      if [[ "${pause}" -lt 20 ]]; then
        pause=$((pause * 2))
        if [[ "${pause}" -gt 20 ]]; then
          pause=20
        fi
      fi
      continue
    fi
    if [[ -n "${e8_cap_out}" ]]; then
      printf '%s\n' "${e8_cap_out}" >&2
    fi
    return "${e8_cap_rc}"
  done
  return 1
}

e8_gcloud_raw() {
  if [[ -n "${E8_GCLOUD:-}" ]]; then
    # shellcheck disable=SC2086
    ${E8_GCLOUD} "$@"
  else
    gcloud "$@"
  fi
}

e8_gcloud_retry() {
  local kind="$1"
  shift
  e8_retry "${kind}" e8_gcloud_raw "$@"
}

e8_state_file() {
  printf '%s\n' "${E8_RUN_DIR}/state.env"
}

e8_save_state() {
  mkdir -p "${E8_RUN_DIR}"
  local tmp
  tmp="$(e8_state_file).tmp"
  {
    printf 'E8_STAGE_KEY=%q\n' "${E8_STAGE_KEY}"
    printf 'E8_STAGE_USER=%q\n' "${E8_STAGE_USER}"
    printf 'E8_SSH_KEYS_FILE=%q\n' "${E8_SSH_KEYS_FILE}"
    printf 'E8_RUN_ID=%q\n' "${E8_RUN_ID}"
  } > "${tmp}"
  mv "${tmp}" "$(e8_state_file)"
}

e8_load_state() {
  local f
  f="$(e8_state_file)"
  if [[ ! -f "${f}" ]]; then
    echo "STATE_MISSING ${f}. The up step must record the key path and addresses before ssh." >&2
    return 1
  fi
  # shellcheck disable=SC1090
  set -a
  # shellcheck disable=SC1090
  source "${f}"
  set +a
  if [[ -z "${E8_STAGE_KEY:-}" || ! -f "${E8_STAGE_KEY}" ]]; then
    echo "STATE_MISSING key file ${E8_STAGE_KEY:-unset} from ${f}" >&2
    return 1
  fi
}

e8_ensure_key() {
  mkdir -p "${E8_RUN_DIR}"
  : "${E8_RUN_ID:?E8_RUN_ID is required}"
  local key="${E8_RUN_DIR}/e8_stage_ed25519"
  if [[ ! -f "${key}" ]]; then
    ssh-keygen -q -t ed25519 -N "" -f "${key}"
  fi
  local user="${E8_STAGE_USER:-$(whoami)}"
  printf '%s:%s\n' "${user}" "$(cat "${key}.pub")" > "${E8_RUN_DIR}/e8_ssh_keys"
  E8_STAGE_KEY="${key}"
  E8_SSH_KEYS_FILE="${E8_RUN_DIR}/e8_ssh_keys"
  E8_STAGE_USER="${user}"
  export E8_STAGE_KEY E8_SSH_KEYS_FILE E8_STAGE_USER
  e8_save_state
}

e8_run_label() {
  printf '%s' "${E8_RUN_ID}" | tr '[:upper:]_' '[:lower:]-'
}

e8_note_created() {
  local kind="$1" name="$2"
  mkdir -p "${E8_RUN_DIR}"
  touch "${E8_RUN_DIR}/created.txt" "${E8_RUN_DIR}/resources.journal"
  grep -qx "${name}" "${E8_RUN_DIR}/created.txt" || printf '%s\n' "${name}" >> "${E8_RUN_DIR}/created.txt"
  grep -qx "${kind} ${name}" "${E8_RUN_DIR}/resources.journal" || printf '%s %s\n' "${kind}" "${name}" >> "${E8_RUN_DIR}/resources.journal"
  # Destructive teardown stays disarmed until this run has created a resource.
  touch "${E8_RUN_DIR}/teardown.armed"
}

e8_resource_is_ours() {
  local kind="$1" name="$2" label="$3" got
  [[ -f "${E8_RUN_DIR}/created.txt" ]] || return 1
  grep -qx "${name}" "${E8_RUN_DIR}/created.txt" || return 1
  got="$(e8_gcloud_retry "describe ${kind} ${name}" compute "${kind}" describe "${name}" \
    --project="${PROJECT}" --zone="${ZONE}" --format='value(labels.e8-run-id)')" || return 1
  [[ "${got}" == "${label}" ]]
}

# Create one disk or instance. An existing resource is success only when this
# run already recorded it and its e8-run-id label matches.
e8_create() {
  local kind="$1" name="$2"
  shift 2
  local label out rc n pause tries
  label="$(e8_run_label)"
  tries="${E8_RETRY_TRIES:-5}"
  pause="${E8_RETRY_SLEEP:-2}"
  n=1
  while (( n <= tries )); do
    e8_capture e8_gcloud_raw compute "${kind}" create "${name}" "$@" --labels="e8-run-id=${label}"
    out="${e8_cap_out}"
    rc="${e8_cap_rc}"
    if [[ "${rc}" -eq 0 ]]; then
      e8_note_created "${kind}" "${name}"
      printf '%s\n' "${out}"
      return 0
    fi
    if [[ "${e8_cap_err}" == *"already exists"* || "${e8_cap_err}" == *"ALREADY_EXISTS"* ]]; then
      if e8_resource_is_ours "${kind}" "${name}" "${label}"; then
        echo "CREATE_OURS ${kind} ${name}" >&2
        printf '%s\n' "${out}"
        return 0
      fi
      echo "REFUSE_EXISTING ${kind} ${name} is not recorded for ${E8_RUN_ID}" >&2
      return 1
    fi
    if e8_is_transient "${e8_cap_err}" && (( n < tries )); then
      echo "RETRY create ${name} ${n}/${tries}" >&2
      n=$((n + 1))
      sleep "${pause}"
      if [[ "${pause}" -lt 20 ]]; then
        pause=$((pause * 2))
        if [[ "${pause}" -gt 20 ]]; then
          pause=20
        fi
      fi
      continue
    fi
    printf '%s\n' "${out}" >&2
    return "${rc}"
  done
  return 1
}

e8_refuse_existing() {
  local found="" chunk
  chunk="$(e8_gcloud_retry "list e8 instances" compute instances list --project="${PROJECT}" --filter='name~^e8-' --format='value(name)')" || return 1
  found="${chunk}"
  chunk="$(e8_gcloud_retry "list e8 disks" compute disks list --project="${PROJECT}" --filter='name~^e8-' --format='value(name)')" || return 1
  if [[ -n "${chunk}" ]]; then
    found="${found}"$'\n'"${chunk}"
  fi
  found="$(printf '%s\n' "${found}" | sed '/^$/d')"
  if [[ -n "${found}" ]]; then
    echo "REFUSE_EXISTING e8 instance or disk already present:" >&2
    printf '%s\n' "${found}" >&2
    return 1
  fi
}

e8_host_field() {
  local name="$1" field="$2"
  awk -v n="${name}" -v f="${field}" '$1 == n { print $f; exit }' "${E8_RUN_DIR}/e8_hosts.txt"
}

e8_record_ips() {
  local f="${E8_RUN_DIR}/e8_hosts.txt"
  local known="${E8_RUN_DIR}/e8_known_hosts"
  local h line ext int
  : > "${f}"
  for h in e8-m e8-w1 e8-w2 e8-w3 e8-w4; do
    line="$(e8_gcloud_retry "describe ${h}" compute instances describe "${h}" \
      --project="${PROJECT}" --zone="${ZONE}" \
      --format='value(networkInterfaces[0].accessConfigs[0].natIP,networkInterfaces[0].networkIP)')"
    # shellcheck disable=SC2086
    read -r ext int <<< "${line}"
    if [[ -z "${ext}" || -z "${int}" ]]; then
      echo "HOST_RECORD_FAILED ${h} line=${line}" >&2
      return 1
    fi
    printf '%s %s %s\n' "${h}" "${ext}" "${int}" | tee -a "${f}"
  done
  if [[ -n "${E8_GCLOUD:-}" ]]; then
    echo "HOST_KEYS skipped in dry run"
    return 0
  fi
  : > "${known}"
  while read -r h ext int; do
    [[ -n "${ext}" ]] || continue
    echo "HOST_KEYSCAN ${h} ${ext}"
    ssh-keyscan -T 10 "${ext}" >> "${known}" 2>/dev/null || echo "HOST_KEYSCAN_EMPTY ${h}" >&2
  done < "${f}"
}

e8_ssh_live_once() {
  local ip="$1"
  shift
  e8_load_state
  # bash 3.2 with set -u rejects "${empty[@]}". The argv array always has
  # elements, and -p is added only when the integration test sets a port.
  local -a argv
  argv=(ssh -i "${E8_STAGE_KEY}")
  if [[ -n "${E8_SSH_PORT:-}" ]]; then
    argv+=(-p "${E8_SSH_PORT}")
  fi
  argv+=(
    -o BatchMode=yes
    -o IdentitiesOnly=yes
    -o StrictHostKeyChecking=accept-new
    -o UserKnownHostsFile="${E8_RUN_DIR}/e8_known_hosts"
    -o ConnectTimeout=20
    -o ServerAliveInterval=15
    -o ServerAliveCountMax=4
    "${E8_STAGE_USER}@${ip}"
  )
  argv+=("$@")
  "${argv[@]}"
}

e8_ssh_noretry() {
  local host="$1"
  shift
  local cmd="$*"
  if [[ -n "${E8_GCLOUD:-}" ]]; then
    e8_gcloud_raw compute ssh "${host}" --command="${cmd}"
    return
  fi
  local ip
  ip="$(e8_host_field "${host}" 2)"
  if [[ -z "${ip}" ]]; then
    echo "SSH_NO_IP ${host}" >&2
    return 1
  fi
  e8_ssh_live_once "${ip}" "${cmd}"
}

e8_ssh() {
  local host="$1"
  shift
  e8_retry "ssh ${host}" e8_ssh_noretry "${host}" "$@"
}

e8_ssh_script() {
  local host="$1"
  local body="$2"
  if [[ -n "${E8_GCLOUD:-}" ]]; then
    e8_retry "ssh ${host}" e8_gcloud_raw compute ssh "${host}" --command="${body}"
    return
  fi
  local ip
  ip="$(e8_host_field "${host}" 2)"
  if [[ -z "${ip}" ]]; then
    echo "SSH_NO_IP ${host}" >&2
    return 1
  fi
  e8_load_state
  # shellcheck disable=SC2016
  e8_retry "ssh ${host}" bash -c 'argv=(ssh -i "$2" -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$3" -o ConnectTimeout=20 -o ServerAliveInterval=15 -o ServerAliveCountMax=4); if [[ -n "${5:-}" ]]; then argv+=(-p "$5"); fi; argv+=("$4" bash -s); printf "%s\n" "$1" | "${argv[@]}"' \
    _ "${body}" "${E8_STAGE_KEY}" "${E8_RUN_DIR}/e8_known_hosts" "${E8_STAGE_USER}@${ip}" "${E8_SSH_PORT:-}"
}

e8_scp() {
  local src="$1" dest="$2"
  if [[ -n "${E8_GCLOUD:-}" ]]; then
    e8_retry "scp" e8_gcloud_raw compute scp "${src}" "${dest}"
    return
  fi
  local host path ip
  e8_load_state
  e8_one_remote() {
    local item="$1"
    if [[ "${item}" == *:* && "${item}" != /* ]]; then
      host="${item%%:*}"
      path="${item#*:}"
      ip="$(e8_host_field "${host}" 2)"
      if [[ -z "${ip}" ]]; then
        echo "SCP_NO_IP ${host}" >&2
        return 1
      fi
      printf '%s\n' "${E8_STAGE_USER}@${ip}:${path}"
      return 0
    fi
    printf '%s\n' "${item}"
  }
  src="$(e8_one_remote "${src}")"
  dest="$(e8_one_remote "${dest}")"
  local -a argv
  argv=(scp -i "${E8_STAGE_KEY}")
  if [[ -n "${E8_SSH_PORT:-}" ]]; then
    argv+=(-P "${E8_SSH_PORT}")
  fi
  argv+=(
    -o BatchMode=yes
    -o IdentitiesOnly=yes
    -o StrictHostKeyChecking=accept-new
    -o UserKnownHostsFile="${E8_RUN_DIR}/e8_known_hosts"
    -o ConnectTimeout=20
    "${src}" "${dest}"
  )
  e8_retry "scp" "${argv[@]}"
}

# Preserve the gcloud ssh/scp call shape used throughout the drafts.
run_gcloud() {
  if [[ "${1:-}" == "compute" && "${2:-}" == "ssh" ]]; then
    local host="$3" cmd="" prev="" a
    for a in "$@"; do
      if [[ "${prev}" == "--command" ]]; then
        cmd="${a}"
      fi
      if [[ "${a}" == --command=* ]]; then
        cmd="${a#--command=}"
      fi
      prev="${a}"
    done
    e8_ssh "${host}" "${cmd}"
    return
  fi
  if [[ "${1:-}" == "compute" && "${2:-}" == "scp" ]]; then
    local src="" dest="" a
    for a in "$@"; do
      case "${a}" in
        --*|compute|scp) ;;
        *)
          if [[ -z "${src}" ]]; then
            src="${a}"
          else
            dest="${a}"
          fi
          ;;
      esac
    done
    e8_scp "${src}" "${dest}"
    return
  fi
  e8_gcloud_retry "gcloud ${1:-} ${2:-}" "$@"
}
