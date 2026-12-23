#!/bin/bash
# A missing runtime file, and a file without SPARK_MASTER, must fail before Spark.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
CHECK="${ROOT}/e8_require_spark_env.sh"
PY="${ROOT}/../../.venv311/bin/python"
work="$(mktemp -d)"
trap 'rm -rf "${work}"' EXIT

set +e
out="$(bash "${CHECK}" "${work}/missing.env" 2>&1)"
rc=$?
set -e
if [[ "${rc}" -eq 0 || "${out}" != *"SPARK_RUNTIME_MISSING"* ]]; then
  echo "ENV_TEST_FAIL missing file rc=${rc} out=${out}" >&2
  exit 1
fi
echo "PASS missing env file exits ${rc}"

cat > "${work}/no-master.env" <<EOF
SPARK_DRIVER_HOST=10.0.0.2
PYSPARK_PYTHON=${PY}
RECON_PYTHON=${PY}
E8_EXECUTOR_HOSTS=e8-w1,e8-w2,e8-w3,e8-w4
EOF
set +e
out="$(bash "${CHECK}" "${work}/no-master.env" 2>&1)"
rc=$?
set -e
if [[ "${rc}" -eq 0 || "${out}" != *"SPARK_MASTER"* ]]; then
  echo "ENV_TEST_FAIL incomplete file rc=${rc} out=${out}" >&2
  exit 1
fi
echo "PASS env file without SPARK_MASTER exits ${rc}"

# The timed wrapper sources the inner file under set -e. A missing inner file
# must stop the wrapper before any later command.
cat > "${work}/spark_timed_env.sh" <<'EOF'
set -euo pipefail
set -a
. /opt/recon/spark_runtime.env
set +a
EOF
# Point the wrapper at a missing inner file by running it from a copy.
sed "s|/opt/recon/spark_runtime.env|${work}/missing.env|" "${work}/spark_timed_env.sh" > "${work}/wrapper.sh"
cat > "${work}/driver.sh" <<EOF
#!/bin/bash
set -euo pipefail
. "${work}/wrapper.sh"
echo SPARK_STARTED
EOF
chmod +x "${work}/driver.sh"
set +e
out="$(bash "${work}/driver.sh" 2>&1)"
rc=$?
set -e
if [[ "${rc}" -eq 0 || "${out}" == *"SPARK_STARTED"* ]]; then
  echo "ENV_TEST_FAIL wrapper reached Spark rc=${rc} out=${out}" >&2
  exit 1
fi
echo "PASS missing inner env file stops before Spark rc=${rc}"

write_env() {
  local master="$1" dest="$2"
  cat > "${dest}" <<EOF
SPARK_MASTER=${master}
SPARK_DRIVER_HOST=10.0.0.5
PYSPARK_PYTHON=${PY}
RECON_PYTHON=${PY}
E8_EXECUTOR_HOSTS=e8-w1,e8-w2,e8-w3,e8-w4
EOF
}

expect_refuse() {
  local label="$1" master="$2"
  write_env "${master}" "${work}/bad.env"
  set +e
  out="$(bash "${CHECK}" "${work}/bad.env" 10.0.0.5 2>&1)"
  rc=$?
  set -e
  if [[ "${rc}" -eq 0 || "${out}" != *"SPARK_RUNTIME_REFUSED"* ]]; then
    echo "ENV_TEST_FAIL ${label} rc=${rc} out=${out}" >&2
    exit 1
  fi
  echo "PASS ${label} exits ${rc}"
}

expect_refuse "spark://localhost:7077" "spark://localhost:7077"
expect_refuse "spark://127.0.0.2:7077" "spark://127.0.0.2:7077"
expect_refuse "local[2]" "local[2]"
expect_refuse "127.0.0.1 with trailing space" "spark://127.0.0.1:7077 "

write_env "" "${work}/empty.env"
# An explicit empty assignment still leaves SPARK_MASTER empty after source.
set +e
out="$(bash "${CHECK}" "${work}/empty.env" 10.0.0.5 2>&1)"
rc=$?
set -e
if [[ "${rc}" -eq 0 || "${out}" != *"SPARK_MASTER"* ]]; then
  echo "ENV_TEST_FAIL empty SPARK_MASTER rc=${rc} out=${out}" >&2
  exit 1
fi
echo "PASS empty SPARK_MASTER exits ${rc}"

write_env "spark://10.0.0.5:7077" "${work}/ok.env"
out="$(bash "${CHECK}" "${work}/ok.env" 10.0.0.5 2>&1)"
if [[ "${out}" != *"SPARK_RUNTIME_OK master=spark://10.0.0.5:7077"* ]]; then
  echo "ENV_TEST_FAIL correct IP out=${out}" >&2
  exit 1
fi
echo "PASS recorded internal IP"
echo "SPARK_ENV_TESTS_OK"
