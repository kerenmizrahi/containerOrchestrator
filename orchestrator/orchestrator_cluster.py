from typing import Dict, Any, Optional, List
import yaml

from orchestrator.controllers.replicaset_controller import ReplicaSetController
from orchestrator.podman_lib import PodmanLib
from orchestrator.resource_store import ResourceStore
from orchestrator.controllers.pod_controller import PodController
from orchestrator.controllers.service_controller import ServiceController
from orchestrator.resources import Resource, PodResource, ServiceResource, ReplicaSetResource


class OrchestratorCluster:
    """Main cluster orchestrator"""

    def __init__(self, podman_lib=None):
        self.podman_lib = podman_lib
        if not podman_lib:
            self.podman_lib = PodmanLib()

        self.store = ResourceStore()
        self.pod_controller = None
        self.service_controller = None
        self.replica_set_controller = None
        self._started = False

    def start(self):
        """Start the cluster"""
        if self._started:
            return

        # Initialize controllers
        self.pod_controller = PodController(self.store, self.podman_lib)
        self.service_controller = ServiceController(self.store, self.podman_lib)
        self.replica_set_controller = ReplicaSetController(self.store, self.podman_lib)

        # Start controllers
        self.pod_controller.start()
        self.service_controller.start()
        self.replica_set_controller.start()

        self._started = True
        print("Orchestrator cluster started")

    def stop(self):
        """Stop the cluster"""
        if self.pod_controller:
            self.pod_controller.stop()
        if self.service_controller:
            self.service_controller.stop()
        if self.replica_set_controller:
            self.replica_set_controller.stop()
        self._started = False
        print("Orchestrator cluster stopped")

    def apply_resource(
        self, resource_dict: Dict[str, Any], namespace: str = "default"
    ) -> Resource:
        """Apply a resource from a dict (Kubernetes-style)"""
        kind = resource_dict.get("kind")
        metadata = resource_dict.get("metadata", {})
        name = metadata.get("name")
        ns = metadata.get("namespace", namespace)
        spec = resource_dict.get("spec", {})

        # Extract labels from metadata - removes keys of name and namespace
        clean_metadata = {
            k: v for k, v in metadata.items() if k not in ("name", "namespace")
        }

        if not kind or not name or not spec:
            raise ValueError(f"Invalid resource: missing kind or name: {resource_dict}")

        if not self.is_spec_valid(kind, spec):
            raise ValueError(f"Invalid resource spec for resource: {kind}, {name}")

        # Create resource object
        if kind == "Pod":
            resource = PodResource(name, spec, metadata=clean_metadata, namespace=ns)
        elif kind == "Service":
            resource = ServiceResource(name, spec, clean_metadata, ns)
        elif kind == "ReplicaSet":
            resource = ReplicaSetResource(name, spec, metadata=clean_metadata, namespace=ns)
        else:
            raise ValueError(f"Unknown resource kind: {kind}")

        print(f"creating/updating resource: {resource}")
        # Create or update
        return self.store.create_or_update(resource)

    def apply_yaml(self, yaml_content: str, namespace: str = "default"):
        """Apply YAML resource definitions"""
        docs = yaml.safe_load_all(yaml_content)

        for doc in docs:
            if not doc:
                continue
            try:
                resource = self.apply_resource(doc, namespace)
                print(f"Applied {resource.kind}: {resource.namespace}/{resource.name}")
            except Exception as e:
                print(f"Error applying resource: {e}")

    def delete_resource(self, kind: str, name: str, namespace: str = "default"):
        """Delete a resource"""
        if self.store.delete(kind, name, namespace):
            print(f"Deleted {kind}: {namespace}/{name}")
        else:
            print(f"{kind} {namespace}/{name} not found")

    def get_resource(
        self, kind: str, name: str, namespace: str = "default"
    ) -> Optional[Resource]:
        """Get a resource"""
        return self.store.get(kind, name, namespace)

    def list_resources(self, kind: str, namespace: str = None) -> List[Resource]:
        """List resources"""
        return self.store.list(kind, namespace)

    def is_spec_valid(self, kind: str, spec: Dict[str, Any]) -> bool:
        """Validate a resource spec based on its kind"""
        if kind == "Pod":
            return self.is_pod_spec_valid(spec)
        elif kind == "Service":
            return self.is_service_spec_valid(spec)
        elif kind == "ReplicaSet":
            return self.is_replicaset_spec_valid(spec)
        else:
            raise ValueError(f"Invalid resource spec for resource: {kind}")

    def is_pod_spec_valid(self, spec: Dict[str, Any]) -> bool:
        """Validate a resource spec"""
        containers = spec["containers"] if "containers" in spec else []
        if not containers or not isinstance(containers, list):
            return False
        for container in containers:
            if ("name" not in container) or ("image" not in container):
                return False
        return True

    def is_service_spec_valid(self, spec: Dict[str, Any]) -> bool:
        """Validate a service spec"""
        if "selector" not in spec or not isinstance(spec["selector"], dict):
            return False
        ports = spec["ports"] if "ports" in spec else []
        if not ports or not isinstance(ports, list):
            return False
        for port in ports:
            if ("port" not in port) or ("targetPort" not in port):
                return False
        return True

    def is_replicaset_spec_valid(self, spec: Dict[str, Any]) -> bool:
        """Validate a replicaset spec"""
        if "replicas" not in spec or not isinstance(spec["replicas"], int) or spec["replicas"] < 0:
            return False
        if "selector" not in spec or not isinstance(spec["selector"], dict):
            return False
        if "template" not in spec or not isinstance(spec["template"], dict):
            return False
        template = spec["template"]
        if "metadata" not in template or not isinstance(template["metadata"], dict):
            return False
        if "spec" not in template or not isinstance(template["spec"], dict):
            return False
        containers = template["spec"].get("containers", [])
        if not containers or not isinstance(containers, list):
            return False
        for container in containers:
            if ("name" not in container) or ("image" not in container):
                return False
        return True
