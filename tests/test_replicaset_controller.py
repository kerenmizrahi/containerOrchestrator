import time
from orchestrator.orchestrator_cluster import OrchestratorCluster
from tests.podman_lib_mock import PodmanLibMock

def get_rs_resource_dict(name: str = "health-replicaset", selector_label: str = "health", replicas: int = 3):
    return {
        "apiVersion": "v1",
        "kind": "ReplicaSet",
        "metadata": {
            "name": name
        },
        "spec": {
            "replicas": replicas,
            "selector": {
                "app": selector_label
            },
            "template": {
                "metadata": {
                        "app": selector_label
                },
                "spec": {
                    "containers": [{
                        "name": "health-pod",
                        "image": "health-content",
                    }]
                }
            }
        }
    }

def get_pod_resource_dict(name: str, selector_label: str, image: str = "health-content"):
    return {
        "apiVersion": "v1",
        "kind": "Pod",
        "metadata": {
            "name": name,
            "app": selector_label
        },
        "spec": {
            "containers": [{
                "name": "health-pod",
                "image": image,
            }]
        }
    }

def test_replicaset_controller_create_replicas():
    podman_lib = PodmanLibMock()
    cluster = OrchestratorCluster(podman_lib)
    cluster.start()
    rs_resource_dict = get_rs_resource_dict()

    cluster.apply_resource(rs_resource_dict, namespace="default")
    time.sleep(2)
    pods = cluster.store.list_by_selector({"app": "health"}, namespace="default")
    assert len(pods) == 3
    cluster.stop()


def test_replicaset_controller_scale_replicas():
    podman_lib = PodmanLibMock()
    cluster = OrchestratorCluster(podman_lib)
    cluster.start()
    rs_resource_dict = get_rs_resource_dict()

    cluster.apply_resource(rs_resource_dict, namespace="default")
    time.sleep(2)
    pods = cluster.store.list_by_selector({"app": "health"}, namespace="default")
    assert len(pods) == 3

    # Scale up to 5 replicas
    rs_resource_dict["spec"]["replicas"] = 5
    cluster.apply_resource(rs_resource_dict, namespace="default")
    time.sleep(2)
    pods = cluster.store.list_by_selector({"app": "health"}, namespace="default")
    assert len(pods) == 5

    # Scale down to 2 replicas
    rs_resource_dict["spec"]["replicas"] = 2
    cluster.apply_resource(rs_resource_dict, namespace="default")
    time.sleep(2)
    pods = cluster.store.list_by_selector({"app": "health"}, namespace="default")
    assert len(pods) == 2

    cluster.stop()


def test_replicaset_controller_scale_down_with_external_pods():
    podman_lib = PodmanLibMock()
    cluster = OrchestratorCluster(podman_lib)
    cluster.start()

    pod1_resource_dict = get_pod_resource_dict(name="pod1", selector_label="health")
    cluster.apply_resource(pod1_resource_dict, namespace="default")

    pod2_resource_dict = get_pod_resource_dict(name="pod2", selector_label="health")
    cluster.apply_resource(pod2_resource_dict, namespace="default")

    pod3_resource_dict = get_pod_resource_dict(name="pod3", selector_label="health")
    cluster.apply_resource(pod3_resource_dict, namespace="default")

    rs_resource_dict = get_rs_resource_dict()
    rs_resource_dict["spec"]["replicas"] = 5
    cluster.apply_resource(rs_resource_dict, namespace="default")
    time.sleep(2)
    pods = cluster.store.list_by_selector({"app": "health"}, namespace="default")
    assert len(pods) == 5

    # Scale down to 2 replicas
    rs_resource_dict["spec"]["replicas"] = 2
    cluster.apply_resource(rs_resource_dict, namespace="default")
    time.sleep(2)
    pods = cluster.store.list_by_selector({"app": "health"}, namespace="default")
    assert len(pods) == 3  # remove only ReplicaSet managed pods

    cluster.stop()


