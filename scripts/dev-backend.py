"""Run the development health service until Enter, using an in-memory session."""

import json
import secrets
import subprocess
import sys
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener


def main():
    backend = Path(__file__).resolve().parents[1] / "backend"
    token = secrets.token_hex(32)
    with subprocess.Popen([sys.executable, "-B", "-m", "app.service"], cwd=backend,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
        try:
            child.stdin.write(json.dumps({"token": token}) + "\n")
            child.stdin.flush()
            port = int(child.stdout.readline())
            request = Request(f"http://127.0.0.1:{port}/health", headers={"Authorization": f"Bearer {token}"})
            with build_opener(ProxyHandler({})).open(request, timeout=5) as response:
                print(f"Loopback port {port}: {response.read().decode()}")
            input("Press Enter to stop. ")
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()


if __name__ == "__main__":
    main()
