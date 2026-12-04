"""Linux confinement for the subprocess that opens uploaded documents."""
import ctypes
import errno
import logging
import os
import sys
from pathlib import Path

# Linux uses these syscall numbers on the x86-64 and ARM64 images we support.
LANDLOCK_CREATE_RULESET = 444
LANDLOCK_ADD_RULE = 445
LANDLOCK_RESTRICT_SELF = 446
LANDLOCK_CREATE_RULESET_VERSION = 1
LANDLOCK_RULE_PATH_BENEATH = 1
PR_SET_NO_NEW_PRIVS = 38

EXECUTE = 1 << 0
WRITE_FILE = 1 << 1
READ_FILE = 1 << 2
READ_DIRECTORY = 1 << 3
REMOVE_DIRECTORY = 1 << 4
REMOVE_FILE = 1 << 5
MAKE_DIRECTORY = 1 << 7
MAKE_FILE = 1 << 8
TRUNCATE = 1 << 14
LIBRARY_ACCESS = EXECUTE | READ_FILE | READ_DIRECTORY
WORKSPACE_ACCESS = (READ_FILE | READ_DIRECTORY | WRITE_FILE | MAKE_FILE | REMOVE_FILE
                    | MAKE_DIRECTORY | REMOVE_DIRECTORY | TRUNCATE)


class PathBeneath(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("access", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]


def restrict_files(workspace):
    """Return false only when the host cannot enforce the required Landlock ABI."""
    if os.uname().machine not in {"x86_64", "aarch64"}:
        return False

    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    abi = libc.syscall(LANDLOCK_CREATE_RULESET, None, 0, LANDLOCK_CREATE_RULESET_VERSION)
    if abi < 3:
        return False

    # Handle all filesystem rights through TRUNCATE (ABI 3), granting only the rights below.
    handled = ctypes.c_uint64((1 << 15) - 1)
    ruleset = libc.syscall(LANDLOCK_CREATE_RULESET, ctypes.byref(handled), ctypes.sizeof(handled), 0)
    if ruleset < 0:
        raise OSError(ctypes.get_errno(), "could not create the document worker filesystem policy")

    try:
        package = Path(__file__).resolve().parent
        directories = {Path(sys.base_prefix), Path(sys.prefix), package, package.parent / ".venv-ocr",
                       Path("/usr/lib"), Path("/usr/share"), Path("/lib"), Path("/lib64"),
                       Path("/etc/fonts"), Path("/var/cache/fontconfig")}
        for path in sorted(directories):
            if path.is_dir():
                allow_path(libc, ruleset, path, LIBRARY_ACCESS)
        for path in map(Path, ("/etc/ld.so.cache", "/etc/localtime", "/dev/null", "/dev/urandom")):
            if path.exists():
                allow_path(libc, ruleset, path, READ_FILE)
        allow_path(libc, ruleset, workspace, WORKSPACE_ACCESS)
        if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
            raise OSError(ctypes.get_errno(), "could not restrict document worker privileges")
        if libc.syscall(LANDLOCK_RESTRICT_SELF, ruleset, 0) != 0:
            raise OSError(ctypes.get_errno(), "could not enforce the document worker filesystem policy")
    finally:
        os.close(ruleset)
    return True


def allow_path(libc, ruleset, path, access):
    fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
    try:
        rule = PathBeneath(access, fd)
        if libc.syscall(LANDLOCK_ADD_RULE, ruleset, LANDLOCK_RULE_PATH_BENEATH, ctypes.byref(rule), 0) != 0:
            raise OSError(ctypes.get_errno(), "could not add a document worker filesystem rule")
    finally:
        os.close(fd)


def deny_network():
    """On Linux, the parser runs without sockets and has no inherited service connections."""
    if not sys.platform.startswith("linux"):
        return
    library = ctypes.CDLL("libseccomp.so.2")
    library.seccomp_init.argtypes = [ctypes.c_uint32]
    library.seccomp_init.restype = ctypes.c_void_p
    library.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    library.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    library.seccomp_load.argtypes = [ctypes.c_void_p]
    library.seccomp_release.argtypes = [ctypes.c_void_p]

    allow = 0x7FFF0000
    deny = 0x00050000 | errno.EPERM
    policy = library.seccomp_init(allow)
    if not policy:
        raise RuntimeError("could not initialize document worker network policy")
    try:
        for name in (b"socket", b"socketpair", b"io_uring_setup",
                     b"ptrace", b"process_vm_readv", b"process_vm_writev", b"pidfd_getfd"):
            syscall = library.seccomp_syscall_resolve_name(name)
            if syscall < 0 or library.seccomp_rule_add(policy, deny, syscall, 0) != 0:
                raise RuntimeError("could not add document worker network policy")
        if library.seccomp_load(policy) != 0:
            raise RuntimeError("could not enforce document worker network policy")
    finally:
        library.seccomp_release(policy)


def isolate(workspace):
    if not sys.platform.startswith("linux"):
        return
    deny_network()
    if not restrict_files(workspace):
        if os.environ.get("DOCUMENT_WORKER_REQUIRE_FILESYSTEM_SANDBOX") == "1":
            raise RuntimeError("document worker requires Landlock ABI 3 or later")
        logging.getLogger(__name__).warning("document worker filesystem confinement is unavailable")
