"""Generate Kubernetes resources for the disposable payment drill."""
import json
import sys

from split import NEXT


def pod(role):
    container = {
        "name": role, "image": "python:3.12-slim", "imagePullPolicy": "Never",
        "command": ["python", "-B", "/lab/split.py", role],
        "securityContext": {"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": True,
                            "capabilities": {"drop": ["ALL"]}},
        "resources": {"requests": {"cpu": "50m", "memory": "32Mi"},
                      "limits": {"memory": "128Mi"}},
        "volumeMounts": [{"name": "code", "mountPath": "/lab", "readOnly": True}],
    }
    volumes = [{"name": "code", "configMap": {"name": "payment-code"}}]
    if role == "probe":
        container["volumeMounts"].append({"name": "output", "mountPath": "/tmp"})
        volumes.append({"name": "output", "emptyDir": {"sizeLimit": "8Mi"}})
    else:
        container["readinessProbe"] = {
            "exec": {"command": ["python", "-B", "/lab/split.py", "health", "--check-role", role]},
            "periodSeconds": 2, "timeoutSeconds": 5, "successThreshold": 2,
        }
    return {
        "metadata": {"labels": {"app": role}},
        "spec": {
            "automountServiceAccountToken": False, "enableServiceLinks": False,
            "securityContext": {"runAsNonRoot": True, "runAsUser": 65534,
                                "runAsGroup": 65534, "fsGroup": 65534,
                                "seccompProfile": {"type": "RuntimeDefault"}},
            "restartPolicy": "Never" if role == "probe" else "Always",
            "containers": [container], "volumes": volumes,
        },
    }


def resources(stage):
    if stage == "probe":
        yield {"apiVersion": "batch/v1", "kind": "Job", "metadata": {"name": "probe"},
               "spec": {"backoffLimit": 0, "activeDeadlineSeconds": 60, "template": pod("probe")}}
        return
    if stage != "servers":
        raise ValueError("Expected servers or probe")
    for role in NEXT:
        labels = {"app": role}
        yield {"apiVersion": "v1", "kind": "Service", "metadata": {"name": role},
               "spec": {"type": "ClusterIP", "selector": labels, "ports": [{"port": 8080}]}}
        yield {"apiVersion": "apps/v1", "kind": "Deployment", "metadata": {"name": role},
               "spec": {"replicas": 1, "selector": {"matchLabels": labels}, "template": pod(role)}}


if __name__ == "__main__":
    print(json.dumps({"apiVersion": "v1", "kind": "List", "items": list(resources(sys.argv[1]))}))
