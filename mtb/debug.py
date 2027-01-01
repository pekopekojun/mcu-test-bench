"""USB SWD probes. Import the optional pyOCD stack only for real sessions."""

import re
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from .bench import RigError

from .inspect_target import Inspection, member, register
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
        entries = (
            table.get_symbol_by_name(re.split(r"[.\[]", name)[0]) if table else None
        )
        if not entries or len(entries) != 1:
            raise RigError(f"Missing or ambiguous ELF symbol: {name}")
        entry = entries[0]
        size = entry["st_size"]
        section = entry["st_shndx"]
        if (
            entry["st_info"]["type"] != "STT_OBJECT"
            or not isinstance(section, int)
            or not elf.get_section(section)["sh_flags"] & 2
        ):
            raise RigError("Expected an allocated 1/2/4-byte object")
        if not re.fullmatch(r"\w+(?:\.\w+|\[\d+\])*", name):
            raise RigError("Invalid symbol")
        if "." in name or "[" in name:
            return member(elf, name, entry["st_value"], size)
        if size not in (1, 2, 4):
            raise RigError("Invalid scalar size")
        return entry["st_value"], size * 8


class Debug(Inspection):
    def __init__(
        self,
        target,
        log,
        elf=None,
        *,
        session=None,
        pack_class=None,
        identity=None,
        svd=None,
        allow_flash=False,
    ):
        self.session, self.pack_class, self.identity, self.allow_flash = (
            session,
            pack_class,
            identity,
            allow_flash,
        )
        self._symbols = {}
        self.svd = svd
        self.target, self.log, self.elf = target, log, elf

    def flash(self, path=None):
        if self.allow_flash is not True or self.session is None or not self.elf:
            raise RigError("Flash requires explicit enable, pack and configured ELF")
        if path is not None and Path(path).resolve() != Path(self.elf).resolve():
            raise RigError("Firmware does not match configured ELF")
        from .flash import program

        self.allow_flash = False
        program(self.session, self.pack_class, self.elf, self.identity, self.log)

    def read_register(self, name):
        if "." in name:
            addr, width = register(self.svd, name)
            return self.read_memory(addr, width=width)
        if not self.target.is_halted():
            raise RigError("Core register reads require a halted CPU")
        return self.target.read_core_register(name)

    def halt(self):
        self.target.halt()
        self.log(dict(op="debug.halt"))

    def resume(self):
        self.target.resume()
        self.log(dict(op="debug.resume"))

    @contextmanager
    def halted(self):
        resume = not self.target.is_halted()
        if resume:
            self.halt()
        try:
            yield
        finally:
            if resume:
                self.resume()

    def _symbol(self, name):
        if not self.elf:
            raise RigError("Set elf to the exact DUT firmware image")
        if name not in self._symbols:
            self._symbols[name] = symbol(self.elf, name)
        return self._symbols[name]

    def write_variable(self, name, value, *, signed=False):
        address, width = self._symbol(name)
        from .flash import region_at

        region = region_at(self.target, address)
        if (
            not region
            or not region.is_ram
            or not region.is_writable
            or address % (width // 8)
            or address + width // 8 - 1 > region.end
        ):
            raise RigError("Variable must be aligned in writable RAM")
        limit = 1 << (width - int(signed))
        integer(value, -limit if signed else 0, limit - 1)
        self.target.write_memory(
            address, value & ((1 << width) - 1), transfer_size=width
        )
        self.target.flush()
        self.log(
            dict(
                op="debug.write_variable", name=name, address=hex(address), value=value
            )
        )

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
        address, width = self._symbol(name)
        value = self.read_memory(address, width=width)
        if signed and value & (1 << (width - 1)):
            value -= 1 << width
        self.log(
            dict(op="debug.read_variable", name=name, address=hex(address), value=value)
        )
        return value


@contextmanager
def open_probe(
    kind,
    log,
    *,
    uid,
    target,
    frequency_hz=1_000_000,
    elf=None,
    pack=None,
    identity=None,
    svd=None,
    allow_flash=False,
):
    from pyocd.core.session import Session

    from .flash import selected_pack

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
    with selected_pack(pack, target, log) as cls, TemporaryDirectory() as root:
        script = Path(root).resolve() / "empty.py"
        script.touch()
        options["user_script"] = str(script)
        with Session(matches[0], options=options) as session:
            log(dict(probe=kind, uid=uid, target=target, frequency_hz=frequency_hz))
            if cls is not None and type(session.target) is not cls:
                raise RigError("Session did not select configured DFP")
            yield {
                "debug": Debug(
                    session.target,
                    log,
                    elf,
                    session=session,
                    pack_class=cls,
                    identity=identity,
                    svd=svd,
                    allow_flash=allow_flash,
                )
            }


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

    def halt(self):
        raise RigError("Simulation does not model core execution")

    resume = halt

    def is_halted(self):
        return False
