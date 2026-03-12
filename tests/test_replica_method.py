


def test_replica_name():
    from orchestrator.resources import ReplicaSetResource

    replica_set = ReplicaSetResource(
        name="test-replicaset",
        spec={
            "replicas": 3,
            "selector": {"app": "test-app"},
            "template": {
                "metadata": {"app": "test-app"},
                "spec": {
                    "containers": [{
                        "name": "test-container",
                        "image": "test-image:latest"
                    }]
                }
            }
        }
    )

    assert replica_set.template_first_container.get("name") == "test-container"
    assert replica_set.template_name == "test-container"