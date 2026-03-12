from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
import uuid

@dataclass
class Resource:
    """Base resource class"""

    api_version: str
    kind: str
    name: str
    namespace: str
    spec: Dict[str, Any]
    metadata: Dict[str, Any] = field(default_factory=dict)
    status: Dict[str, Any] = field(default_factory=dict)
    update_token: Optional[str] = field(default_factory=lambda: str(uuid.uuid4())[:8])

    def to_dict(self) -> Dict[str, Any]:
        """Convert resource to Kubernetes-style dict"""
        return {
            "apiVersion": self.api_version,
            "kind": self.kind,
            "metadata": {
                "name": self.name,
                "namespace": self.namespace,
                **self.metadata,
            },
            "spec": self.spec,
            "status": self.status,
        }

    @property
    def key(self) -> str:
        raise NotImplementedError


@dataclass
class PodResource(Resource):
    """Pod resource definition"""
    hostname: str = ""
    is_replica_instance: bool = False

    def __init__(
        self,
        name: str,
        spec: Dict[str, Any],
        hostname: str = "",
        metadata: Dict[str, Any] = None,
        namespace: str = "default",
    ):
        super().__init__(
            api_version="v1",
            kind="Pod",
            name=name,
            namespace=namespace,
            spec=spec,
            metadata=metadata or {}
        )
        self.hostname = hostname
        if not self.hostname:
            self.hostname = name

    @property
    def key(self) -> str:
        return f"{self.namespace}_{self.name}"

    @property
    def containers(self) -> List[Dict[str, Any]]:
        return self.spec.get("containers", [])

    @property
    def first_container(self) -> Optional[Dict[str, Any]]:
        containers = self.containers
        return containers[0] if containers else None

    @property
    def image(self) -> Optional[str]:
        container = self.first_container
        return container.get("image") if container else None

    @property
    def env(self) -> Dict[str, Any]:
        container = self.first_container
        if container:
            env = container.get("env", {})
            # Handle both dict format and list format
            if isinstance(env, list):
                return {
                    item["name"]: item["value"]
                    for item in env
                    if "name" in item and "value" in item
                }
            return env
        return {}

    @property
    def labels(self) -> Dict[str, str]:
        return self.metadata


@dataclass
class ServiceResource(Resource):
    """Service resource definition"""
    target_hostnames: List[str] = field(default_factory=list)

    def __init__(
        self,
        name: str,
        spec: Dict[str, Any],
        metadata: Dict[str, Any] = None,
        namespace: str = "default",
    ):
        super().__init__(
            api_version="v1",
            kind="Service",
            name=name,
            namespace=namespace,
            spec=spec,
            metadata=metadata or {},
        )
        self.target_hostnames = []

    @property
    def selector(self) -> Dict[str, str]:
        return self.spec.get("selector", {})

    @property
    def ports(self) -> dict[Any, Any]:
        return {port_config["port"]: port_config["targetPort"]
                for port_config in self.spec.get("ports", [])}

    @property
    def service_type(self) -> str:
        return self.spec.get("type", "ClusterIP")

    @property
    def key(self) -> str:
        return f"{self.namespace}_service_{self.name}"


@dataclass
class ReplicaSetResource(Resource):
    """ReplicaSet resource definition"""

    def __init__(
        self,
        name: str,
        spec: Dict[str, Any],
        metadata: Dict[str, Any] = None,
        namespace: str = "default",
    ):
        super().__init__(
            api_version="v1",
            kind="ReplicaSet",
            name=name,
            namespace=namespace,
            spec=spec,
            metadata=metadata or {},
        )

    @property
    def key(self) -> str:
        return f"{self.namespace}_replica_set_{self.name}"

    @property
    def selector(self) -> Dict[str, str]:
        return self.spec.get("selector", {})

    @property
    def template(self) -> Dict[str, Any]:
        return self.spec.get("template", {})

    @property
    def replicas(self) -> str:
        return self.spec.get("replicas", 0)

    @property
    def template_spec(self) -> Dict[str, Any]:
        return self.template.get("spec", {})

    @property
    def template_metadata(self) -> Dict[str, Any]:
        return self.template.get("metadata", {})

    @property
    def template_first_container(self) -> Optional[Dict[str, Any]]:
        containers = self.template_spec.get("containers", [])
        return containers[0] if containers else {}

    @property
    def template_name(self) -> str:
        return self.template_first_container.get("name", "")

