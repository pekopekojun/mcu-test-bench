"""Strict subset of ELF/DWARF and flat CMSIS-SVD for test inspection."""

import re
import time
from contextlib import contextmanager
from xml.etree import ElementTree

from .bench import RigError

from .sources import integer


def member(elf, name, base, size):
    root = re.match(r"\w+", name)[0]
    matches = []
    for cu in elf.get_dwarf_info().iter_CUs():
        for d in cu.iter_DIEs():
            if (
                d.tag == "DW_TAG_variable"
                and "DW_AT_name" in d.attributes
                and d.attributes["DW_AT_name"].value.decode() == root
                and "DW_AT_declaration" not in d.attributes
            ):
                matches.append(d)
    if len(matches) != 1:
        raise RigError("Missing or ambiguous DWARF object")

    def dtype(d):
        d = d.get_DIE_from_attribute("DW_AT_type")
        while d.tag in (
            "DW_TAG_typedef",
            "DW_TAG_volatile_type",
            "DW_TAG_const_type",
            "DW_TAG_restrict_type",
        ):
            d = d.get_DIE_from_attribute("DW_AT_type")
        return d

    d = dtype(matches[0])
    address = base
    for token in re.findall(r"\.\w+|\[\d+\]", name[len(root) :]):
        if token.startswith(".") and d.tag == "DW_TAG_structure_type":
            (m,) = [
                m
                for m in d.iter_children()
                if m.tag == "DW_TAG_member"
                and "DW_AT_name" in m.attributes
                and m.attributes["DW_AT_name"].value.decode() == token[1:]
            ]
            if "DW_AT_bit_size" in m.attributes:
                raise RigError("Bitfields unsupported")
            address += m.attributes["DW_AT_data_member_location"].value
            d = dtype(m)
        elif token.startswith("[") and d.tag == "DW_TAG_array_type":
            (sub,) = list(d.iter_children())
            a = sub.attributes
            count = (
                a["DW_AT_count"].value
                if "DW_AT_count" in a
                else a["DW_AT_upper_bound"].value + 1
            )
            if "DW_AT_lower_bound" in a and a["DW_AT_lower_bound"].value != 0:
                raise RigError("Expected zero-based array")
            d = dtype(d)
            address += (
                integer(int(token[1:-1]), 0, count - 1)
                * d.attributes["DW_AT_byte_size"].value
            )
        else:
            raise RigError("Invalid member or index")
    n = d.attributes["DW_AT_byte_size"].value
    if (
        n not in (1, 2, 4)
        or not base <= address <= base + size - n
        or d.tag not in ("DW_TAG_base_type", "DW_TAG_enumeration_type")
    ):
        raise RigError("Expected bounded scalar")
    return address, n * 8


def register(path, name):
    """Resolve PERIPHERAL.REGISTER, following peripheral-level derivedFrom."""
    if not path:
        raise RigError("Configure a local svd file")
    if name.count(".") != 1:
        raise RigError(f"Expected PERIPHERAL.REGISTER: {name}")
    p, r = name.split(".")
    root = ElementTree.parse(path).getroot()
    for node in root.iter():
        node.tag = node.tag.split("}")[-1]

    def only(nodes, label):
        if len(nodes) != 1:
            raise RigError(f"Missing or ambiguous in SVD: {label}")
        return nodes[0]

    def peripheral(wanted):
        return only(
            [
                e
                for e in root.findall("peripherals/peripheral")
                if e.findtext("name") == wanted
            ],
            wanted,
        )

    # Most derived first. Each level overrides what it inherits.
    chain, seen = [peripheral(p)], {p}
    while "derivedFrom" in chain[-1].attrib:
        parent = chain[-1].attrib["derivedFrom"]
        if parent in seen:
            raise RigError(f"Circular derivedFrom in SVD: {parent}")
        seen.add(parent)
        chain.append(peripheral(parent))
    found = []
    for dev in chain:
        found = [
            e for e in dev.findall("registers/register") if e.findtext("name") == r
        ]
        if found:
            break
    reg = only(found, name)
    if (
        any(e.find("dim") is not None for e in (*chain, reg))
        or "derivedFrom" in reg.attrib
        or reg.find("readAction") is not None
        or reg.find(".//field/readAction") is not None
    ):
        raise RigError("Unsupported register layout or read side effects")

    def inherited(tag, default=None):
        for node in (reg, *chain, root):
            value = node.findtext(tag)
            if value is not None:
                return value
        return default

    if inherited("access") in ("write-only", "writeOnce"):
        raise RigError("Write-only register")
    base, offset = chain[0].findtext("baseAddress"), reg.findtext("addressOffset")
    if base is None or offset is None:
        raise RigError(f"Missing address in SVD: {name}")
    return int(base, 0) + int(offset, 0), int(inherited("size", "32"), 0)


class Inspection:
    def fault_context(self):
        if not self.target.is_halted():
            raise RigError("Inspect a halted core")
        context = {
            name: self.read_register(name)
            for name in ("pc", "lr", "sp", "xpsr", "msp", "psp")
        }
        context["exception"] = context["xpsr"] & 511
        self.log(dict(op="debug.context", registers=context))
        return context

    def read_block(self, address, length):
        integer(length, 1, 1048576)
        integer(address, 0, 2**32 - length)
        data = bytes(self.target.read_memory_block8(address, length))
        if len(data) != length:
            raise RigError("Short memory read")
        return data

    def wait_variable(self, name, *, expected, timeout_ms, interval_ms=10):
        from .plan import wait_until

        return wait_until(
            condition=lambda: self.read_variable(name) == expected,
            timeout_ms=timeout_ms,
            interval_ms=interval_ms,
            description=f"{name} == {expected}",
        )

    def expect_variable(self, name, *, expected):
        actual = self.read_variable(name)
        if actual != expected:
            raise AssertionError(f"{name}: {actual} != {expected}")

    @contextmanager
    def breakpoint(self, function):
        from elftools.elf.elffile import ELFFile
        from pyocd.core.target import Target

        with open(self.elf, "rb") as f:
            table = ELFFile(f).get_section_by_name(".symtab")
            (sym,) = table.get_symbol_by_name(function) or []
            if sym["st_info"]["type"] != "STT_FUNC" or not isinstance(
                sym["st_shndx"], int
            ):
                raise RigError("Expected a defined function")
            address = sym["st_value"] & ~1
        if self.target.find_breakpoint(address) or not self.target.set_breakpoint(
            address, Target.BreakpointType.HW
        ):
            raise RigError("Hardware breakpoint unavailable")
        try:
            yield address
        finally:
            self.target.remove_breakpoint(address)

    def wait_breakpoint(self, address, *, timeout_ms):
        deadline = time.monotonic() + integer(timeout_ms, 1, 3600000) / 1000
        while time.monotonic() < deadline:
            if self.target.is_halted():
                pc = self.read_register("pc")
                self.log(dict(op="breakpoint.stop", pc=pc, expected=address))
                if pc & ~1 != address:
                    raise RigError(f"Unexpected stop at {pc:#x}")
                return pc
            time.sleep(0.001)
        raise AssertionError("Breakpoint timeout")
