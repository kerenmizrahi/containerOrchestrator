import pytest
from tests.podman_lib_mock import PodmanLibMock
from orchestrator import OrchestratorCluster, cluster
from tests.utils import get_pod_data, get_service_data, get_replica_pod_data


def test_wrong_pod_create_data():
    cluster = OrchestratorCluster(podman_lib=PodmanLibMock())
    cluster.start()

    pod_data = get_pod_data("pod_wrong_spec")
    pod_data["spec"] = {}  # Invalid spec

    with pytest.raises(ValueError):
        cluster.apply_resource(pod_data, namespace="default")
    cluster.stop()


def test_wrong_service_create_data():
    cluster = OrchestratorCluster(podman_lib=PodmanLibMock())
    cluster.start()

    service_data = get_service_data()
    service_data["spec"]["selector"] = "invalid_selector"

    with pytest.raises(ValueError):
        cluster.apply_resource(service_data, namespace="default")
    cluster.stop()


def test_wrong_replicaset_create_data():
    cluster = OrchestratorCluster(podman_lib=PodmanLibMock())
    cluster.start()

    rs_data = get_replica_pod_data("rs_wrong_spec", container_name="name",
                                   replica_count=1, selector="invalid_selector")

    with pytest.raises(ValueError):
        cluster.apply_resource(rs_data, namespace="default")

    cluster.stop()





