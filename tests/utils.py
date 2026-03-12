import time
from pathlib import Path

import requests

from orchestrator import PodmanLib


def wait_for_task(predicate, timeout: int = 60, task_name: str = "predicate"):
    """
    Loop until the predicate returns True or the timeout is reached.
    """
    start_time = time.time()
    while time.time() - start_time < timeout:
        if predicate():
            return True
        time.sleep(1)
    raise TimeoutError(f"{task_name} did not return True within the given timeout")


def connection_task(url: str):
    def check_connection():
        try:
            response = requests.get(url, timeout=5)
            return response.status_code == 200
        except requests.ConnectionError:
            return False
    return check_connection


def assure_image_exist(podman_lib: PodmanLib, image_name: str):
    if image_name in podman_lib.list_installed_images():
        return
    print(f"{image_name} image is not installed, building image using docker file")
    test_dir = Path(__file__).resolve().parent
    file_path = test_dir / f"Dockerfile-{image_name}"
    podman_lib.build_image(str(file_path), image_name)


def assert_load_balancer_result(expected_data, url="http://localhost:2000/"):
    responses = set()
    for _ in range(30):
        try:
            resp = requests.get(url, timeout=5)
            responses.add(resp.text)
            if len(responses) == len(expected_data):
                break
        except (requests.ConnectionError, requests.exceptions.Timeout):
            pass
        time.sleep(0.5)

    assert responses == set(expected_data)




def get_service_data():
    return {
        "apiVersion": "v1",
        "kind": "Service",
        "metadata": {"name": "health-service"},
        "spec": {
            "selector": {"app": "health"},
            "ports": [{"protocol": "TCP", "port": 2000, "targetPort": 5000}],
            "type": "ClusterIP"
        }
    }


def get_pod_data(name):
    return {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {"name": name, "app": "health"},
        "spec": {
            "containers": [{
                "name": name,
                "image": "health-content:latest",
                "env": {
                    "CONTENT": name
                }
            }]
        }
    }


def get_replica_pod_data(replica_name, container_name, replica_count, selector=None):
    if selector is None:
        selector = {"app": "health"}

    return {
        "apiVersion": "apps/v1",
        "kind": "ReplicaSet",
        "metadata": {
            "name": replica_name
        },
        "spec": {
            "replicas": replica_count,
            "selector": selector,
            "template": {
                "metadata": selector,
                "spec": {
                    "containers": [{
                        "name": container_name,
                        "image": "health-content:latest",
                        "env": {
                            "CONTENT": "replica"
                        }
                    }]
                },
            }
        }
    }
