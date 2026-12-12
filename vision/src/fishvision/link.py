"""Serial link to the PIC. Protocol: docs/architecture.md."""


def aim(pan: float, tilt: float) -> None:
    raise NotImplementedError


def off() -> None:
    raise NotImplementedError
