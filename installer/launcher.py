"""Desktop launcher for the single-file player installers."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import socket
import sys
import threading
import time
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def get_data_directory() -> Path:
    from twenty.settings import player_data_dir
    return player_data_dir().resolve()


def resolve_static_directory() -> Path:
    configured = os.getenv("TWENTY_STATIC_DIR", "").strip()
    if configured:
        directory = Path(configured).expanduser().resolve()
        if (directory / "index.html").is_file():
            return directory
        raise FileNotFoundError("The bundled game page is missing its index.html.")
    root = Path(getattr(sys, "_MEIPASS", ROOT)).resolve()
    candidates = [root / "frontend" / ".output" / "public", ROOT / "frontend" / ".output" / "public"]
    for candidate in candidates:
        if (candidate / "index.html").is_file():
            return candidate
    raise FileNotFoundError("Build the frontend with `npm run generate` before packaging the installer.")


def reserve_loopback_socket() -> socket.socket:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    listener.listen(128)
    return listener


def _configure_player_runtime(static_dir: Path) -> Path:
    data_dir = get_data_directory()
    data_dir.mkdir(parents=True, exist_ok=True)
    os.environ["TWENTY_APP_MODE"] = "installed"
    os.environ["TWENTY_DATA_DIR"] = str(data_dir)
    os.environ["TWENTY_STATIC_DIR"] = str(static_dir)
    os.environ["DB_DIALECT"] = "sqlite"
    os.environ["DATABASE_PATH"] = str(data_dir / "game.sqlite3")
    os.environ["COOKIE_SECURE"] = "false"
    os.environ["APP_ENV"] = "production"
    return data_dir


def _run_server(listener: socket.socket):
    import api
    from uvicorn import Config, Server

    port = listener.getsockname()[1]
    config = Config(api.app, host="127.0.0.1", port=port, log_level="error", access_log=False)
    server = Server(config)
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    while not server.started and thread.is_alive() and time.monotonic() < deadline:
        time.sleep(0.05)
    if not server.started:
        server.should_exit = True
        listener.close()
        raise RuntimeError("The local game server did not start.")
    return server, thread, port


def launch() -> None:
    static_dir = resolve_static_directory()
    _configure_player_runtime(static_dir)
    listener = reserve_loopback_socket()
    server, thread, port = _run_server(listener)
    url = f"http://127.0.0.1:{port}/"
    webbrowser.open(url)

    try:
        import tkinter as tk
        from tkinter import ttk
    except ImportError:
        try:
            thread.join()
        finally:
            server.should_exit = True
        return

    root = tk.Tk()
    root.title("Twenty Questions Field Club")
    root.geometry("360x180")
    root.resizable(False, False)
    frame = ttk.Frame(root, padding=20)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Twenty Questions Field Club", font=("Segoe UI", 15, "bold")).pack(anchor="w")
    ttk.Label(frame, text="The game is running locally in your browser.").pack(anchor="w", pady=(8, 14))
    ttk.Label(frame, text=url).pack(anchor="w", pady=(0, 14))
    ttk.Button(frame, text="Open game", command=lambda: webbrowser.open(url)).pack(side="left")

    def stop() -> None:
        server.should_exit = True
        root.destroy()
        thread.join(timeout=15)
        listener.close()

    ttk.Button(frame, text="Quit", command=stop).pack(side="right")
    root.protocol("WM_DELETE_WINDOW", stop)
    root.mainloop()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="validate bundled player paths and exit")
    args = parser.parse_args(argv)
    if args.check:
        print(f"data directory: {get_data_directory()}")
        print(f"static directory: {resolve_static_directory()}")
        return
    launch()


if __name__ == "__main__":
    main()
