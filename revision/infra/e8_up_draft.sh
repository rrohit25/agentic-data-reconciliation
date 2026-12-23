#!/bin/bash
# Replacement distributed evaluation. Draft until E8_DRAFT_EXECUTE is set.
# E8_DRY_RUN=1 prints gcloud commands and remote scripts. It does not create resources.
# The $150 budget is an alert only. It does not stop these VMs. $2.20/h is an estimate.
set -euo pipefail

if [[ "${E8_DRY_RUN:-}" != "1" && "${E8_DRAFT_EXECUTE:-}" != "I_HAVE_READ_THE_SPEC" ]]; then
  echo "Draft only. Refusing to create VMs, disks, addresses, or buckets." >&2
  echo "See revision/infra/E8_INFRA_SPEC.md." >&2
  exit 1
fi

# shellcheck source=e8_remote.sh
source "$(cd "$(dirname "$0")" && pwd)/e8_remote.sh"

PROJECT=YOUR_GCP_PROJECT_ID
ZONE=us-central1-a
BUCKET="gs://${PROJECT}-e8"

show_remote() {
  local host="$1"
  local body="$2"
  echo "REMOTE ${host}"
  printf '%s\n' "${body}"
  e8_ssh_script "${host}" "${body}"
}

E8_RUN_DIR="${E8_RUN_DIR:-$(cd "$(dirname "$0")" && pwd)/runs/e8_up}"
e8_ensure_key
echo "Budget note: the monthly budget is an alert only. It will not delete these VMs. Cluster cost is an estimate of \$2.20/h."
DURATION="${E8_MAX_RUN_DURATION:-3h}"
echo "VM backstop: max-run-duration=${DURATION} and instance-termination-action=DELETE. Bucket objects delete after 1 day."

# Refuse before any create. A second launch must not touch a cluster it does not own.
e8_refuse_existing
# This gcloud (SDK 589) rejects --labels on `storage buckets create`.
# Create first, journal immediately, then label. A failed label must not
# forget the bucket.
run_gcloud storage buckets create "${BUCKET}" --project="${PROJECT}" --location=us-central1 \
  --uniform-bucket-level-access
e8_note_created buckets "${BUCKET}"
if ! run_gcloud storage buckets update "${BUCKET}" --update-labels="e8-run-id=$(e8_run_label)"; then
  echo "BUCKET_LABEL_FAILED ${BUCKET}; teardown is already armed" >&2
fi
# BSD mktemp only replaces Xs at the end of the template. A .json suffix makes
# the name literal, so the second run dies with "File exists".
LIFECYCLE="$(mktemp -t e8-lifecycle)"
cat > "${LIFECYCLE}" <<'EOF'
{"rule":[{"action":{"type":"Delete"},"condition":{"age":1}}]}
EOF
run_gcloud storage buckets update "${BUCKET}" --lifecycle-file="${LIFECYCLE}"

for name in e8-m e8-w1 e8-w2 e8-w3 e8-w4; do
  e8_create disks "${name}-data" \
    --project="${PROJECT}" --zone="${ZONE}" \
    --type=pd-ssd --size=64GB
done

COMMON=(
  --project="${PROJECT}" --zone="${ZONE}"
  --image-family=debian-12 --image-project=debian-cloud
  --boot-disk-size=30GB --boot-disk-type=pd-balanced
)
e8_create instances e8-m \
  --machine-type=n2-highmem-8 \
  "${COMMON[@]}" \
  --max-run-duration="${DURATION}" \
  --instance-termination-action=DELETE \
  --scopes=storage-rw,compute-ro,logging-write \
  --metadata=enable-oslogin=FALSE \
  --metadata-from-file="ssh-keys=${E8_SSH_KEYS_FILE}" \
  --disk=name=e8-m-data,device-name=data,mode=rw,auto-delete=yes
for w in e8-w1 e8-w2 e8-w3 e8-w4; do
  e8_create instances "${w}" \
    --machine-type=n2-standard-8 \
    "${COMMON[@]}" \
    --max-run-duration="${DURATION}" \
    --instance-termination-action=DELETE \
    --scopes=storage-ro,compute-ro,logging-write \
    --metadata=enable-oslogin=FALSE \
    --metadata-from-file="ssh-keys=${E8_SSH_KEYS_FILE}" \
    --disk="name=${w}-data,device-name=data,mode=rw,auto-delete=yes"
done

echo "HOSTS recorded after create. Later ssh uses these addresses, not gcloud."
e8_record_ips

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MOUNT="$(cat "${SCRIPT_DIR}/e8_mount_data.sh")"

INSTALL=$(cat <<'EOF'
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
sudo apt-get update
sudo apt-get install -y openjdk-17-jre-headless python3-venv python3-pip curl ca-certificates
sudo mkdir -p /opt/recon
sudo chown -R "$USER:$USER" /opt/recon
python3 -m venv /opt/recon/.venv
/opt/recon/.venv/bin/pip install -U pip
/opt/recon/.venv/bin/pip install \
  'pyspark==3.5.3' 'numpy==2.4.6' 'pandas==3.0.6' 'pyarrow==26.0.0' 'kafka-python==2.2.3'
echo READY >/opt/recon/READY
EOF
)

