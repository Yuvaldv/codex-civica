CONTROLS = {n: bytes([n]).decode("cp1252", "ignore") for n in range(0x80, 0xA0) if bytes([n]).decode("cp1252", "ignore")}


def signs(text: str) -> str:
    """Quotation marks and dashes that a source wrote with their Windows numbers, which are invisible control characters elsewhere."""
    return text.translate(CONTROLS)
