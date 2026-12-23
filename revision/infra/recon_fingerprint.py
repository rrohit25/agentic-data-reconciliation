"""Which files go into the deploy tarball.

This module is not hashed by code_sha256(). The frozen hasher in
spark_recon.py still walks every recon/*.py name. Packing a macOS
AppleDouble file such as recon/._engine.py would make that walk
disagree with the laptop. Members whose basename starts with '._',
or is .DS_Store, are left out of the archive.
"""
import os


def is_sidecar(name):
    return name.startswith("._") or name == ".DS_Store"


def bundle_members(root):
    """Same membership the frozen code_sha256 and bundle_sha256 use, minus sidecars."""
    root = os.path.abspath(root)
    files = [
        os.path.join(root, "spark_recon.py"),
        os.path.join(root, "spark_e2.py"),
        os.path.join(root, "run_perf.py"),
    ]
    recon = os.path.join(root, "recon")
    for dirpath, dirnames, names in os.walk(recon):
        dirnames[:] = [d for d in dirnames if not is_sidecar(d) and d != "__pycache__"]
        for name in names:
            if name.endswith(".py") and not is_sidecar(name):
                files.append(os.path.join(dirpath, name))
    jar_dir = os.path.join(root, "tools", "jars")
    if os.path.isdir(jar_dir):
        for name in os.listdir(jar_dir):
            if name.endswith(".jar") and not is_sidecar(name):
                files.append(os.path.join(jar_dir, name))
    present = [p for p in files if os.path.isfile(p)]
    return sorted(set(present))
