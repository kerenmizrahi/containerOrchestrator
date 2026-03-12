import subprocess
from pathlib import Path
from tests.utils import wait_for_task, connection_task, assure_image_exist, assert_load_balancer_result, get_pod_data, \
    get_service_data, get_replica_pod_data
import requests
from orchestrator.podman_lib import PodmanLib

import pytest


def wait_for_orchestrator_startup(timeout: int = 60):
    """
    Wait for the orchestrator to start up by checking its health endpoint.
    """
    url = "http://localhost:3000/healthz"
    podman_lib = PodmanLib()

    wait_for_task(connection_task(url), timeout, "Orchestrator startup check")
    wait_for_task(lambda: len(podman_lib.list_podman_containers_names_and_tokens()) == 0,
                  task_name="no old resources at test start")


def check_orchestrator_running():
    """
    use ps to check if orchestrator.py is running
    """
    result = subprocess.run(["pgrep", "-f", "orchestrator.py"], capture_output=True, text=True)
    return result.returncode == 0


def task_inner_network(namespace, fromPod: str, toPod: str):
    def task():
        cmd = ["podman", "exec", f"{namespace}_{fromPod}", "curl", "-m","5", "-s", f"http://{toPod}:5000/"]
        inner_resp = subprocess.run(cmd, capture_output=True, text=True)
        if inner_resp.returncode != 0:
            print(f"Error connecting from pod1 to pod2: {inner_resp.stderr}")
            return False
        return inner_resp.stdout.strip() == toPod
    return task


@pytest.fixture(scope="function", autouse=True)
def run_orchestrator_server():
    """
    Fixture to start and stop the orchestrator server for end-to-end tests.
    """
    podman_lib = PodmanLib()
    assure_image_exist(podman_lib, "health-content")

    current_dir = Path(__file__).resolve().parent.parent
    process = subprocess.Popen(["uv", "run", f"{current_dir}/orchestrator.py"])
    try:
        wait_for_orchestrator_startup()
        yield
    finally:
        # Stop the orchestrator server
        process.terminate()
        process.wait()


def test_service_load_balance():
    """
    End-to-end test to verify service load balancing across pods.
    """
    podman_lib = PodmanLib()
    print("########## starting test_service_load_balance ##########")

    # Create service
    requests.post("http://localhost:3000/api/v1/namespaces/default/services", json=get_service_data())
    result = requests.get("http://localhost:3000/api/v1/namespaces/default/services/health-service")
    assert result.status_code == 200
    assert result.json()["metadata"]["name"] == "health-service"

    # Apply pods
    requests.post("http://localhost:3000/api/v1/namespaces/default/pods", json=get_pod_data("pod1"))
    requests.post("http://localhost:3000/api/v1/namespaces/default/pods", json=get_pod_data("pod2"))

    result = requests.get("http://localhost:3000/api/v1/namespaces/default/pods/pod1")
    assert result.status_code == 200
    assert result.json()["metadata"]["name"] == "pod1"

    result = requests.get("http://localhost:3000/api/v1/namespaces/default/pods/pod2")
    assert result.status_code == 200
    assert result.json()["metadata"]["name"] == "pod2"

    print("########## Waiting for connection ##########")
    wait_for_task(
        connection_task("http://localhost:2000/"),
        timeout=60,
        task_name="service availability check"
    )

    # Test load balancing
    assert_load_balancer_result({"pod1", "pod2"})

    # test inner connection from pod to pod
    wait_for_task(task_inner_network("default", "pod1", "pod2"),
                  task_name="pod1 to pod2 connectivity",
                  timeout=60)

    print("########## removing and changing existing pods ##########")

    # test changes to the load balancer
    podman_lib.delete_podman_container("default_pod2")
    wait_for_task(lambda: len(podman_lib.list_podman_containers_names_and_tokens()) == 3, task_name="containers are up")

    pod1 = get_pod_data("pod1")
    pod1["metadata"]["app"] = "not-health"
    requests.put("http://localhost:3000/api/v1/namespaces/default/pods/pod1", json=pod1)
    requests.post("http://localhost:3000/api/v1/namespaces/default/pods", json=get_pod_data("pod3"))
    wait_for_task(lambda: len(podman_lib.list_podman_containers_names_and_tokens()) == 4, task_name="containers are up")
    wait_for_task(connection_task("http://localhost:2000/"), task_name="service availability check")
    assert_load_balancer_result({"pod2", "pod3"})

    # Cleanup
    requests.delete("http://localhost:3000/api/v1/namespaces/default/pods/pod1")
    requests.delete("http://localhost:3000/api/v1/namespaces/default/pods/pod2")
    requests.delete("http://localhost:3000/api/v1/namespaces/default/pods/pod3")
    requests.delete("http://localhost:3000/api/v1/namespaces/default/services/health-service")

    wait_for_task(
        lambda: podman_lib.list_podman_containers_names_and_tokens() == {},
        task_name="delete all test resources",
        timeout=40
    )


