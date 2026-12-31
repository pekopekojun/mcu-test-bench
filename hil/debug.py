"""USB SWD probes. Import the optional pyOCD stack only for real sessions."""

from contextlib import contextmanager
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from bench import RigError
from .sources import integer


def probes(kind):
    if kind == "cmsisdap":
        from pyocd.probe.cmsis_dap_probe import CMSISDAPProbe as Probe
    elif kind == "jlink":
        from pyocd.probe.jlink_probe import JLinkProbe as Probe
    else:
        raise ValueError("Expected cmsisdap or jlink")
    return Probe.get_all_connected_probes()


def symbol(path, name):
    from elftools.elf.elffile import ELFFile

    with open(path, "rb") as stream:
        elf = ELFFile(stream)
        if (elf.elfclass, elf.little_endian, elf["e_machine"], elf["e_type"]) != (
            32,
            True,
            "EM_ARM",
            "ET_EXEC",
        ):
            raise RigError("Expected linked little-endian Arm ELF32")
        table = elf.get_section_by_name(".symtab")
        entries = table.get_symbol_by_name(name) if table else None
        if not entries or len(entries) != 1:
            raise RigError(f"Missing or ambiguous ELF symbol: {name}")
        entry = entries[0]
        size = entry["st_size"]
        section = entry["st_shndx"]
        if (
            entry["st_info"]["type"] != "STT_OBJECT"
            or size not in (1, 2, 4)
            or not isinstance(section, int)
            or not elf.get_section(section)["sh_flags"] & 2
        ):
            raise RigError("Expected an allocated 1/2/4-byte object")
        return entry["st_value"], size * 8


class Debug:
    def __init__(self, target, log, elf=None):
        self.target, self.log, self.elf = target, log, elf

    def reset(self):
        self.log(dict(op="debug.reset"))
        self.target.reset()

    def read_memory(self, address: int, *, width: int = 32):
        integer(address, 0, 0xFFFFFFFF)
        if type(width) is not int or width not in (8, 16, 32) or address % (width // 8):
            raise ValueError("Expected aligned 8, 16 or 32-bit read")
        value = self.target.read_memory(address, transfer_size=width)
        if type(value) is not int or not 0 <= value < 1 << width:
            raise RigError("Invalid SWD read")
        self.log(
            dict(op="debug.read_memory", address=hex(address), width=width, value=value)
        )
        return value

    def read_variable(self, name: str, *, signed: bool = False):
        if not self.elf:
            raise RigError("Set elf to the exact DUT firmware image")
        address, width = symbol(self.elf, name)
        value = self.read_memory(address, width=width)
        if signed and value & (1 << (width - 1)):
            value -= 1 << width
        self.log(
            dict(op="debug.read_variable", name=name, address=hex(address), value=value)
        )
        return value


@contextmanager
def open_probe(kind, log, *, uid, target, frequency_hz=1_000_000, elf=None):
    from pyocd.core.session import Session

    integer(frequency_hz, 1, 50_000_000)
    if (
        not isinstance(uid, str)
        or not uid.strip()
        or not isinstance(target, str)
        or not target.strip()
    ):
        raise ValueError("Specify probe uid and pyOCD target")
    matches = [p for p in probes(kind) if p.unique_id == uid]
    if len(matches) != 1:
        raise RigError(
            f"Expected one USB {kind} probe with UID {uid}, found {len(matches)}"
        )
    options = {
        "target_override": target,
        "frequency": frequency_hz,
        "dap_protocol": "swd",
        "connect_mode": "attach",
        "auto_unlock": False,
        "resume_on_disconnect": False,
        "no_config": True,
        "jlink.power": False,
        "jlink.non_interactive": True,
    }
    # Suppress project-local pyocd_user.py hooks without changing the TP working directory.
    with TemporaryDirectory() as root:
        script = Path(root).resolve() / "empty.py"
        script.touch()
        options["user_script"] = str(script)
        with Session(matches[0], options=options) as session:
            log(dict(probe=kind, uid=uid, target=target, frequency_hz=frequency_hz))
            yield {"debug": Debug(session.target, log, elf)}


cmsisdap = partial(open_probe, "cmsisdap")
jlink = partial(open_probe, "jlink")


class SimCore:
    """Only model the CPUID read used by TP15."""

    def read_memory(self, address, transfer_size):
        if (address, transfer_size) != (0xE000ED00, 32):
            raise RigError("Simulation models only the 32-bit CPUID")
        return 0x410FC241

    def reset(self):
        raise RigError("Simulation does not model reset")
