"""Local DFP-only flash programming for the pinned pyOCD version."""

import argparse
from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from threading import Lock
from zipfile import ZipFile

from .bench import RigError

_registry = Lock()


@contextmanager
def selected_pack(path, part, log):
    if path is None:
        yield None
        return
    from pyocd.target import TARGET, normalise_target_type_name
    from pyocd.target.pack.cmsis_pack import CmsisPack
    from pyocd.target.pack.pack_target import PackTargets

    if Path(path).suffix.lower() != ".pack":
        raise RigError("Expected a local .pack file")
    key = normalise_target_type_name(part)
    raw = Path(path).read_bytes()
    with ZipFile(BytesIO(raw)) as archive:
        matches = [
            d
            for d in CmsisPack(archive).devices
            if d.part_number.casefold() == part.casefold()
        ]
        if len(matches) != 1:
            raise RigError(f"Expected one matching device in {path}: {part}")
        device = matches[0]
        # pyOCD normally keeps an existing built-in class in preference to a pack.
        # Scope registration to this USB session and verify the actual class.
        if not _registry.acquire(blocking=False):
            raise RigError("Only one DFP session per process")
        previous = TARGET.pop(key, None)
        try:
            PackTargets.populate_device(device)
            cls = TARGET.get(key)
            if cls is None or getattr(cls, "_pack_device", None) is not device:
                raise RigError("Failed to register selected DFP")
            log(
                dict(
                    pack=str(path),
                    part=device.part_number,
                    pack_sha256=sha256(raw).hexdigest(),
                )
            )
            yield cls
        finally:
            TARGET.pop(key, None)
            if previous is not None:
                TARGET[key] = previous
            _registry.release()


def segments(raw):
    from elftools.elf.elffile import ELFFile

    elf = ELFFile(BytesIO(raw))
    if (elf.elfclass, elf.little_endian, elf["e_machine"], elf["e_type"]) != (
        32,
        True,
        "EM_ARM",
        "ET_EXEC",
    ):
        raise RigError("Expected linked Arm ELF32 / AXF")
    blocks = []
    for seg in elf.iter_segments():
        if seg["p_type"] != "PT_LOAD" or not seg["p_filesz"]:
            continue
        data = seg.data()
        if len(data) != seg["p_filesz"] or len(data) > seg["p_memsz"]:
            raise RigError("Malformed ELF segment")
        blocks.append((seg["p_paddr"], data))
    if not blocks:
        raise RigError("No loadable data")
    return sorted(blocks)


def region_at(target, address):
    return target.memory_map.get_region_for_address(
        address, target.selected_core.node_name
    )


def check_blocks(target, blocks):
    previous = 0
    for address, data in blocks:
        end = address + len(data)
        if address < previous or end > 2**32:
            raise RigError("Overlapping or invalid load addresses")
        previous = end
        while address < end:
            region = region_at(target, address)
            if (
                not region
                or not region.is_flash
                or region.flm is None
                or region.flash is None
            ):
                raise RigError(f"No DFP Flash algorithm at {address:#x}")
            address = region.end + 1


def program(session, pack_class, path, identity, log):
    from pyocd.flash.loader import MemoryLoader

    target = session.target
    if pack_class is None or type(target) is not pack_class:
        raise RigError("Programming requires the selected local DFP")
    if not isinstance(identity, dict) or set(identity) != {"address", "mask", "value"}:
        raise RigError("Configure silicon ID address, mask and value")
    address, mask, value = (
        int(str(identity[k]), 0) for k in ("address", "mask", "value")
    )
    if not (
        0 <= address <= 0xFFFFFFFC
        and address % 4 == 0
        and 0 < mask <= 0xFFFFFFFF
        and value & mask == value
    ):
        raise RigError("Invalid silicon ID check")
    raw = Path(path).read_bytes()
    blocks = segments(raw)
    check_blocks(target, blocks)
    observed = target.read_memory(address, transfer_size=32)
    if observed & mask != value:
        raise RigError(f"MCU ID mismatch: {observed:#x}")
    log(
        dict(
            op="flash.begin",
            silicon_id=hex(observed),
            elf=str(path),
            sha256=sha256(raw).hexdigest(),
            segments=[(hex(a), len(b)) for a, b in blocks],
        )
    )
    loader = MemoryLoader(
        session, chip_erase="sector", keep_unwritten=True, trust_crc=False
    )
    for base, data in blocks:
        loader.add_data(base, list(data))
    target.halt()
    loader.commit()
    target.reset_and_halt()
    for base, data in blocks:
        for i in range(0, len(data), 4096):
            expected = data[i : i + 4096]
            if bytes(target.read_memory_block8(base + i, len(expected))) != expected:
                raise RigError(f"Flash verify failed in block at {base + i:#x}")
    log(dict(op="flash.verified", bytes=sum(len(b) for _, b in blocks)))
    target.resume()


if __name__ == "__main__":
    from pyocd.target.pack.cmsis_pack import CmsisPack

    parser = argparse.ArgumentParser(
        description="List device names in a local CMSIS-Pack without a probe"
    )
    parser.add_argument("pack")
    for device in CmsisPack(parser.parse_args().pack).devices:
        print(device.part_number)
