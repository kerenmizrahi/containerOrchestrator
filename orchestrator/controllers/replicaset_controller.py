from typing import Dict, List

from orchestrator.controllers import Controller
from orchestrator.podman_lib import PodmanLib
from orchestrator.resource_store import ResourceStore
from orchestrator.resources import ReplicaSetResource, PodResource


class ReplicaSetController(Controller):
    """Controller for ReplicaSet resources"""

    def __init__(self, store: 'ResourceStore', podman_lib: 'PodmanLib'):
        super().__init__(store)
        self.podman_lib = podman_lib

    def _all_generate_pods(self):
        return {pod.key: pod for pod in self.store.list("Pod") if
                (isinstance(pod, PodResource) and pod.is_replica_instance)}

    def _generate_replicas(self, replicaset: "ReplicaSetResource", count: int):
        for i in range(count):
            pod_name = self.podman_lib.generate_unique_podman_name(replicaset.template_name)
            new_pod = PodResource(pod_name,
                                  spec=replicaset.template_spec,
                                  metadata=replicaset.selector.copy(),
                                  namespace=replicaset.namespace)
            new_pod.is_replica_instance = True
            new_pod.hostname = replicaset.template_name

            self.store.create_or_update(new_pod)
            print(f"Created pod {pod_name} for ReplicaSet {replicaset.name}")

    def _delete_pods(self, pods_to_remove: Dict[str, PodResource]):
        """
        Delete the given pods from the store
        :param pods_to_remove: Dict of PodResource objects to remove
        """
        for pod_key, pod in pods_to_remove.items():
            self.store.delete("Pod", pod.name, pod.namespace)
            print(f"Deleted orphaned pod {pod.name}")

    def _get_replicaset_pods(self, replicaset: "ReplicaSetResource"):
        """Get all pods belonging to a given ReplicaSet"""
        current_pods = self.store.list_by_selector(replicaset.selector, replicaset.namespace)
        fitting_pods = [pod for pod in current_pods
                        if pod.metadata == replicaset.template_metadata
                        and pod.spec == replicaset.template_spec]

        return fitting_pods

    def _remove_from_dict(self, dict_obj, items: list):
        for item in items:
            if item.key in dict_obj:
                del dict_obj[item.key]
        return dict_obj

    def _add_to_dict(self, dict_obj: Dict, lst: List[PodResource]) -> Dict:
        """Merge two dictionaries"""
        for item in lst:
            dict_obj[item.key] = item
        return dict_obj

    def reconcile(self):
        """Ensure the desired number of Pod replicas are running"""
        # Get desired ReplicaSets
        desired_replica_sets = {rs.key: rs for rs in self.store.list("ReplicaSet")}
        pods_to_remove = self._all_generate_pods()

        for rs_key, replicaset in desired_replica_sets.items():
            assert isinstance(replicaset, ReplicaSetResource)

            fitting_pods = self._get_replicaset_pods(replicaset)
            pods_to_remove = self._remove_from_dict(pods_to_remove, fitting_pods)
            desired_count = int(replicaset.replicas)
            current_count = len(fitting_pods)

            if current_count < desired_count:
                self._generate_replicas(replicaset, desired_count - current_count)
            elif current_count > desired_count:
                replica_instances = [pod for pod in fitting_pods if pod.is_replica_instance]
                pods_to_remove_count = current_count - desired_count
                if pods_to_remove_count > len(replica_instances):
                    pods_to_remove = self._add_to_dict(pods_to_remove, replica_instances)
                else:
                    pods_to_remove = self._add_to_dict(pods_to_remove, replica_instances[:pods_to_remove_count])

        self._delete_pods(pods_to_remove)
