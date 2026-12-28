"""Personal Finance come app per Mac: server locale e finestra nello stesso processo.

Chiudendo la finestra si spegne anche il server. I dati stanno in
~/Library/Application Support/PersonalFinance, non dentro l'app.

`desktop.py --check` avvia il server, controlla che risponda ed esce senza finestra.
"""
from __future__ import annotations

import fcntl
import logging
import os
import shutil
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = Path(os.getenv("PERSONAL_FINANCE_FRONTEND_DIR") or APP_DIR / "frontend" / "dist")
DATA_DIR = Path(
    os.getenv("PERSONAL_FINANCE_DATA_DIR") or Path.home() / "Library/Application Support/PersonalFinance"
).expanduser()
TITLE = "Personal Finance"

log = logging.getLogger("personal_finance")


def prepare_environment() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(DATA_DIR, 0o700)
    # Il codice usa percorsi relativi per config/ e output/: la cartella dati è la base.
    os.chdir(DATA_DIR)
    Path("config").mkdir(exist_ok=True)
    for source in (APP_DIR / "config").glob("*.json"):
        target = Path("config") / source.name
        if not target.exists():
            shutil.copyfile(source, target)
    os.environ["PERSONAL_FINANCE_DB_PATH"] = str(DATA_DIR / "bank_cleaner.db")
    # Nell'app nessun servizio AI: niente chiavi, niente chiamate esterne.
    os.environ["AI_ENABLED"] = "0"
    os.environ["OPENAI_KEY"] = ""
    os.environ["OPENAI_API_KEY"] = ""


def build_app():
    sys.path.insert(0, str(APP_DIR))
    from fastapi.staticfiles import StaticFiles
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    from src.api import app

    # Il server risponde solo a richieste dirette a questo computer.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
    return app


class LocalServer:
    def __init__(self) -> None:
        import uvicorn

        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.socket.bind(("127.0.0.1", 0))  # porta libera scelta dal sistema
        self.url = f"http://127.0.0.1:{self.socket.getsockname()[1]}"
        self.server = uvicorn.Server(uvicorn.Config(build_app(), log_config=None, access_log=False))
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [self.socket]}, daemon=True)

    def start(self) -> None:
        self.thread.start()
        deadline = time.monotonic() + 30
        while not self.server.started:
            if not self.thread.is_alive() or time.monotonic() > deadline:
                raise RuntimeError("Il server locale non si è avviato.")
            time.sleep(0.05)

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=5)


def acquire_single_instance_lock():
    handle = open(DATA_DIR / ".lock", "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def check(server: LocalServer) -> None:
    today = time.localtime()
    paths = ("/health", "/", "/categories", f"/analysis/monthly?year={today.tm_year}&month={today.tm_mon}")
    for path in paths:
        with urllib.request.urlopen(server.url + path, timeout=10) as response:
            if response.status != 200:
                raise RuntimeError(f"{path} ha risposto {response.status}")
    import webview  # noqa: F401  la finestra deve poter essere caricata

    if sys.platform == "darwin":
        import webview.platforms.cocoa  # noqa: F401


def open_window(url: str) -> None:
    import webview

    webview.settings["ALLOW_DOWNLOADS"] = True
    webview.create_window(
        TITLE, url, width=1320, height=880, min_size=(480, 600), background_color="#0b0f14", text_select=True
    )
    webview.start()


def main() -> int:
    checking = "--check" in sys.argv[1:]
    prepare_environment()
    if not checking:
        logging.basicConfig(
            filename=DATA_DIR / "app.log", filemode="w", level=logging.INFO, format="%(asctime)s %(message)s"
        )
    lock = acquire_single_instance_lock()
    if lock is None:
        log.info("L'app è già aperta.")
        return 0
    server = None
    try:
        server = LocalServer()
        server.start()
        if checking:
            check(server)
            print("ok")
        else:
            log.info("Avviata su %s", server.url)
            open_window(server.url)
    except Exception:
        if checking:
            raise
        log.exception("Errore")
        return 1
    finally:
        if server is not None:
            server.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
