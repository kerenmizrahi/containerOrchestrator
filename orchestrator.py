"""
Kubernetes-like orchestration system for Python threads.

This implements:
- Resource types: Pod, Service (strict subset of Kubernetes API)
- Controllers for each resource type
- In-memory resource tree
- Inter-container communication via queues
- FastAPI REST API compatible with kubectl-style requests
"""

import argparse
import uvicorn
from orchestrator.web_api import app


def main():
    """Run the orchestrator server"""

    parser = argparse.ArgumentParser(description="Orchestrator API Server")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind to")
    parser.add_argument("--port", type=int, default=3000, help="Port to bind to")
    args = parser.parse_args()

    print(f"Starting Orchestrator API on {args.host}:{args.port}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
