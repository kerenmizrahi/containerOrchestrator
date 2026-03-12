from orchestrator.resources import PodResource, ServiceResource
from orchestrator.controllers.controller import Controller
from orchestrator.podman_lib import PodmanLib
from orchestrator.resource_store import ResourceStore
from typing import Dict


class PodController(Controller):
    """Controller for Pod resources"""

    def __init__(self, store: ResourceStore, podman_lib: PodmanLib):
        super().__init__(store)
        self.podman_lib = podman_lib

    def _remove_extra_containers(self, desired_pods: Dict[str, PodResource], desired_services: Dict[str, str]):
        """
        Remove containers that shouldn't exist anymore
        :param desired_pods: Dict of desired PodResource objects
        :param desired_services: Dict of desired ServiceResource update tokens
        """

        existing_containers = self.podman_lib.list_podman_containers_names_and_tokens(all=True).items()
        for key, update_token in existing_containers:
            is_service = key in desired_services and update_token == desired_services[key]
            is_pod = key in desired_pods and update_token == desired_pods[key].update_token
            if not is_service and not is_pod:
                print(f"Stopping pod: {key}")
                self.podman_lib.delete_podman_container(key)

    def _create_missing_containers(self, desired_pods):
        """
        Create containers that are missing
        :param desired_pods: Dict of desired PodResource objects
        """

        for key, pod in desired_pods.items():
            existing_containers = self.podman_lib.list_podman_containers_names_and_tokens(all=True)
            if key in existing_containers and pod.update_token == existing_containers[key]:
                continue

            print(f"Starting pod: {key},{pod.update_token}, not found among existing containers {existing_containers}")
            self.podman_lib.create_podman_container_from_pod(pod)
            for service in self.store.list("Service"):
                assert isinstance(service, ServiceResource)
                if pod.hostname in service.target_hostnames:
                    print(f"Reloading service {service.key} due to pod {pod.key} start")
                    self.podman_lib.reload_podman_service(service.key)
            pod.status = {"phase": "Running"}

    def reconcile(self):
        """Ensure containers match their Pod definitions"""
        # Get desired pods
        desired_pods = {pod.key: pod for pod in self.store.list("Pod") if isinstance(pod, PodResource)}
        desired_services_keys = {service.key: service.update_token for service in self.store.list("Service")}

        self._remove_extra_containers(desired_pods, desired_services_keys)
        self._create_missing_containers(desired_pods)