def test_service_replica_scale_up_done():
    podman_lib = PodmanLib()

    requests.post("http://localhost:3000/api/v1/namespaces/default/services", json=get_service_data())
    result = requests.get("http://localhost:3000/api/v1/namespaces/default/services/health-service")
    assert result.status_code == 200
    assert result.json()["metadata"]["name"] == "health-service"

    replica = get_replica_pod_data("replica1", "replica-pod", 3)
    requests.post("http://localhost:3000/api/v1/namespaces/default/replicasets/", json=replica)
    result = requests.get("http://localhost:3000/api/v1/namespaces/default/replicasets/replica1")
    assert result.status_code == 200
    assert result.json()["metadata"]["name"] == "replica1"

    wait_for_task(
        lambda: len(podman_lib.list_podman_containers_names_and_tokens()) == 4,
        timeout=60,
        task_name="replica pod creation"
    )

    wait_for_task(
        connection_task("http://localhost:2000/"),
        timeout=60,
        task_name="service availability check"
    )

    result = requests.get("http://localhost:2000/")
    assert result.status_code == 200
    assert result.text == "replica"

    result = requests.get("http://localhost:3000/api/v1/namespaces/default/pods")
    assert result.status_code == 200
    print(result.json())
    pods = result.json().get("items")

    assert len(pods) == 3

    requests.delete(f"http://localhost:3000/api/v1/namespaces/default/pods/{pods[0]['metadata']['name']}")

    wait_for_task(
        lambda: len(requests.get("http://localhost:3000/api/v1/namespaces/default/pods").json().get("items")) == 3,
        timeout=60,
        task_name="replica pod recreation"
    )

    replica["spec"]["replicas"] = 5
    requests.put("http://localhost:3000/api/v1/namespaces/default/replicasets/replica1", json=replica)
    wait_for_task(
        lambda: len(podman_lib.list_podman_containers_names_and_tokens()) == 6,
        timeout=60,
        task_name="replica pod scaling up"
    )

    wait_for_task(
        lambda: len(requests.get("http://localhost:3000/api/v1/namespaces/default/pods").json().get("items")) == 5,
        timeout=60,
        task_name="replica pod recreation"
    )

    replica["spec"]["replicas"] = 2
    requests.put("http://localhost:3000/api/v1/namespaces/default/replicasets/replica1", json=replica)
    wait_for_task(
        lambda: len(podman_lib.list_podman_containers_names_and_tokens()) == 3,
        timeout=60,
        task_name="replica pod scaling up"
    )

    wait_for_task(
        lambda: len(requests.get("http://localhost:3000/api/v1/namespaces/default/pods").json().get("items")) == 2,
        timeout=60,
        task_name="replica pod recreation"
    )

    requests.delete("http://localhost:3000/api/v1/namespaces/default/replicasets/replica1")
    requests.delete("http://localhost:3000/api/v1/namespaces/default/services/health-service")
    wait_for_task(
        lambda: len(podman_lib.list_podman_containers_names_and_tokens()) == 0,
        timeout=60,
        task_name="replica pod scaling up"
    )


def test_service_replica_template_change():
    podman_lib = PodmanLib()

    print("########## starting test_service_replica_template_change ##########")

    requests.post("http://localhost:3000/api/v1/namespaces/default/services", json=get_service_data())
    result = requests.get("http://localhost:3000/api/v1/namespaces/default/services/health-service")
    assert result.status_code == 200
    assert result.json()["metadata"]["name"] == "health-service"

    replica = get_replica_pod_data("replica1", "replica-pod", 3)
    requests.post("http://localhost:3000/api/v1/namespaces/default/replicasets/", json=replica)
    result = requests.get("http://localhost:3000/api/v1/namespaces/default/replicasets/replica1")
    assert result.status_code == 200
    assert result.json()["metadata"]["name"] == "replica1"

    print("########## Waiting for replica pods to be created ##########")

    wait_for_task(
        lambda: len(podman_lib.list_podman_containers_names_and_tokens()) == 4,
        timeout=60,
        task_name="replica pod creation"
    )

    print("########## Waiting for service to be available ##########")

    wait_for_task(
        connection_task("http://localhost:2000/"),
        timeout=60,
        task_name="service availability check"
    )

    result = requests.get("http://localhost:2000/")
    assert result.status_code == 200
    assert result.text == "replica"

    print("########## Changing replica pod template ##########")

    replica["spec"]["template"]["spec"]["containers"][0]["env"]["CONTENT"] = "new_content"
    print(replica)
    requests.put("http://localhost:3000/api/v1/namespaces/default/replicasets/replica1", json=replica)

    print("########## Waiting for replica pods to be recreated ##########")

    def task():
        try:
            res = requests.get("http://localhost:2000", timeout=5)
            print(f"Got response: {res.text}")
            return res.status_code == 200 and res.text == "new_content"
        except Exception as e:
            print(f"Exception during request: {e}")
            return False

    wait_for_task(
        task,
        timeout=90,
        task_name="getting new content"
    )

    print("########## Cleaning up ##########")

    requests.delete("http://localhost:3000/api/v1/namespaces/default/replicasets/replica1")
    requests.delete("http://localhost:3000/api/v1/namespaces/default/services/health-service")

    print("########## Waiting for all pods to be deleted ##########")
    wait_for_task(
        lambda: len(podman_lib.list_podman_containers_names_and_tokens()) == 0,
        timeout=60,
        task_name="replica pod scaling up"
    )


def test_rest_errors():
    print("########## starting test_rest_errors ##########")

    # Get non-existing service
    result = requests.get("http://localhost:3000/api/v1/namespaces/default/services/nonexistent")
    assert result.status_code == 404

    # Delete non-existing pod
    result = requests.delete("http://localhost:3000/api/v1/namespaces/default/pods/nonexistent")
    assert result.status_code == 404

    # Update pod with wrong kind
    pod_data = get_pod_data("pod1")
    result = requests.put("http://localhost:3000/api/v1/namespaces/default/pods/pod1",
                          json={**pod_data, "kind": "Service"})
    assert result.status_code == 400

    # Create service with invalid selector
    service_data = get_service_data()
    service_data["spec"]["selector"] = "invalid_selector"
    result = requests.post("http://localhost:3000/api/v1/namespaces/default/services", json=service_data)
    assert result.status_code == 400

    pod_data = get_pod_data("pod2")
    pod_data["spec"] = {}  # Invalid spec
    result = requests.post("http://localhost:3000/api/v1/namespaces/default/pods", json=pod_data)
    assert result.status_code == 400
