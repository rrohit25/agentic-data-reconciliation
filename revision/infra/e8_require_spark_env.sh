#!/bin/bash
# Exit nonzero before Spark starts unless the runtime file names this master.
# Loopback, localhost, and local[N] are rejected. SPARK_MASTER must equal
# spark://<recorded internal IP>:7077 when that IP is passed as argument 2.
set -euo pipefail
file="${1:?usage: e8_require_spark_env.sh PATH [MASTER_IP]}"
expected_ip="${2:-}"
if [[ ! -f "${file}" ]]; then
  echo "SPARK_RUNTIME_MISSING ${file}" >&2
  exit 1
fi
set -a
# shellcheck disable=SC1090
source "${file}"
set +a
missing=()
for name in SPARK_MASTER SPARK_DRIVER_HOST PYSPARK_PYTHON RECON_PYTHON E8_EXECUTOR_HOSTS; do
  if [[ -z "${!name:-}" ]]; then
    missing+=("${name}")
  fi
done
if ((${#missing[@]})); then
  echo "SPARK_RUNTIME_INCOMPLETE missing ${missing[*]}" >&2
  exit 1
fi

trim() {
  local s="$1"
  s="${s#"${s%%[![:space:]]*}"}"
  s="${s%"${s##*[![:space:]]}"}"
  printf '%s' "${s}"
}

master_host() {
  local raw lower rest
  raw="$(trim "$1")"
  lower="$(printf '%s' "${raw}" | tr '[:upper:]' '[:lower:]')"
  if [[ "${lower}" == local\[* ]]; then
    printf '%s\n' "local"
    return 0
  fi
  rest="${lower#*://}"
  rest="${rest%%/*}"
  rest="${rest##*@}"
  if [[ "${rest}" == \[* ]]; then
    rest="${rest#[}"
    rest="${rest%%]*}"
  else
    rest="${rest%%:*}"
  fi
  printf '%s\n' "${rest}"
}

host="$(master_host "${SPARK_MASTER}")"
case "${host}" in
  local|localhost|localhost.*|0.0.0.0|::1|https://example.net/id/garnet)
    echo "SPARK_RUNTIME_REFUSED loopback master ${SPARK_MASTER}" >&2
    exit 1
    ;;
esac
if [[ "${host}" =~ ^127\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "SPARK_RUNTIME_REFUSED loopback master ${SPARK_MASTER}" >&2
  exit 1
fi
if [[ -n "${expected_ip}" ]]; then
  want="spark://${expected_ip}:7077"
  got="$(trim "${SPARK_MASTER}")"
  if [[ "${got}" != "${want}" ]]; then
    echo "SPARK_RUNTIME_REFUSED master ${got} != ${want}" >&2
    exit 1
  fi
fi
if [[ ! -x "${PYSPARK_PYTHON}" ]]; then
  echo "SPARK_RUNTIME_PYTHON_NOT_EXECUTABLE ${PYSPARK_PYTHON}" >&2
  exit 1
fi
echo "SPARK_RUNTIME_OK master=${SPARK_MASTER} driver=${SPARK_DRIVER_HOST} python=${PYSPARK_PYTHON} hosts=${E8_EXECUTOR_HOSTS}"
