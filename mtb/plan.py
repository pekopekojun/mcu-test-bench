"""Target-specific settings, shared TP setup and diagnostics."""

import json
from copy import deepcopy
from pathlib import Path
from time import monotonic, sleep

from .bench import RigError

from .sources import bounded, integer


def configure(profile, path, hardware, flash):
    profile = deepcopy(profile)
    settings = json.loads(Path(path).read_text(encoding="utf-8-sig")) if path else {}
    probe_keys = {"target", "elf", "svd", "pack", "identity"}
    common = {"signals", "pico_pins", "settle_ms", "read_dut_version"}
    controls = {
        "reset_before",
        "resume_after",
        "failure_variables",
        "failure_registers",
    }
    _validate_settings(settings, common | probe_keys | controls)
    for device in profile["devices"].values():
        if "allow_flash" in device:
            raise RigError("Use --flash-fw to enable programming, never a rig file")
    if "pico_pins" in settings:
        from .pico_io import ANALOG, DIGITAL

        pins = settings["pico_pins"]
        if not isinstance(pins, dict) or any(
            type(n) is not int or n not in DIGITAL + ANALOG for n in pins.values()
        ):
            raise RigError("Invalid Pico pins")
        for device in profile["devices"].values():
            if device["driver"] in ("pico", "sim", "sim_pico"):
                device["pins"] = pins
    debug = profile["roles"].get("debug")
    needs_debug = (
        flash
        or bool(settings.keys() & probe_keys)
        or any(settings.get(key) for key in controls)
    )
    if hardware and needs_debug and not debug:
        raise RigError("Select a debug probe in the rig")
    if flash and not hardware:
        raise RigError("Flashing requires --hardware")
    if hardware and debug:
        config = profile["devices"][debug]
        config.update({k: settings[k] for k in probe_keys & settings.keys()})
        if flash:
            if config["driver"] not in ("cmsisdap", "jlink") or not all(
                config.get(k) for k in ("elf", "pack", "target", "identity")
            ):
                raise RigError("--flash-fw requires target, pack, identity and elf")
            config["allow_flash"] = True
    return profile, settings


def wait_until(*, condition, timeout_ms, interval_ms=10, description):
    from .expectations import record_wait

    bounded(timeout_ms, 0.001, 3600000)
    bounded(interval_ms, 0.001, 3600000)
    start = monotonic()
    deadline = start + timeout_ms / 1000
    while True:
        ready = bool(condition())
        now = monotonic()
        if ready or now >= deadline:
            break
        sleep(min(interval_ms / 1000, deadline - now))
        if monotonic() > deadline:
            break
    elapsed = (monotonic() - start) * 1000
    ok = ready and now <= deadline
    record_wait(description, elapsed, timeout_ms, ok)
    if not ok:
        raise AssertionError(f"{description}: timed out after {elapsed:.3f} ms")
    return elapsed


def snapshot(lab, settings, folder, reason):
    """Best effort. Never start a new capture or halt the CPU here."""
    result = {"reason": reason, "errors": {}}

    def collect(key, fn):
        try:
            result[key] = fn()
        except Exception as exc:
            result["errors"][key] = str(exc)

    if lab:
        for role in ("scope", "logic"):
            port = lab._providers.get(role)
            if port is not None and port.last is not None:
                name = "failure_" + role
                collect(name, lambda: port.last.save(folder, name) or name + ".png")
        if "debug" in lab._providers:
            if hasattr(lab.debug, "target") and getattr(
                lab.debug.target, "is_halted", None
            ):
                collect(
                    "core",
                    lambda: (
                        lab.debug.fault_context()
                        if lab.debug.target.is_halted()
                        else "running"
                    ),
                )
            for name in settings.get("failure_variables", []):
                collect("variable." + name, lambda: lab.debug.read_variable(name))
            for name in settings.get("failure_registers", []):
                collect("register." + name, lambda: lab.debug.read_register(name))
        if "power" in lab._providers:
            collect("voltage_after_failure_v", lab.power.measure_voltage_v)
    (folder / "failure.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _validate_settings(settings, allowed):
    if not isinstance(settings, dict) or settings.keys() - allowed:
        raise RigError("Unknown target setting")
    for key in ("reset_before", "resume_after", "read_dut_version"):
        if key in settings and type(settings[key]) is not bool:
            raise RigError(f"{key} must be boolean")
    integer(settings.get("settle_ms", 0), 0, 60000)
    if not isinstance(settings.get("signals", {}), dict):
        raise RigError("Expected a signal name to channel mapping")
    for line in settings.get("signals", {}).values():
        integer(line, 0, 15)
    for key in ("failure_variables", "failure_registers"):
        values = settings.get(key, [])
        if not isinstance(values, list) or not all(
            isinstance(v, str) and v for v in values
        ):
            raise RigError(f"Expected string list for {key}")
