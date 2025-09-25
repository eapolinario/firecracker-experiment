#!/usr/bin/env -S uv run
# /// script
# dependencies = []
# requires-python = ">=3.10"
# ///
"""Minimal Firecracker snapshot example.

This script launches a Firecracker microVM, boots it, and immediately
creates a snapshot called `snap_1.shot` (and a matching memory backing
file) using the Firecracker API. It assumes a pre-built kernel image and
root filesystem image are available on the host.
"""
import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, Optional


def wait_for_socket(sock_path: str, timeout_s: float = 5.0) -> bool:
    """Wait until the Firecracker API socket appears on disk."""
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if os.path.exists(sock_path):
            return True
        time.sleep(0.05)
    return False


def fc_request(api_sock: str, method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> None:
    """Issue an HTTP request over the Firecracker API Unix domain socket."""
    body_bytes = b""
    if payload is not None:
        body_bytes = json.dumps(payload).encode("utf-8")

    headers = [
        f"{method} {path} HTTP/1.1",
        "Host: localhost",
        "Accept: application/json",
        "Connection: close",
    ]

    if payload is not None:
        headers.append("Content-Type: application/json")
        headers.append(f"Content-Length: {len(body_bytes)}")
    else:
        headers.append("Content-Length: 0")

    request_bytes = ("\r\n".join(headers) + "\r\n\r\n").encode("utf-8") + body_bytes

    raw_response = bytearray()
    status_line: Optional[str] = None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(2.0)
            client.connect(api_sock)
            client.sendall(request_bytes)

            while True:
                try:
                    chunk = client.recv(4096)
                except socket.timeout:
                    break
                if not chunk:
                    break
                raw_response.extend(chunk)
    except ConnectionError as exc:
        if not raw_response:
            raise RuntimeError(f"Firecracker API connection error: {exc}") from exc

    header_blob, _, body_blob = raw_response.partition(b"\r\n\r\n")
    header_lines = header_blob.split(b"\r\n")
    if header_lines:
        status_line = header_lines[0].decode("utf-8", errors="replace")

    if not status_line:
        raise RuntimeError(
            f"Firecracker API returned an incomplete response: {raw_response.decode('utf-8', errors='ignore')}"
        )

    try:
        status_code = int(status_line.split()[1])
    except (IndexError, ValueError) as exc:
        raise RuntimeError(f"Unexpected response: {status_line}") from exc

    if status_code >= 400:
        raise RuntimeError(
            f"Firecracker API request failed: {status_line}\n{body_blob.decode('utf-8', errors='ignore')}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Launch a Firecracker VM and snapshot it.")
    parser.add_argument("--kernel", required=True, help="Path to the Linux kernel image (vmlinux)")
    parser.add_argument("--rootfs", required=True, help="Path to the rootfs image (ext4)")
    parser.add_argument(
        "--snapshot",
        default="snap_1.shot",
        help="Destination file for the VM state snapshot (default: snap_1.shot)",
    )
    parser.add_argument(
        "--mem-file",
        default="snap_1.mem",
        help="Destination file for the guest memory contents (default: snap_1.mem)",
    )
    parser.add_argument(
        "--firecracker-bin",
        default="firecracker",
        help="Firecracker binary to invoke (default: firecracker on PATH)",
    )
    parser.add_argument(
        "--log-file",
        default="firecracker.log",
        help="Firecracker log destination (default: firecracker.log in cwd)",
    )
    parser.add_argument(
        "--vcpu-count",
        type=int,
        default=1,
        help="Number of vCPUs for the microVM (default: 1)",
    )
    parser.add_argument(
        "--mem-mib",
        type=int,
        default=256,
        help="Guest memory size in MiB (default: 256)",
    )

    args = parser.parse_args()

    api_sock = os.path.join(tempfile.gettempdir(), f"firecracker-{os.getpid()}.sock")

    if os.path.exists(api_sock):
        os.remove(api_sock)

    firecracker_cmd = [args.firecracker_bin, "--api-sock", api_sock]

    try:
        fc_proc = subprocess.Popen(firecracker_cmd)
    except FileNotFoundError:
        print(f"Failed to find Firecracker binary at '{args.firecracker_bin}'.", file=sys.stderr)
        return 1

    try:
        if not wait_for_socket(api_sock):
            print("Timed out waiting for Firecracker API socket.", file=sys.stderr)
            return 1

        log_path = os.path.abspath(args.log_file)
        log_dir = os.path.dirname(log_path)
        os.makedirs(log_dir or ".", exist_ok=True)
        open(log_path, "a", encoding="utf-8").close()
        fc_request(
            api_sock,
            "PUT",
            "/logger",
            {
                "log_path": log_path,
                "level": "Info",
                "show_level": True,
                "show_log_origin": True,
            },
        )

        fc_request(
            api_sock,
            "PUT",
            "/machine-config",
            {
                "vcpu_count": args.vcpu_count,
                "mem_size_mib": args.mem_mib,
                "smt": False,
                "track_dirty_pages": True,
            },
        )

        fc_request(
            api_sock,
            "PUT",
            "/boot-source",
            {
                "kernel_image_path": os.path.abspath(args.kernel),
                "boot_args": "console=ttyS0 reboot=k panic=1 pci=off",
            },
        )

        fc_request(
            api_sock,
            "PUT",
            "/drives/rootfs",
            {
                "drive_id": "rootfs",
                "path_on_host": os.path.abspath(args.rootfs),
                "is_root_device": True,
                "is_read_only": False,
            },
        )

        fc_request(api_sock, "PUT", "/actions", {"action_type": "InstanceStart"})

        # Give the guest a moment to boot before capturing its state.
        time.sleep(1.0)

        # Snapshotting requires the VM to enter a paused state first.
        fc_request(api_sock, "PATCH", "/vm", {"state": "Paused"})

        snapshot_path = os.path.abspath(args.snapshot)
        mem_file_path = os.path.abspath(args.mem_file)
        os.makedirs(os.path.dirname(snapshot_path) or ".", exist_ok=True)
        os.makedirs(os.path.dirname(mem_file_path) or ".", exist_ok=True)

        fc_request(
            api_sock,
            "PUT",
            "/snapshot/create",
            {
                "snapshot_type": "Full",
                "snapshot_path": snapshot_path,
                "mem_file_path": mem_file_path,
            },
        )

        print(f"Created snapshot at {snapshot_path} and memory file at {mem_file_path}.")
        return 0

    finally:
        if 'fc_proc' in locals():
            fc_proc.send_signal(signal.SIGINT)
            try:
                fc_proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                fc_proc.kill()
        if os.path.exists(api_sock):
            os.remove(api_sock)


if __name__ == "__main__":
    sys.exit(main())
