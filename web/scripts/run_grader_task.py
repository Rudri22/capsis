"""Start a fresh synthetic review and verify the grader's saved browser action."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen

WEB = Path(__file__).resolve().parents[1]


def wait_for_server(server):
    deadline = monotonic() + 30
    while server.poll() is None and monotonic() < deadline:
        try:
            with urlopen("http://127.0.0.1:8132/login/", timeout=1):
                return
        except (OSError, URLError):
            sleep(0.25)
    raise SystemExit("The synthetic reviewer server did not start.")


def main():
    with TemporaryDirectory(prefix="capsis-grader-") as folder:
        fixture = Path(folder) / "review"
        subprocess.run(
            [sys.executable, str(WEB / "scripts/prepare_review_task.py"), "--output", str(fixture)],
            check=True,
        )
        manage = [sys.executable, str(fixture / "manage.py")]
        login = json.loads((fixture / "login.json").read_bytes())
        with subprocess.Popen([*manage, "runserver", "0.0.0.0:8132", "--noreload"]) as server:
            try:
                wait_for_server(server)
                print("Open http://127.0.0.1:8132/workflow/requests/?term=1")
                print(f"Synthetic login: {login['username']} / {login['password']}")
                print("Generate decisions, open EECE 490, and Review the request.")
                print("Preview section 2 (99002), then Agree to section 1 (99001) and reload.")
                input("Press Enter after completing the action in your browser. ")
                subprocess.run(
                    [*manage, "shell", "-c",
                     f"exec(open({str(WEB / 'scripts/verify_review_task.py')!r}).read())"],
                    check=True,
                )
            finally:
                server.terminate()


if __name__ == "__main__":
    main()
