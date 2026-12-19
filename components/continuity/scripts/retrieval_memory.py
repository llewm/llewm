"""Peak resident memory of synthetic benchmark workers, in KiB."""
from pathlib import Path
import sys


def peak_kib(*, children=False, high_water=False):
    if sys.platform == "win32":
        if children:
            # No aggregate RUSAGE_CHILDREN equivalent for exited processes.
            return None
        import ctypes as ct
        from ctypes import wintypes

        class Counters(ct.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD),
                        ("peak", ct.c_size_t), ("remaining", ct.c_size_t * 7)]

        counters = Counters()
        counters.cb = ct.sizeof(counters)
        current = wintypes.HANDLE(-1)
        if not ct.windll.kernel32.K32GetProcessMemoryInfo(current, ct.byref(counters), counters.cb):
            raise ct.WinError()
        return counters.peak // 1024
    if high_water and sys.platform.startswith("linux"):
        # Linux ru_maxrss can include the parent high-water mark across exec.
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1])
        raise RuntimeError("Linux VmHWM required")
    import resource
    usage = resource.RUSAGE_CHILDREN if children else resource.RUSAGE_SELF
    peak = resource.getrusage(usage).ru_maxrss
    return peak // 1024 if sys.platform == "darwin" else peak
