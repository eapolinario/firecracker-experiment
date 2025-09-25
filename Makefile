.PHONY: run rootfs clean-rootfs check-rootfs

KERNEL ?= $(CURDIR)/hello-vmlinux.bin
ROOTFS ?= $(CURDIR)/hello-rootfs.ext4
ROOTFS_OUTPUT ?= rootfs.ext4
ROOTFS_SUITE ?= stable
ROOTFS_ARCH ?= amd64
ROOTFS_MIRROR ?= http://deb.debian.org/debian
ROOTFS_SIZE_MB ?= 256
ROOTFS_BUILD_DIR := build/rootfs

run: check-rootfs
	uv run minimal_snapshot.py --kernel $(KERNEL) --rootfs $(ROOTFS)

check-rootfs:
	@if [ ! -f $(ROOTFS) ]; then \
		echo "Missing rootfs image at $(ROOTFS). Build one with 'make rootfs' or override ROOTFS."; \
		exit 1; \
	fi

rootfs: clean-rootfs
	mkdir -p $(ROOTFS_BUILD_DIR)
	docker build \
		--build-arg SUITE=$(ROOTFS_SUITE) \
		--build-arg ARCH=$(ROOTFS_ARCH) \
		--build-arg MIRROR=$(ROOTFS_MIRROR) \
		--build-arg ROOTFS_SIZE_MB=$(ROOTFS_SIZE_MB) \
		--output type=local,dest=$(ROOTFS_BUILD_DIR) \
		-f Dockerfile.rootfs .
	mv $(ROOTFS_BUILD_DIR)/rootfs.ext4 $(ROOTFS_OUTPUT)
	@echo "Rootfs image ready at $(ROOTFS_OUTPUT)"

clean-rootfs:
	rm -rf $(ROOTFS_BUILD_DIR)
	rm -f $(ROOTFS_OUTPUT)
