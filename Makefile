.PHONY: run

KERNEL ?= $(HOME)/Downloads/hello-vmlinux.bin
ROOTFS ?= $(HOME)/Downloads/hello-rootfs.ext4

run:
	uv run minimal_snapshot.py --kernel $(KERNEL) --rootfs $(ROOTFS)
