"""Read-only fictional files for the terminal simulation. Never consult disk."""
from types import MappingProxyType

FILES = MappingProxyType({
    "Falcon/README.md": (
        "# Falcon\n"
        "A fictional 8-bit processor. The ALU adds two unsigned bytes.\n"
        "Example: 255 + 1 returns a low byte of 0 and a carry of 1."
    ),
    "Falcon/src/alu.py": (
        "def add8(a, b):\n"
        '    """Return the low byte and carry for two unsigned bytes."""\n'
        "    total = a + b\n"
        "    return total & 0xFF, int(total > 255)"
    ),
})
