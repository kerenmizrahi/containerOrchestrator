import time
import requests
import pytest
from tests.utils import wait_for_task, assure_image_exist, connection_task, assert_load_balancer_result
from orchestrator.podman_lib import PodmanLib
import subprocess


@pytest.fixture(scope="function", autouse=True)
def env_check():
    podman_lib = PodmanLib()

    assure_image_exist(podman_lib, "health-content")

    podman_lib.clear_all_containers()
    wait_for_task(lambda: len(podman_lib.list_podman_containers_names_and_tokens()) == 0, 60)


def test_podman_list_create_delete():
    """
    assumes that no container is running at the start of the test
    assumes a custom health image is available locally which runs indefinitely
    """
    podman_lib = PodmanLib()

    podman_lib.create_podman_container(image="health-content", name="name1", update_token="token1", hostname="name1",
                                       network="net_default")

    wait_for_task(lambda: len(podman_lib.list_podman_containers_names_and_tokens()) == 1)

    assert podman_lib.check_podman_container_exists("name1")
    assert "name1" in podman_lib.list_podman_containers_names_and_tokens()
    assert podman_lib.list_podman_containers_names_and_tokens()["name1"] == "token1"

    podman_lib.delete_podman_container("name1")
    wait_for_task(lambda: len(podman_lib.list_podman_containers_names_and_tokens()) == 0)
    assert not podman_lib.check_podman_container_exists("name1")
    assert "name1" not in podman_lib.list_podman_containers_names_and_tokens()


def test_podman_service():
    podman_lib = PodmanLib()

    podman_lib.create_podman_container(image="health-content", name="name1", update_token="token1", hostname="name",
                                       network="net_default", env={"CONTENT": "instance1"})
    podman_lib.create_podman_container(image="health-content", name="name2", update_token="token1", hostname="name",
                                       network="net_default", env={"CONTENT": "instance2"})
    podman_lib.create_podman_container(image="health-content", name="name3", update_token="token1", hostname="name3",
                                       network="net_default", env={"CONTENT": "instance3"})

    podman_lib.create_podman_service(name="service1", hostname="service1", update_token="servicetoken",
                                     network="net_default", service_to_pod_ports={2000: 5000},
                                     target_hostnames=["name", "name3"])

    wait_for_task(lambda: len(podman_lib.list_podman_containers_names_and_tokens()) == 4, timeout=60)

    assert podman_lib.check_podman_container_exists("name1")
    assert podman_lib.check_podman_container_exists("name2")
    assert podman_lib.check_podman_container_exists("name3")
    assert podman_lib.check_podman_container_exists("service1")

    wait_for_task(connection_task("http://localhost:2000"), timeout=60)
    # check that service1 routes to name1 and name2 and name 3 on port 2000

    assert_load_balancer_result(["instance1", "instance2", "instance3"])

    # cleanup
    podman_lib.delete_podman_container("service1")
    podman_lib.delete_podman_container("name1")
    podman_lib.delete_podman_container("name2")
    podman_lib.delete_podman_container("name3")

    wait_for_task(lambda: not podman_lib.list_podman_containers_names_and_tokens())
