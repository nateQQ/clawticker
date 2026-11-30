"""Lets the board find this computer without typing an IP address.

The board broadcasts the UDP packet `CLAWTICKER?` on the local network (port 8788). We answer the
sender with `CLAWTICKER 1 <http port>`; the board takes our address from the packet itself, so it is
always the one on the board's own network, even with several network cards.
"""
import socket
import threading

DISCOVERY_PORT = 8788
QUERY = b"CLAWTICKER?"


def reply_for(data, http_port):
    """The answer to one received packet, or None if it is not a ClawTicker query."""
    if data.strip() != QUERY:
        return None
    return f"CLAWTICKER 1 {http_port}".encode()


def serve(http_port, bind=("0.0.0.0", DISCOVERY_PORT)):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(bind)
    while True:
        data, addr = sock.recvfrom(64)
        answer = reply_for(data, http_port)
        if answer:
            sock.sendto(answer, addr)


def start(http_port):
    """Run the responder in the background. If the port is taken (another daemon), carry on without."""
    def run():
        try:
            serve(http_port)
        except OSError as e:
            print(f"discovery off: cannot listen on UDP {DISCOVERY_PORT}: {e}", flush=True)
    threading.Thread(target=run, daemon=True, name="discovery").start()
