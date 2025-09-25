# Firecracker Snapshot Example

This repository contains a minimal Python script that bootstraps a Firecracker microVM and immediately saves a full snapshot to `snap_1.shot`.

## Prerequisites
- Firecracker binary available on your `PATH`.
- Paths to a kernel image (e.g. `vmlinux`) and an ext4 root filesystem image that Firecracker can boot.

## Usage
```bash
./minimal_snapshot.py --kernel /path/to/vmlinux --rootfs /path/to/rootfs.ext4
```

Optional flags:
- `--snapshot`: change the snapshot path (defaults to `snap_1.shot`).
- `--mem-file`: change the memory backing file path (defaults to `snap_1.mem`).
- `--vcpu-count` / `--mem-mib`: adjust VM size.
- `--firecracker-bin`: point to a specific Firecracker binary if it is not on `PATH`.
- `--log-file`: write Firecracker logs to a chosen location (default `firecracker.log`).

## Building a Debian rootfs with Docker

You can create a minimal Debian rootfs image in a container (no privileged mounts required):

```bash
make rootfs ROOTFS_OUTPUT=hello-rootfs.ext4
```

Key variables you can override:

- `ROOTFS_SIZE_MB` (default `256`) controls the ext4 image size.
- `ROOTFS_SUITE`, `ROOTFS_ARCH`, `ROOTFS_MIRROR` customize the Debian release and mirror.

The generated `rootfs.ext4` (or custom `ROOTFS_OUTPUT`) is ready to pass to Firecracker.

When the script exits, you will have `snap_1.shot` and `snap_1.mem` alongside the script (unless you override the paths).
