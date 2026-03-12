import time
import pytest

from orchestrator.resources import PodResource
from orchestrator.orchestrator_cluster import OrchestratorCluster
from tests.podman_lib_mock import PodmanLibMock


def get_resource_dict():
    return {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {
            "name": "ping"
        },
        "spec": {
            "containers": [{
                "name": "ping",
                "image": "health-check",
                "env": {
                    "HEALTH_SERVICE": "health-service:2000"
                }
            }]
        }
    }


def test_update_token_generation():
    resource_dict = get_resource_dict()
    metadata = resource_dict.get("metadata", {})
    name = metadata.get("name")
    spec = resource_dict.get("spec", {})
    a = PodResource(name, spec, metadata=metadata, namespace="default")
    b = PodResource(name, spec, metadata=metadata, namespace="default")

    assert a.update_token != b.update_token


def test_pod_controller_restart_deleted_pod():
    podman_lib = PodmanLibMock()
    cluster = OrchestratorCluster(podman_lib)
    cluster.start()
    resource_dict = get_resource_dict()

    cluster.apply_resource(resource_dict, namespace="default")
    time.sleep(4)
    assert ("default_ping" in podman_lib.list_podman_containers_names_and_tokens())
    assert podman_lib.create_podman_container_from_pod_counter == 1

    del podman_lib.pods["default_ping"]
    time.sleep(2)
    assert ("default_ping" in podman_lib.list_podman_containers_names_and_tokens())
    assert podman_lib.create_podman_container_from_pod_counter == 2

    cluster.stop()



def test_pod_controller_pod_update():
    podman_lib = PodmanLibMock()
    cluster = OrchestratorCluster(podman_lib)
    cluster.start()
    resource_dict = get_resource_dict()
    cluster.apply_resource(resource_dict, namespace="default")
    time.sleep(2)
    assert ("default_ping" in podman_lib.list_podman_containers_names_and_tokens())
    assert podman_lib.create_podman_container_counter == 1

    current_token = podman_lib.list_podman_containers_names_and_tokens()["default_ping"]
    resource_dict["spec"]["containers"][0]["env"]["HEALTH_SERVICE"] = "health-service:3000"
    cluster.apply_resource(resource_dict, namespace="default")
    time.sleep(2)
    assert (podman_lib.list_podman_containers_names_and_tokens()["default_ping"] != current_token)
    assert podman_lib.delete_podman_container_counter == 1
    assert podman_lib.create_podman_container_counter == 2

    cluster.stop()
