from typing import List, Tuple

from orchestrator.podman_lib import PodmanLib
from orchestrator.controllers.controller import Controller
from orchestrator.resource_store import ResourceStore
from orchestrator.controllers.pod_controller import PodController
from orchestrator.resources import ServiceResource


class ServiceController(Controller):
    """Controller for Service resources - mainly for validation"""

    def __init__(self, store: ResourceStore, podman_lib: PodmanLib):
        super().__init__(store)
        self.podman_lib = podman_lib

    def reconcile(self):
        """Validate service selectors"""
        for service in self.store.list("Service"):
            assert isinstance(service, ServiceResource)
            pods = self.store.list_by_selector(service.selector, service.namespace)
            current_target_hostnames = [pod.hostname for pod in pods]

            if (service.target_hostnames == current_target_hostnames and
                    self.podman_lib.check_podman_container_exists(service.key)):
                continue

            print(f"Reconciling service {service.key}, updating target hostnames to "
                  f"{current_target_hostnames} from {service.target_hostnames}")
            service.target_hostnames = current_target_hostnames
            self.store.update(service)

            self.podman_lib.delete_podman_container(service.key)
            self.podman_lib.create_podman_service_from_service(service)
