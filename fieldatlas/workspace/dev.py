"""Start and supervise the two loopback services."""
import os
import signal
import subprocess
import sys
import time


def main():
    children = []
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        for cmd in [
            [
                sys.executable,
                "-m",
                "uvicorn",
                "fieldatlas.workspace.api:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
            ],
            ["npm", "--prefix", "web", "run", "dev"],
        ]:
            children.append(subprocess.Popen(cmd, start_new_session=True))
        while all(c.poll() is None for c in children):
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        for child in children:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)


if __name__ == "__main__":
    main()
