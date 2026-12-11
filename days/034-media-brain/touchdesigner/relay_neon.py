"""Timestamp a local Neon bridge OSC stream for Day 34 without a model relay."""
import argparse
import socket
from time import monotonic_ns

from neon_osc import timestamp_neon_bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-port", type=int, default=9035)
    parser.add_argument("--output-port", type=int, default=9034)
    args = parser.parse_args()
    ports = (args.input_port, args.output_port)
    if any(not 1 <= port <= 65535 for port in ports) or len(set(ports)) != 2:
        parser.error("Use two distinct ports in the range 1–65535.")

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as relay:
        relay.bind(("127.0.0.1", args.input_port))
        print(f"Timestamping local Neon OSC from {args.input_port} to {args.output_port}.", flush=True)
        try:
            while True:
                packet, _ = relay.recvfrom(65535)
                received = monotonic_ns()
                if packet.startswith(b"#bundle\0") and 16 <= len(packet) <= 65495:
                    stamp = timestamp_neon_bundle(packet, received)
                    relay.sendto(stamp, ("127.0.0.1", args.output_port))
        except KeyboardInterrupt:
            return


if __name__ == "__main__":
    main()
