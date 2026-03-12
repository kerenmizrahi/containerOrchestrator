import uuid

from orchestrator import PodResource


class PodmanLibMock:
    def __init__(self):
        self.random_names = []
        self.pods = {}  # name -> update_token
        self.services = {} # name -> (target_hostnames, update_token)
        self.create_podman_service_counter = 0
        self.create_podman_container_from_pod_counter = 0
        self.create_podman_container_counter = 0
        self.delete_podman_container_counter = 0
        self.check_podman_container_exists_counter = 0
        self.list_podman_containers_names_and_tokens_counter = 0




    def add_name_to_list(self, name):
        self.random_names.append(name)

    def generate_unique_podman_name(self, base_name=""):
        if self.random_names:
            unique_suffix = self.random_names.pop(0)
        else:
            unique_suffix = str(uuid.uuid4())[:8]
        return f"{base_name}_{unique_suffix}"

    def create_podman_service_from_service(self, service):
        self.create_podman_service(name=service.key,
                                   hostname=service.name,
                                   update_token=service.update_token,
                                   network=service.namespace,
                                   ports=service.ports,
                                   target_hostnames=service.target_hostnames)

    def create_podman_service(self, name, hostname, update_token, network, ports, target_hostnames):
        self.create_podman_service_counter += 1
        print("Creating podman service:", name, "with target hostnames:", target_hostnames,
              "and token:", update_token)
        self.services[name] = (target_hostnames, update_token)

    def create_podman_container_from_pod(self, pod: PodResource):
        self.create_podman_container_from_pod_counter += 1
        self.create_podman_container(image=pod.image, name=pod.key, network=pod.namespace, hostname=pod.hostname,
                                     update_token=pod.update_token, env=pod.env)

    def create_podman_container(self, image, name, network, hostname=None, update_token=None, ports=None, env=None):
        self.create_podman_container_counter += 1
        print("Creating podman container:", name, "with token:", update_token)
        self.pods[name] = update_token

    def delete_podman_container(self, name):
        self.delete_podman_container_counter += 1
        print("Deleting podman container:", name)
        if name in self.pods:
            del self.pods[name]

    def check_podman_container_exists(self, identifier):
        self.check_podman_container_exists_counter += 1
        print("Checking podman container exists:", identifier)
        return identifier in self.pods or identifier in self.services

    def list_podman_containers_names_and_tokens(self, all=False):
        self.list_podman_containers_names_and_tokens_counter += 1
        items = {}
        for key, updateToken in self.pods.items():
            items[key] = updateToken
        for key, (target_hostnames, updateToken) in self.services.items():
            items[key] = updateToken

        print("Listing podman containers:", items)
        return items
