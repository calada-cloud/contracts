#!/usr/bin/env bash
# Applies the CRDs and examples to the current cluster, then checks that the
# API server refuses what the contract forbids. Uses the namespace "boutique".
set -euo pipefail
cd "$(dirname "$0")/.."

refused() { # refused <what> <expected message> <command...>
  local what=$1 expected=$2 out
  shift 2
  if out=$("$@" 2>&1); then
    echo "FAIL $what: accepted" && exit 1
  elif ! grep -qF -- "$expected" <<<"$out"; then
    echo "FAIL $what: refused for another reason" && echo "$out" && exit 1
  fi
  echo "ok   refused: $what"
}
patch() { kubectl -n boutique patch postgres "$1" --type merge -p "$2"; }
create() { sed "$1" examples/postgres.yaml | kubectl create -f -; }
patch_deleted() { kubectl -n boutique patch deletedservice postgres-stats-db --type merge -p "$1"; }
create_deleted() { sed "$1" examples/deleted-service.yaml | kubectl create -f -; }

kubectl apply -f crds/
kubectl wait --for condition=Established --timeout 60s -f crds/
kubectl create namespace boutique --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f examples/

defaults=$(kubectl -n boutique get postgres boutique-db -o jsonpath='{.spec.replicas} {.spec.backup.enabled} {.spec.backup.schedule} {.spec.backup.retentionDays} {.spec.deletion.retainDays}')
[[ $defaults == "1 true 0 3 * * * 14 7" ]] || { echo "FAIL defaults: $defaults"; exit 1; }
echo "ok   defaults"

patch boutique-db '{"spec":{"resources":{"storage":"100Gi"}}}' >/dev/null && echo "ok   storage grows"
refused "smaller storage" "storage can grow but never shrink" patch boutique-db '{"spec":{"resources":{"storage":"20Gi"}}}'
refused "older version" "version can go up but never down" patch boutique-db '{"spec":{"version":"17"}}'
refused "restoreFrom added later" "restoreFrom can only be set at creation" patch boutique-db '{"spec":{"restoreFrom":{"name":"other"}}}'
refused "restoreFrom changed" "restoreFrom can only be set at creation" patch boutique-db-copy '{"spec":{"restoreFrom":{"name":"other"}}}'
refused "restoreFrom removed" "restoreFrom can only be set at creation" patch boutique-db-copy '{"spec":{"restoreFrom":null}}'
refused "unknown version" "Unsupported value" create 's/name: boutique-db/name: t1/; s/"18"/"12"/'
refused "unknown role" "Unsupported value" create 's/name: boutique-db/name: t2/; s/role: read/role: owner/'
refused "invalid memory" "should match" create 's/name: boutique-db/name: t3/; s/4Gi/4 gigas/'
refused "missing resources" "Required value" create 's/name: boutique-db/name: t4/; /memory:/d'

kept=$(kubectl -n boutique get deletedservice postgres-stats-db -o jsonpath='{.spec.recover} {.spec.source.spec.version} {.spec.source.spec.replicas} {.spec.source.spec.resources.storage} {.spec.source.spec.deletion.retainDays}')
[[ $kept == "false 17 1 20Gi 7" ]] || { echo "FAIL deleted service: $kept"; exit 1; }
echo "ok   deleted service keeps its source"

refused "source kind changed" "source never changes" patch_deleted '{"spec":{"source":{"kind":"Other"}}}'
refused "source size changed" "source never changes" patch_deleted '{"spec":{"source":{"spec":{"resources":{"storage":"50Gi"}}}}}'
refused "source field added" "source never changes" patch_deleted '{"spec":{"source":{"spec":{"backup":{"enabled":false}}}}}'
refused "source field removed" "source never changes" patch_deleted '{"spec":{"source":{"spec":{"version":null}}}}'
refused "deletedAt changed" "deletedAt never changes" patch_deleted '{"spec":{"deletedAt":"2026-12-23T14:05:31Z"}}'
patch_deleted '{"spec":{"recover":true}}' >/dev/null && echo "ok   recovery asked"
refused "recovery cancelled" "recover never goes back to false" patch_deleted '{"spec":{"recover":false}}'
refused "recovery removed" "recover never goes back to false" patch_deleted '{"spec":{"recover":null}}'
refused "name of another service" "name must be the kind in lowercase" create_deleted 's/name: postgres-stats-db/name: postgres-t5/'
refused "access in the source" "must not validate the schema (not)" create_deleted 's/stats-db/t6/; s/^      deletion:/      access: []\n&/'
refused "source without resources" "spec.source.spec.resources: Required value" create_deleted 's/stats-db/t7/; /^      resources:/,/storage:/d'
refused "source without deletion" "spec.source.spec.deletion: Required value" create_deleted 's/stats-db/t8/; /deletion:/,/retainDays:/d'

kubectl -n boutique delete -f examples/ >/dev/null
echo "All checks passed."
