import pathlib
import shlex
import subprocess
import uuid

from typing import Dict, List

from orchestrator.resources import PodResource, ServiceResource

NETWORK_PREFIX = "net_"

_original_run = subprocess.run
def verbose_run(command, **kwargs):
    cmd_str = shlex.join(command) if isinstance(command, list) else command
    print(f"[DEBUG] Running CMD: {cmd_str}")
    result = _original_run(command, **kwargs)
    text = f"[DEBUG] RETURN {result.returncode} from running {cmd_str} OUTPUT:\n"
    if result.stdout:
        trimmed_output = "\n".join(result.stdout.splitlines()[:6])[:200]
        text += trimmed_output + "\n"
    if result.stderr:
        text += result.stderr + '\n'
    print(text)
    return result
subprocess.run = verbose_run


class PodmanLib:

    def __init__(self):
        pass

    def generate_unique_podman_name(self, base_name=""):
        """
        Generate a unique Podman container name based on the base_name.

        :param base_name: The base name for the container.
        :return: A unique container name.
        """
        unique_suffix = str(uuid.uuid4())[:8]
        return f"{base_name}_{unique_suffix}"

    def create_podman_container_from_pod(self, pod: PodResource):
        self.create_podman_container(image=pod.image,
                                     name=pod.key,
                                     network=NETWORK_PREFIX + pod.namespace,
                                     hostname=pod.hostname,
                                     update_token=pod.update_token,
                                     env=pod.env)

    def create_podman_container(self, image, name, network, hostname=None, update_token=None, ports=None, env=None):
        """
        Create and run a Podman container with the specified parameters.

        :param image: The container image to use.
        :param name: The name of the container.
        :param hostname: The hostname to set inside the container.
        :param update_token: A token to label the container for updates.
        :param network: The Podman network to connect the container to.
        :param ports: A dictionary mapping host ports to container ports. (key: host_port, value: container_port)
        :param env: A dictionary of environment variables to set in the container.
        :return: The ID of the created container.
        """
        self._assure_network_exists(network_name=network)

        cmd = ['podman', 'run', '--rm', '-d']
        cmd.extend(['--name', name])
        cmd.extend(['--network', network])
        cmd.extend(['--network-alias', hostname])
        if hostname:
            cmd.extend(['--hostname', hostname])
        if update_token:
            cmd.extend(["--label", f"update_token={update_token}"])

        if ports:
            for host_port, container_port in ports.items():
                cmd.extend(['-p', f'{host_port}:{container_port}'])

        if env:
            for key, value in env.items():
                cmd.extend(['-e', f'{key}={value}'])

        cmd.append(image)
        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode != 0:
            print(f"Error creating container: {result.stderr}")

        return result.stdout.strip()

    def create_podman_service_from_service(self, service: ServiceResource):
        self.create_podman_service(name=service.key,
                                   hostname=service.name,
                                   update_token=service.update_token,
                                   network=NETWORK_PREFIX + service.namespace,
                                   service_to_pod_ports=service.ports,
                                   target_hostnames=service.target_hostnames)

    def create_podman_service(self, name, hostname, update_token, network, service_to_pod_ports, target_hostnames):
        """
        Create a Podman container running NGINX configured as a TCP load balancer for the given target hostnames.
        :param name: The name of the service container.
        :param hostname: The hostname to set inside the service container.
        :param update_token: A token to label the service container for updates.
        :param network: The Podman network to connect the service container to.
        :param service_to_pod_ports: A dictionary mapping service ports to pod target ports.
        :param target_hostnames: A list of target pod hostnames to load balance across.
        """

        self._write_nginx_config_to_file(service_to_pod_ports, target_hostnames)
        self.create_podman_container(
            image="docker.io/library/nginx:latest",
            name=name,
            hostname=hostname,
            update_token=update_token,
            network=network,
            ports={service_port: service_port for service_port in service_to_pod_ports.keys()},
        )
        self._copy_config_to_container(name)
        pathlib.Path("./nginx.conf").unlink()
        self._reload_nginx_config(name)

    def reload_podman_service(self, name):
        cmd = ['podman', 'exec', name, 'nginx', '-s', 'reload']
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"Error reloading service config: {result.stderr}")


    def _copy_config_to_container(self, container_name):
        cmd = ['podman', 'cp', './nginx.conf', f'{container_name}:/etc/nginx/nginx.conf']
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"Error copying config to container: {result.stderr}")

    def _reload_nginx_config(self, name):
        print(f"[{name}] reloading new config inside the container")

        shell_command = "until nginx -s reload; do sleep 1; done"
        cmd = [
            'podman', 'exec', '-d', name,
            '/bin/sh', '-c', shell_command
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"Error reloading Nginx config: {result.stderr}")
            return

    def _write_nginx_config_to_file(self, ports: Dict[str, str], target_hostnames: List[str]):
        config_content = self._create_nginx_config_file(ports, target_hostnames)
        with open("./nginx.conf", 'w') as f:
            f.write(config_content)

    def _create_nginx_config_file(self, ports: Dict[str, str], target_hostnames: List[str]) -> str:
        """
        Create an NGINX configuration file content for the given service.
        """

        global_settings = "user nginx;\nworker_processes auto;\nevents {\n\tworker_connections 512;\n}\n"

        stream = "stream {\n"
        for src_port, dst_port in ports.items():
            pool_name = str(uuid.uuid4())[:8]

            upstream = f"upstream {pool_name} {{\n"
            for hostname in set(target_hostnames):
                upstream += f"    server {hostname}:{dst_port};\n"
            upstream += "}\n"

            server = (f"server {{\n"
                      f"    listen {src_port};\n"
                      f"    proxy_pass {pool_name};\n"
                      f"}}\n")

            stream += upstream
            stream += server
        stream += '}\n'

        return global_settings + stream

    def delete_podman_container(self, name):
        """
        Stop and delete a running Podman container.

        :param name: The name of the container to stop.
        """

        cmd = ['podman', 'rm', '-f', name]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0 and "no container with name or id" not in result.stderr.lower():
            print(f"Error stopping container: {result.stderr}")

    def check_podman_container_exists(self, identifier):
        """
        Check if a Podman container with the given identifier exists.

        :param identifier: The name or the id of the container.
        :return: True if the container exists, False otherwise.
        """

        cmd = ['podman', 'inspect', identifier,"--format", '{{.Name}}']
        result = subprocess.run(cmd, capture_output=True, text=True)
        return result.returncode == 0

    def list_podman_containers_names_and_tokens(self, all=False) -> Dict[str, str]:
        """
        List all running Podman containers.

        :param all: If True, include all containers (running and stopped).
        :return: A list of container names.
        """

        cmd = ['podman', 'ps', '--format', '{{.Names}}|{{index .Labels "update_token"}}']
        if all:
            cmd.append('--all')

        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"Error listing containers: {result.stderr}")

        return {entry.split('|')[0]: entry.split('|')[1] for entry in result.stdout.strip().split('\n') if entry}

    def list_installed_images(self) -> List[str]:
        """
        List all installed Podman images.

        :return: A dictionary of image names and their IDs.
        """

        cmd = ['podman', 'images', '--format', '{{.Repository}}']
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"Error listing images: {result.stderr}")

        return [entry.split('/')[-1] for entry in result.stdout.strip().split('\n')]

    def build_image(self, dockerfile_path: str, image_name: str):
        """
        Build a Podman image from a Dockerfile.

        :param dockerfile_path: The path to the Dockerfile.
        :param image_name: The name to tag the built image with.
        """

        cmd = ['podman', 'build', '-f', dockerfile_path, '-t', image_name, str(pathlib.Path(dockerfile_path).parent)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"Error building image: {result.stderr}")

    def clear_all_containers(self):
        """
        Stop and remove all Podman containers.
        """

        cmd = ['podman', 'rm', '-f', '-a']
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"Error clearing containers: {result.stderr}")

    def _assure_network_exists(self, network_name):
        """
        Ensure that a Podman inner network exists, creating it if necessary.
        """

        # Check if the network already exists
        cmd_check = ['podman', 'network', 'inspect', network_name, "--format", '{{.Name}}']
        result_check = subprocess.run(cmd_check, capture_output=True, text=True)
        if result_check.returncode == 0:
            return

        # Network does not exist, create it
        cmd_create = ['podman', 'network', 'create', network_name]
        result_create = subprocess.run(cmd_create, capture_output=True, text=True)

        if result_create.returncode != 0:
            print(f"Error creating network: {result_create.stderr}")
