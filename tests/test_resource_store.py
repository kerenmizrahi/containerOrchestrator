import time
from typing import Dict

from orchestrator import OrchestratorCluster, ResourceStore, PodResource


def get_pod_resource(name: str, selector: Dict[str, str], namespace: str):
    spec = {
        "containers": [{
            "name": name,
            "image": "ping:latest",
            "env": {
                "HEALTH_SERVICE": f"health-service:2000"
            }
        }]
    }
    return PodResource(name, spec, metadata=selector, namespace=namespace)


def test_store_pod_listing():
    store = ResourceStore()
    pod1 = get_pod_resource("pod1", {"app": "health"}, "correct")
    pod2 = get_pod_resource("pod2", {"app": "not health"}, "correct")
    pod3 = get_pod_resource("pod3", {"app": "health"}, "correct")
    pod4 = get_pod_resource("pod4", {"app": "health"}, "not_correct")
    pod5 = get_pod_resource("pod5", {"new": "health"}, "correct")

    store.create_or_update(pod1)
    store.create_or_update(pod2)
    store.create_or_update(pod3)
    store.create_or_update(pod4)
    store.create_or_update(pod5)

    assert len(store.list("Pod", namespace="correct")) == 4
    assert len(store.list("Pod", namespace="not_correct")) == 1

    assert len(store.list_by_selector({"app": "health"}, namespace="correct")) == 2
    assert len(store.list_by_selector({"new": "health"}, namespace="correct")) == 1
    assert len(store.list_by_selector({"app": "not health"}, namespace="correct")) == 1
    assert len(store.list_by_selector({"app": "health"}, namespace="not_correct")) == 1