def test_replicaset_controller_pod_deletion():
    podman_lib = PodmanLibMock()
    cluster = OrchestratorCluster(podman_lib)
    cluster.start()
    rs_resource_dict = get_rs_resource_dict()

    cluster.apply_resource(rs_resource_dict, namespace="default")
    time.sleep(2)
    pods = cluster.store.list_by_selector({"app": "health"}, namespace="default")
    assert len(pods) == 3

    # Simulate deletion of a pod
    pod_to_delete = pods[0]
    cluster.delete_resource("Pod", pod_to_delete.name, namespace="default")
    time.sleep(2)

    # Ensure the ReplicaSet controller creates a new pod to maintain desired replicas
    pods = cluster.store.list_by_selector({"app": "health"}, namespace="default")
    assert len(pods) == 3

    cluster.stop()

def test_replicaset_controller_deletion():
    podman_lib = PodmanLibMock()
    cluster = OrchestratorCluster(podman_lib)
    cluster.start()
    rs_resource_dict = get_rs_resource_dict()

    cluster.apply_resource(rs_resource_dict, namespace="default")
    time.sleep(2)
    pods = cluster.store.list_by_selector({"app": "health"}, namespace="default")
    assert len(pods) == 3

    # Delete the ReplicaSet
    cluster.delete_resource("ReplicaSet", "health-replicaset", namespace="default")
    time.sleep(2)

    # Ensure all pods created by the ReplicaSet are deleted
    pods = cluster.store.list_by_selector({"app": "health"}, namespace="default")
    assert len(pods) == 0

    cluster.stop()

def test_replicaset_controller_multiple_replicasets():
    podman_lib = PodmanLibMock()
    cluster = OrchestratorCluster(podman_lib)
    cluster.start()

    rs1_resource_dict = get_rs_resource_dict(name="health_rs", selector_label="health", replicas=3)
    rs2_resource_dict = get_rs_resource_dict(name="not_health_rs", selector_label="not-health", replicas=2)

    cluster.apply_resource(rs1_resource_dict, namespace="default")
    cluster.apply_resource(rs2_resource_dict, namespace="default")
    time.sleep(2)

    pods_rs1 = cluster.store.list_by_selector({"app": "health"}, namespace="default")
    pods_rs2 = cluster.store.list_by_selector({"app": "not-health"}, namespace="default")
    assert len(pods_rs1) == 3
    assert len(pods_rs2) == 2

    # check self-healing for both ReplicaSets
    cluster.delete_resource("Pod", pods_rs1[0].name, namespace="default")
    cluster.delete_resource("Pod", pods_rs2[0].name, namespace="default")
    time.sleep(2)

    pods_rs1 = cluster.store.list_by_selector({"app": "health"}, namespace="default")
    pods_rs2 = cluster.store.list_by_selector({"app": "not-health"}, namespace="default")
    assert len(pods_rs1) == 3
    assert len(pods_rs2) == 2

    cluster.stop()


def test_replicaset_existing_pods():
    podman_lib = PodmanLibMock()
    cluster = OrchestratorCluster(podman_lib)
    cluster.start()

    # Create a pod that match the future ReplicaSet selector and template
    pod1_resource_dict = get_pod_resource_dict(name="pod1", selector_label="health")
    cluster.apply_resource(pod1_resource_dict, namespace="default")

    rs_resource_dict = get_rs_resource_dict(selector_label="health", replicas=3)
    cluster.apply_resource(rs_resource_dict, namespace="default")
    time.sleep(2)

    pods = cluster.store.list_by_selector({"app": "health"}, namespace="default")
    assert len(pods) == 3  # 1 existing + 2 new

    # create a pod that does *not* match the template but does match the selector
    pod2_resource_dict = get_pod_resource_dict(name="pod2", selector_label="health", image="health-check")
    cluster.apply_resource(pod2_resource_dict, namespace="default")
    time.sleep(2)
    pods = cluster.store.list_by_selector({"app": "health"}, namespace="default")
    assert len(pods) == 4  # should not affect ReplicaSet pods

    # create a pod that does *not* match the selector but does match the template
    pod3_resource_dict = get_pod_resource_dict(name="pod3", selector_label="not-health")
    cluster.apply_resource(pod3_resource_dict, namespace="default")
    time.sleep(2)
    pods = cluster.store.list_by_selector({"app": "health"}, namespace="default")
    assert len(pods) == 4  # should not affect ReplicaSet pods

    cluster.stop()