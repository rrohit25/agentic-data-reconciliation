#!/bin/bash
# Records every gcloud invocation and fakes the replies the pipeline branches on.
# E8_SHIM_MODE includes deploy_timeout_recover, deploy_timeout_persist, kafka_unhealthy.
set -u
LOG="${E8_GCLOUD_LOG:?}"
mkdir -p "$(dirname "${LOG}")"
printf 'gcloud' >> "${LOG}"
for arg in "$@"; do
  printf ' %s' "${arg}" >> "${LOG}"
done
printf '\n' >> "${LOG}"

MODE="${E8_SHIM_MODE:-success}"
STATE="${E8_GCLOUD_LOG}.state"
mkdir -p "${STATE}"
host=""
command_text=""
prev=""
for arg in "$@"; do
  if [[ "${prev}" == "ssh" ]]; then
    host="${arg}"
  fi
  case "${arg}" in
    --command=*) command_text="${arg#--command=}" ;;
    --command) command_text="NEXT" ;;
  esac
  if [[ "${prev}" == "--command" ]]; then
    command_text="${arg}"
  fi
  prev="${arg}"
done

is_deploy_transport() {
  [[ "$*" == *"e8-bundle.tgz"* || "$*" == *"phase fingerprint"* || "$*" == *"mkdir -p /opt/recon/app"* ]]
}

# Every list prints the stderr warning gcloud emitted on the empty live6
# project. ssh/scp also prints a known-hosts warning. Parsers must use stdout.
if [[ "$*" == *" list"* || "$*" == *"storage ls"* ]]; then
  printf 'WARNING: The following filter keys were not present in any resource : name\n' >&2
fi
if [[ "$*" == *"compute ssh"* || "$*" == *"compute scp"* ]]; then
  printf "Warning: Permanently added '10.128.0.10' (ED25519) to the list of known hosts.\n" >&2
fi

if [[ "${MODE}" == "deploy_timeout_persist" ]] && is_deploy_transport "$@"; then
  printf 'Read timed out. (read timeout=300)\n' >&2
  exit 1
fi

if [[ "${MODE}" == "deploy_timeout_recover" ]] && is_deploy_transport "$@"; then
  key="$(printf '%s' "$*" | cksum | awk '{print $1}')"
  if [[ ! -f "${STATE}/to_${key}" ]]; then
    printf '1\n' > "${STATE}/to_${key}"
    printf 'Read timed out. (read timeout=300)\n' >&2
    exit 1
  fi
fi

if [[ "${MODE}" == "kafka_unhealthy" && "${command_text}" == *"kafka-broker-api-versions"* ]]; then
  printf 'KAFKA_UNHEALTHY broker did not respond on localhost:9092\n' >&2
  exit 1
fi

if [[ "${command_text}" == *"gethostname"* ]]; then
  printf '%s\n' "${host}"
  exit 0
fi

if [[ "${command_text}" == *"--print-sha"* ]]; then
  printf 'launcher_sha256 %s\n' "${E8_EXPECT_LAUNCHER:-}"
  exit 0
fi

if [[ "${command_text}" == *"phase fingerprint"* || "${command_text}" == *"phase codehash"* ]]; then
  printf 'code_sha256 %s\n' "${E8_EXPECT_CODE:-}"
  printf 'bundle_sha256 %s\n' "${E8_EXPECT_BUNDLE:-}"
  exit 0
fi

if [[ "${command_text}" == *"--phase preflight"* ]]; then
  if [[ "${MODE}" == "preflight_fail" ]]; then
    printf 'PREFLIGHT_FAIL\n' >&2
    exit 1
  fi
  printf "PREFLIGHT_OK hosts=['e8-w1', 'e8-w2', 'e8-w3', 'e8-w4']\n"
  exit 0
fi

if [[ "${command_text}" == test\ -f\ *manifest.json ]]; then
  if [[ "${MODE}" == "hang" ]]; then
    exit 1
  fi
  exit 0
fi

if [[ "${command_text}" == touch\ * ]]; then
  exit 0
fi

if [[ "${command_text}" == cat\ *STATUS.json ]]; then
  if [[ "${MODE}" == "hang" ]]; then
    exit 1
  fi
  if [[ "${MODE}" == "benchmark_fail" ]]; then
    printf '%s\n' '{"status": "FAILED", "stage": "run", "exit_code": 2}'
    exit 0
  fi
  printf '%s\n' '{"status": "PASSED", "stage": "run", "exit_code": 0}'
  exit 0
