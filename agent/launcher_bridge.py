# SPDX-License-Identifier: GPL-2.0-only
"""Private, same-user Unix socket bridge for the native IAlocal launcher."""

from __future__ import annotations

import errno
import json
import os
import re
import socket
import socketserver
import stat
import struct
import threading
from pathlib import Path
from typing import Any, Callable

PROTOCOL_VERSION = 1
MAX_REQUEST_BYTES = 8 * 1024
MAX_RESPONSE_BYTES = 512 * 1024
REQUEST_TIMEOUT_SECONDS = 2.0
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
DASHBOARD_SECTIONS = (
    ("hardware", "hardware.snapshot"),
    ("resources", "resources.snapshot"),
    ("storage", "storage.overview"),
    ("executors", "executors.snapshot"),
    ("runtimes", "runtimes.snapshot"),
    ("logs", "logs.recent"),
)


def default_socket_path(environ: dict[str, str] | None = None) -> Path:
    env = os.environ if environ is None else environ
    runtime_dir = env.get("XDG_RUNTIME_DIR", "")
    if not runtime_dir or not Path(runtime_dir).is_absolute():
        raise RuntimeError("launcher_bridge_runtime_dir_unavailable")
    runtime = Path(runtime_dir)
    if ".." in runtime.parts:
        raise RuntimeError("launcher_bridge_runtime_dir_invalid")
    return runtime / "ialocal-agent" / "launcher.sock"


def peer_credentials(connection: socket.socket) -> tuple[int, int, int] | None:
    """Read Linux SO_PEERCRED. Unsupported platforms fail closed."""
    option = getattr(socket, "SO_PEERCRED", None)
    if option is None:
        return None
    try:
        raw = connection.getsockopt(socket.SOL_SOCKET, option, struct.calcsize("3i"))
        if len(raw) != struct.calcsize("3i"):
            return None
        pid, uid, gid = struct.unpack("3i", raw)
        if pid <= 0 or uid < 0 or gid < 0:
            return None
        return pid, uid, gid
    except OSError:
        return None


def peer_uid_is_authorized(credentials: tuple[int, int, int] | None, expected_uid: int) -> bool:
    return credentials is not None and credentials[0] > 0 and credentials[1] == expected_uid


def _error_response(request_id: str, code: str) -> dict[str, Any]:
    return {
        "protocol_version": PROTOCOL_VERSION,
        "request_id": request_id,
        "ok": False,
        "error": {"code": code},
    }


class _ThreadedUnixServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    block_on_close = False
    request_queue_size = 8

    def __init__(self, socket_path: str, bridge: "LauncherBridgeServer"):
        self.bridge = bridge
        super().__init__(socket_path, _BridgeRequestHandler)


class _BridgeRequestHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        self.request.settimeout(REQUEST_TIMEOUT_SECONDS)
        credentials = peer_credentials(self.request)
        if not peer_uid_is_authorized(credentials, self.server.bridge.expected_uid):
            self._write(_error_response("", "peer_uid_not_authorized"))
            return

        try:
            raw = self.rfile.readline(MAX_REQUEST_BYTES + 1)
        except (OSError, TimeoutError):
            self._write(_error_response("", "request_read_failed"))
            return

        if not raw:
            return
        if len(raw) > MAX_REQUEST_BYTES or not raw.endswith(b"\n"):
            self._write(_error_response("", "request_too_large_or_unterminated"))
            return

        try:
            request = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._write(_error_response("", "request_invalid_json"))
            return

        response = self.server.bridge.dispatch(request)
        self._write(response)

    def _write(self, payload: dict[str, Any]) -> None:
        try:
            encoded = json.dumps(
                payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ).encode("utf-8")
            if len(encoded) > MAX_RESPONSE_BYTES:
                encoded = json.dumps(
                    _error_response(str(payload.get("request_id") or ""), "response_too_large"),
                    allow_nan=False,
                    separators=(",", ":"),
                ).encode("utf-8")
            self.wfile.write(encoded + b"\n")
            self.wfile.flush()
        except (TypeError, ValueError):
            request_id = payload.get("request_id", "")
            if not isinstance(request_id, str) or not REQUEST_ID_RE.fullmatch(request_id):
                request_id = ""
            encoded = json.dumps(
                _error_response(request_id, "response_invalid"),
                allow_nan=False,
                separators=(",", ":"),
            ).encode("utf-8") + b"\\n"
            try:
                self.wfile.write(encoded)
                self.wfile.flush()
            except OSError:
                return
        except OSError:
            return