MASTER_UP=$(cat <<'EOF'
set -euo pipefail
export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
export SPARK_HOME=/opt/recon/.venv/lib/python3.11/site-packages/pyspark
MASTER_IP=$(curl -sf -H "Metadata-Flavor: Google" http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/ip)
if [[ ! -x /opt/kafka/bin/kafka-server-start.sh ]]; then
  curl -fsSL -o /tmp/kafka.tgz https://downloads.apache.org/kafka/4.1.2/kafka_2.13-4.1.2.tgz \
    || curl -fsSL -o /tmp/kafka.tgz https://archive.apache.org/dist/kafka/4.1.2/kafka_2.13-4.1.2.tgz
  sudo tar -C /opt -xzf /tmp/kafka.tgz
  sudo ln -sfn /opt/kafka_2.13-4.1.2 /opt/kafka
fi
sudo mkdir -p /opt/kafka_2.13-4.1.2/logs
sudo chown -R "$USER:$USER" /opt/kafka_2.13-4.1.2
export LOG_DIR=/opt/kafka/logs
if ! ss -ltn | grep -q ':9092'; then
  CID=$(/opt/kafka/bin/kafka-storage.sh random-uuid)
  /opt/kafka/bin/kafka-storage.sh format --standalone -t "$CID" -c /opt/kafka/config/server.properties
  /opt/kafka/bin/kafka-server-start.sh -daemon /opt/kafka/config/server.properties
fi
kafka_ok=0
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
  if /opt/kafka/bin/kafka-broker-api-versions.sh --bootstrap-server localhost:9092 >/dev/null 2>&1; then
    kafka_ok=1
    break
  fi
  sleep 2
done
if [[ "$kafka_ok" -ne 1 ]]; then
  echo "KAFKA_UNHEALTHY broker did not respond on localhost:9092" >&2
  exit 1
fi
echo "KAFKA_OK localhost:9092"
mkdir -p /opt/recon/logs /mnt/data/logs
if ! ss -ltn | grep -q ':7077'; then
  nohup "$SPARK_HOME/bin/spark-class" org.apache.spark.deploy.master.Master \
    --host "$MASTER_IP" --port 7077 --webui-port 8080 \
    > /opt/recon/logs/master.log 2>&1 &
fi
echo "$MASTER_IP" > /opt/recon/MASTER_IP
# One identity file for preflight and the timed driver. Heaps are set by the caller.
cat > /opt/recon/spark_runtime.env <<ENV
SPARK_MASTER=spark://${MASTER_IP}:7077
SPARK_DRIVER_HOST=${MASTER_IP}
PYSPARK_PYTHON=/opt/recon/.venv/bin/python
RECON_PYTHON=/opt/recon/.venv/bin/python
PYTHONPATH=/opt/recon/app
SPARK_EXECUTOR_CORES=6
E8_EXECUTOR_HOSTS=e8-w1,e8-w2,e8-w3,e8-w4
E8_CACHE_DROP_HOOK=/opt/recon/e8_drop_caches.sh
ENV
cat > /opt/recon/spark_timed_env.sh <<'ENV'
set -euo pipefail
set -a
. /opt/recon/spark_runtime.env
set +a
export SPARK_EXECUTOR_MEMORY=20g
export SPARK_DRIVER_MEMORY=12g
ENV
echo MASTER_UP
EOF
)

for host in e8-m e8-w1 e8-w2 e8-w3 e8-w4; do
  show_remote "${host}" "$(printf 'E8_RUN_ID=%q\n%s\n' "${E8_RUN_ID}" "${MOUNT}")"
  show_remote "${host}" "${INSTALL}"
done
show_remote e8-m "${MASTER_UP}"

WORKER_UP=$(cat <<'EOF'
set -euo pipefail
export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64
export SPARK_HOME=/opt/recon/.venv/lib/python3.11/site-packages/pyspark
: "${MASTER_IP:?worker missing MASTER_IP}"
mkdir -p /opt/recon/logs /opt/recon/work /mnt/data/parquet
if ! pgrep -f org.apache.spark.deploy.worker.Worker >/dev/null; then
  nohup "$SPARK_HOME/bin/spark-class" org.apache.spark.deploy.worker.Worker "spark://${MASTER_IP}:7077" \
    --cores 6 --memory 26g --work-dir /opt/recon/work > /opt/recon/logs/worker.log 2>&1 &
fi
echo WORKER_UP
EOF
)

echo "REMOTE workers start against the master IP recorded for e8-m"
printf '%s\n' "${WORKER_UP}"
MASTER_IP="$(e8_host_field e8-m 3)"
for w in e8-w1 e8-w2 e8-w3 e8-w4; do
  e8_ssh_script "${w}" "$(printf 'MASTER_IP=%q\n%s\n' "${MASTER_IP}" "${WORKER_UP}")"
done

echo "Up finished. Each VM formatted its own pd-ssd at /mnt/data. No shared filesystem. Spark master and Kafka are on e8-m. Four workers point at the master."
