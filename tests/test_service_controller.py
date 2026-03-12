import time

from orchestrator import OrchestratorCluster
from tests.podman_lib_mock import PodmanLibMock


def get_pod_resource_dict(name: str, appLabel: str):
    return {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {
            "name": name,
            "app": appLabel
        },
        "spec": {
            "containers": [{
                "name": name,
                "image": "ping:latest",
                "env": {
                    "HEALTH_SERVICE": f"health-service:2000"
                }
            }]
        }
    }


def get_service_resource_dict():
    return {
        "apiVersion": "v1",
        "kind": "Service",
        "metadata": {
            "name": "health-service"
        },
        "spec": {
            "selector": {
                "app": "health"
            },
            "ports": [{
                "protocol": "TCP",
                "port": 2000,
                "targetPort": 5000
            }],
            "type": "ClusterIP"
        }
    }


def test_service_controller_run_and_update_service():
    podman_lib = PodmanLibMock()
    cluster = OrchestratorCluster(podman_lib)
    cluster.start()
    pod1 = get_pod_resource_dict("pod1", "health")
    pod2 = get_pod_resource_dict("pod2", "not health")
    pod3 = get_pod_resource_dict("pod3", "health")
    pod4 = get_pod_resource_dict("pod4", "health")

    cluster.apply_resource(pod1, namespace="correct")
    cluster.apply_resource(pod2, namespace="correct")
    cluster.apply_resource(pod3, namespace="correct")
    cluster.apply_resource(pod4, namespace="not_correct")
    service = get_service_resource_dict()
    cluster.apply_resource(service, namespace="correct")
    time.sleep(2)

    assert podman_lib.create_podman_service_counter == 1
    assert podman_lib.delete_podman_container_counter == 1
    assert podman_lib.services.get("correct_service_health-service") is not None
    service_info = podman_lib.services["correct_service_health-service"]
    assert sorted(service_info[0]) == sorted(["pod1", "pod3"])

    pod5 = get_pod_resource_dict("pod5", "health")
    cluster.apply_resource(pod5, namespace="correct")
    time.sleep(2)
    service_info = podman_lib.services["correct_service_health-service"]

    assert sorted(service_info[0]) == sorted(["pod1", "pod3", "pod5"])
    assert podman_lib.create_podman_service_counter == 2
    assert podman_lib.delete_podman_container_counter == 2

    cluster.stop()