class LauncherBridgeServer:
    """A bounded, read-only request bridge. Handler names are the complete allowlist."""

    def __init__(
        self,
        handlers: dict[str, Callable[[dict[str, Any]], Any]],
        *,
        socket_path: str | Path | None = None,
        expected_uid: int | None = None,
    ):
        if not isinstance(handlers, dict) or not handlers:
            raise ValueError("launcher_bridge_handlers_invalid")
        if any(
            not isinstance(name, str)
            or not re.fullmatch(r"[a-z][a-z0-9_.]{1,63}", name)
            or not callable(handler)
            for name, handler in handlers.items()
        ):
            raise ValueError("launcher_bridge_handlers_invalid")
        self.handlers = dict(handlers)
        self.expected_uid = os.getuid() if expected_uid is None else expected_uid
        self.socket_path = Path(socket_path) if socket_path is not None else default_socket_path()
        self._server: _ThreadedUnixServer | None = None
        self._thread: threading.Thread | None = None
        self._socket_identity: tuple[int, int] | None = None
        self._lock = threading.Lock()

    def dispatch(self, request: Any) -> dict[str, Any]:
        if not isinstance(request, dict):
            return _error_response("", "request_invalid")
        request_id = request.get("request_id", "")
        if not isinstance(request_id, str) or not REQUEST_ID_RE.fullmatch(request_id):
            return _error_response("", "request_id_invalid")
        if set(request) != {"protocol_version", "request_id", "operation", "params"}:
            return _error_response(request_id, "request_fields_invalid")
        if type(request.get("protocol_version")) is not int or request["protocol_version"] != PROTOCOL_VERSION:
            return _error_response(request_id, "protocol_version_unsupported")
        operation = request.get("operation")
        params = request.get("params")
        if not isinstance(operation, str) or not isinstance(params, dict):
            return _error_response(request_id, "request_invalid")
        if operation == "dashboard.snapshot":
            if params:
                return _error_response(request_id, "dashboard_parameters_not_allowed")
            data: dict[str, Any] = {
                "schema_version": 1,
                "sections": {},
            }
            for section, operation_name in DASHBOARD_SECTIONS:
                handler = self.handlers.get(operation_name)
                if handler is None:
                    data["sections"][section] = {
                        "available": False,
                        "error": "operation_not_available",
                    }
                    continue
                try:
                    result = handler({"limit": 12} if operation_name == "logs.recent" else {})
                    # Reject non-standard JSON values (notably NaN/Infinity) per section,
                    # so one bad sensor value cannot corrupt the whole dashboard response.
                    json.dumps(result, ensure_ascii=False, allow_nan=False)
                    data["sections"][section] = {"available": True, "data": result}
                except Exception as exc:
                    data["sections"][section] = {
                        "available": False,
                        "error": "section_unavailable",
                        "reason": type(exc).__name__,
                    }
            return {
                "protocol_version": PROTOCOL_VERSION,
                "request_id": request_id,
                "ok": True,
                "data": data,
            }
        handler = self.handlers.get(operation)
        if handler is None:
            return _error_response(request_id, "operation_not_allowed")
        try:
            data = handler(params)
            # Validate JSON compatibility before the response reaches the socket.
            json.dumps(data, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError):
            return _error_response(request_id, "operation_result_invalid")
        except Exception as exc:
            return {
                "protocol_version": PROTOCOL_VERSION,
                "request_id": request_id,
                "ok": False,
                "error": {"code": "operation_failed", "reason": type(exc).__name__},
            }
        return {
            "protocol_version": PROTOCOL_VERSION,
            "request_id": request_id,
            "ok": True,
            "data": data,
        }

    def _prepare_parent(self) -> None:
        uid = self.expected_uid
        runtime_root = self.socket_path.parent.parent
        parent = self.socket_path.parent

        try:
            runtime_stat = runtime_root.lstat()
        except OSError as exc:
            raise RuntimeError("launcher_bridge_runtime_dir_unavailable") from exc
        if (
            not stat.S_ISDIR(runtime_stat.st_mode)
            or stat.S_ISLNK(runtime_stat.st_mode)
            or runtime_stat.st_uid != uid
            or runtime_stat.st_mode & 0o077
        ):
            raise RuntimeError("launcher_bridge_runtime_dir_unsafe")

        try:
            parent.mkdir(mode=0o700, parents=False, exist_ok=True)
            parent_stat = parent.lstat()
        except OSError as exc:
            raise RuntimeError("launcher_bridge_socket_dir_unavailable") from exc
        if (
            not stat.S_ISDIR(parent_stat.st_mode)
            or stat.S_ISLNK(parent_stat.st_mode)
            or parent_stat.st_uid != uid
            or parent_stat.st_mode & 0o077
        ):
            raise RuntimeError("launcher_bridge_socket_dir_unsafe")

        try:
            encoded_length = len(os.fsencode(self.socket_path))
        except (TypeError, UnicodeEncodeError):
            raise RuntimeError("launcher_bridge_socket_path_invalid") from None
        if encoded_length > 100:
            raise RuntimeError("launcher_bridge_socket_path_too_long")

    def _remove_stale_socket(self) -> None:
        try:
            existing = self.socket_path.lstat()
        except FileNotFoundError:
            return
        except OSError as exc:
            raise RuntimeError("launcher_bridge_socket_inspection_failed") from exc

        if not stat.S_ISSOCK(existing.st_mode) or existing.st_uid != self.expected_uid:
            raise RuntimeError("launcher_bridge_socket_path_occupied")

        probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            probe.settimeout(0.25)
            probe.connect(str(self.socket_path))
        except OSError as exc:
            if exc.errno not in {errno.ECONNREFUSED, errno.ENOENT}:
                raise RuntimeError("launcher_bridge_existing_socket_unverified") from exc
        else:
            raise RuntimeError("launcher_bridge_already_running")
        finally:
            probe.close()

        try:
            current = self.socket_path.lstat()
            if stat.S_ISSOCK(current.st_mode) and current.st_uid == self.expected_uid:
                if (current.st_dev, current.st_ino) != (existing.st_dev, existing.st_ino):
                    raise RuntimeError("launcher_bridge_socket_changed_during_cleanup")
                self.socket_path.unlink()
        except FileNotFoundError:
            return
        except OSError as exc:
            raise RuntimeError("launcher_bridge_stale_socket_cleanup_failed") from exc

    def _unlink_socket_if_matches(self, identity: tuple[int, int] | None) -> None:
        if identity is None:
            return
        try:
            current = self.socket_path.lstat()
            if (
                stat.S_ISSOCK(current.st_mode)
                and current.st_uid == self.expected_uid
                and (current.st_dev, current.st_ino) == identity
            ):
                self.socket_path.unlink()
        except OSError:
            return

    def start(self) -> Path:
        with self._lock:
            if self._server is not None:
                return self.socket_path
            self._prepare_parent()
            self._remove_stale_socket()

            server: _ThreadedUnixServer | None = None
            identity: tuple[int, int] | None = None
            try:
                # Do not unlink the path when bind itself fails: it may belong to
                # another live Agent instance that won the startup race.
                server = _ThreadedUnixServer(str(self.socket_path), self)
                bound_stat = self.socket_path.lstat()
                if not stat.S_ISSOCK(bound_stat.st_mode) or bound_stat.st_uid != self.expected_uid:
                    raise RuntimeError("launcher_bridge_socket_identity_invalid")
                identity = (bound_stat.st_dev, bound_stat.st_ino)

                os.chmod(self.socket_path, 0o600)
                socket_stat = self.socket_path.lstat()
                if (
                    not stat.S_ISSOCK(socket_stat.st_mode)
                    or socket_stat.st_uid != self.expected_uid
                    or socket_stat.st_mode & 0o077
                    or (socket_stat.st_dev, socket_stat.st_ino) != identity
                ):
                    raise RuntimeError("launcher_bridge_socket_permissions_invalid")

                thread = threading.Thread(
                    target=server.serve_forever,
                    kwargs={"poll_interval": 0.2},
                    name="ialocal-launcher-bridge",
                    daemon=True,
                )
                thread.start()
            except Exception:
                if server is not None:
                    server.server_close()
                    self._unlink_socket_if_matches(identity)
                raise

            self._server = server
            self._thread = thread
            self._socket_identity = identity
            return self.socket_path

    def stop(self) -> None:
        with self._lock:
            server = self._server
            thread = self._thread
            identity = self._socket_identity
            self._server = None
            self._thread = None
            self._socket_identity = None
        if server is None:
            return
        try:
            server.shutdown()
        finally:
            server.server_close()
            if thread is not None:
                thread.join(timeout=2.0)
            self._unlink_socket_if_matches(identity)
