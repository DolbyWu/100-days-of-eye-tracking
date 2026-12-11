"""Decode bridge packets and carry host receipt times to a second local consumer."""
import struct


TIMESTAMPED_NEON_PREFIX = b"NE34"
NEON_RECEIPT_HEADER = struct.Struct(">4sQ")


def timestamp_neon_bundle(packet, received_ns):
    """Add the relay host's monotonic receipt time without altering the OSC payload."""
    return NEON_RECEIPT_HEADER.pack(TIMESTAMPED_NEON_PREFIX, received_ns) + packet


def untimestamp_neon_bundle(datagram):
    if not datagram.startswith(TIMESTAMPED_NEON_PREFIX):
        raise ValueError("Expected a timestamped Neon datagram")
    if len(datagram) < NEON_RECEIPT_HEADER.size + 16:
        raise ValueError("Incomplete timestamped Neon datagram")
    _, received_ns = NEON_RECEIPT_HEADER.unpack_from(datagram)
    return received_ns / 1e9, decode_bridge_bundle(datagram[NEON_RECEIPT_HEADER.size:])


def decode_bridge_bundle(packet: bytes) -> dict[str, float]:
    """Decode Day 12's immediate OSC bundle of named float32 samples."""
    if len(packet) < 16 or packet[:8] != b"#bundle\0":
        raise ValueError("Expected a Day 12 OSC bundle")
    values = {}
    offset = 16
    while offset < len(packet):
        if len(packet) - offset < 4:
            raise ValueError("Truncated OSC element length")
        size = struct.unpack_from(">I", packet, offset)[0]
        offset += 4
        end = offset + size
        if size < 12 or size % 4 or end > len(packet):
            raise ValueError("Invalid OSC element size")
        address_end = packet.find(b"\0", offset, end)
        if address_end <= offset or packet[offset] != 47:  # '/'
            raise ValueError("Invalid OSC address")
        tags = offset + ((address_end - offset + 4) // 4 * 4)
        if tags + 8 == end and packet[tags:tags + 4] == b",f\0\0":
            address = packet[offset + 1:address_end].decode("ascii")
            values[address] = struct.unpack_from(">f", packet, tags + 4)[0]
        offset = end
    return values
