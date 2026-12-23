#!/usr/bin/env python3
"""Write a deterministic deploy tarball.

macOS bsdtar 3.5.3 accepts --no-mac-metadata, --no-xattrs, --no-acls, and
--uid/--gid, and it rejects --mtime. GNU tar is not installed. This writer
uses tarfile's ustar format so the archive has no pax headers and therefore
no LIBARCHIVE.xattr or Apple provenance keys. Member mtime is 0 and uid/gid
are 0. The member list is bundle_files(), sorted, with ._ * and .DS_Store
already excluded by that allowlist.
"""
import gzip
import os
import sys
import tarfile


MTIME = 0


def main():
    root = os.path.abspath(sys.argv[1])
    out = os.path.abspath(sys.argv[2])
    sys.path.insert(0, os.path.join(root, "revision", "infra"))
    from recon_fingerprint import bundle_members

    paths = bundle_members(root)
    rels = sorted(os.path.relpath(p, root) for p in paths)
    for rel in rels:
        base = os.path.basename(rel)
        if base.startswith("._") or base == ".DS_Store" or "/._" in rel:
            raise SystemExit(f"allowlist still contains a sidecar: {rel}")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with gzip.GzipFile(out, mode="wb", mtime=MTIME) as gz:
        with tarfile.open(fileobj=gz, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            for rel in rels:
                path = os.path.join(root, rel)
                info = tar.gettarinfo(path, arcname=rel)
                info.uid = 0
                info.gid = 0
                info.uname = "root"
                info.gname = "root"
                info.mtime = MTIME
                info.pax_headers = {}
                with open(path, "rb") as fh:
                    tar.addfile(info, fh)
    print(f"BUNDLE_WROTE {out} files={len(rels)}")


if __name__ == "__main__":
    main()
