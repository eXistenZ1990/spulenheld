import os
import secrets
from pathlib import Path


def ensure_key():
    if os.environ.get("SECRET_KEY"):
        return
    path = Path("/data/.secret")
    if not path.exists():
        with path.open("x") as f:
            os.chmod(path, 0o600)
            f.write(secrets.token_urlsafe(48))
    os.environ["SECRET_KEY"] = path.read_text().strip()


if __name__ == "__main__":
    ensure_key()
    os.execlp(
        "uvicorn", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"
    )