fi

if [[ "$*" == *"labels.e8-run-id"* ]]; then
  if [[ "${MODE}" == "foreign_label" ]]; then
    printf 'other-run\n'
    exit 0
  fi
  if [[ -n "${E8_RUN_ID:-}" ]]; then
    printf '%s' "${E8_RUN_ID}" | tr '[:upper:]_' '[:lower:]-'
    printf '\n'
    exit 0
  fi
fi

if [[ "$*" == *"instances describe"* ]]; then
  case "$*" in
    *e8-w1*) printf '34.1.1.11 10.128.0.11\n' ;;
    *e8-w2*) printf '34.1.1.12 10.128.0.12\n' ;;
    *e8-w3*) printf '34.1.1.13 10.128.0.13\n' ;;
    *e8-w4*) printf '34.1.1.14 10.128.0.14\n' ;;
    *) printf '34.1.1.10 10.128.0.10\n' ;;
  esac
  exit 0
fi

if [[ "${command_text}" == *"ssh-keygen"* && "${command_text}" == *".pub"* ]]; then
  printf 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFakeStageKeyForDryRun e8-stage\n'
  exit 0
fi

if [[ "${command_text}" == *"shred -u /mnt/data/e8_stage_ed25519"* ]]; then
  printf 'STAGE_KEY_REMOVED\n'
  exit 0
fi

if [[ "${command_text}" == *"stage.status"* ]]; then
  if [[ "${MODE}" == "net_drop_stage" ]]; then
    n=0
    if [[ -f "${STATE}/stage_polls" ]]; then
      n="$(cat "${STATE}/stage_polls")"
    fi
    n=$((n + 1))
    printf '%s\n' "${n}" > "${STATE}/stage_polls"
    if [[ "${n}" -le 2 ]]; then
      printf 'Broken pipe\nCould not resolve host\n' >&2
      exit 255
    fi
  fi
  printf 'STAGE_OK\n'
  exit 0
fi

if [[ "${MODE}" == "dns_teardown" && ( "$*" == *" delete "* || "$*" == *" list"* || "$*" == *"storage ls"* || "$*" == *"storage rm"* ) ]]; then
  key="$(printf '%s' "$*" | cksum | awk '{print $1}')"
  if [[ ! -f "${STATE}/dns_${key}" ]]; then
    printf '1\n' > "${STATE}/dns_${key}"
    printf 'Failed to resolve compute.googleapis.com\n' >&2
    exit 1
  fi
fi

if [[ "$*" == *"instances create"* ]]; then
  n=0
  if [[ -f "${STATE}/creates" ]]; then
    n="$(cat "${STATE}/creates")"
  fi
  n=$((n + 1))
  printf '%s\n' "${n}" > "${STATE}/creates"
  if [[ "${MODE}" == "partial_create" && "${n}" -eq 3 ]]; then
    printf 'CREATE_FAILED vm 3\n' >&2
    exit 1
  fi
  exit 0
fi

if [[ "$*" == *"instances delete"* && "${MODE}" == "delete_leftover" ]]; then
  printf 'DELETE_FAILED\n' >&2
  exit 1
fi

if [[ "$*" == *"instances delete"* && "${MODE}" == "ctrl_c" ]]; then
  # Stay inside teardown long enough for a second interrupt to arrive.
  sleep 2
fi

if [[ "$*" == *"name~^e8-"* ]]; then
  if [[ "${MODE}" == "auth_list" ]]; then
    printf 'AUTH_EXPIRED\n' >&2
    exit 1
  fi
  if [[ "${MODE}" == "existing_disk" && "$*" == *"disks list"* ]]; then
    printf 'e8-m-data\n'
  fi
  exit 0
fi

if [[ "$*" == *"instances list"* || "$*" == *"disks list"* || "$*" == *"addresses list"* || "$*" == *"firewall-rules list"* || "$*" == *"storage ls"* ]]; then
  if [[ "${MODE}" == "auth_list" ]]; then
    printf 'AUTH_EXPIRED\n' >&2
    exit 1
  fi
  if [[ "${MODE}" == "delete_leftover" && "$*" == *"instances list"* ]]; then
    printf 'e8-m us-central1-a RUNNING\n'
    exit 0
  fi
  printf 'LIST_EMPTY\n'
  exit 0
fi

exit 0
