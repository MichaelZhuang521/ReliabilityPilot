#!/usr/bin/env bash
set -euo pipefail
for tool in docker kind kubectl python3; do
    command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 1; }
done
# Accept only a local Unix socket. Ignore any inherited remote Docker context.
unset DOCKER_CONTEXT
export DOCKER_HOST="${DOCKER_HOST:-unix:///var/run/docker.sock}"
[[ "$DOCKER_HOST" == unix:///* ]] || { echo "Local Docker socket required" >&2; exit 1; }
export KIND_EXPERIMENTAL_PROVIDER=docker
work=$(mktemp -d)
export KUBECONFIG="$work/config"
cluster="rp-$(python3 -c 'import secrets; print(secrets.token_hex(6))')"
echo "Disposable cluster $cluster"
cleanup() {
    kind delete cluster --name "$cluster"
    rm -rf -- "$work"
}
trap cleanup EXIT
kind create cluster --name "$cluster" --kubeconfig "$KUBECONFIG" --wait 120s
[[ "$(kubectl config current-context)" == "kind-$cluster" ]] || exit 1
k() {
    kubectl --kubeconfig "$KUBECONFIG" --context "kind-$cluster" --namespace payment-lab "$@"
}
# Pull the node architecture directly to avoid importing incomplete multi-platform archives.
docker exec "${cluster}-control-plane" crictl pull docker.io/library/python:3.12-slim
kubectl --context "kind-$cluster" create namespace payment-lab
k create configmap payment-code --from-file=split.py --from-file=lab.py
python3 kind_lab.py servers | k apply -f -
k rollout status deployment --timeout=120s
kubectl --context "kind-$cluster" -n kube-system rollout status deployment/coredns --timeout=90s
python3 kind_lab.py probe | k apply -f -
for _ in {1..45}; do
    state=$(k get job probe -o jsonpath='{.status.conditions[?(@.status=="True")].type}')
    case "$state" in
        *Complete*) k logs job/probe; exit 0 ;;
        *Failed*) break ;;
    esac
    sleep 2
done
k get pods,services,endpointslices
k logs job/probe || true
for role in payment relay ledger; do k logs "deployment/$role" --tail=40 || true; done
exit 1
