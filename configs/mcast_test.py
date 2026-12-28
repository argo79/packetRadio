#!/usr/bin/env python3
"""Test IPv4 multicast su una specifica interfaccia (es. tnc0 di tncattach in modalita' ethernet).
Uso:
  recv: mcast_test.py recv --iface tnc0 --group 239.10.10.10 --port 5000
  send: mcast_test.py send --iface tnc0 --group 239.10.10.10 --port 5000 --count 5 --interval 2
"""
import argparse, socket, struct, time

def _mreqn(group, ifindex):
    return struct.pack("=4s4si", socket.inet_aton(group), socket.inet_aton("0.0.0.0"), ifindex)

def do_recv(iface, group, port):
    ifindex = socket.if_nametoindex(iface)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, _mreqn(group, ifindex))
    s.bind(("", port))
    print(f"[recv] gruppo {group}:{port} su {iface} (ifindex {ifindex}) - Ctrl-C per uscire", flush=True)
    try:
        while True:
            data, addr = s.recvfrom(65535)
            print(f"[recv] {time.strftime('%H:%M:%S')} da {addr[0]}:{addr[1]} ({len(data)}B): {data[:80]!r}", flush=True)
    except KeyboardInterrupt:
        pass

def do_send(iface, group, port, count, interval, loop):
    ifindex = socket.if_nametoindex(iface)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, loop)
    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, _mreqn(group, ifindex))
    print(f"[send] a {group}:{port} via {iface} (ifindex {ifindex}, loop={loop})", flush=True)
    for i in range(count):
        msg = f"mcast-test {i+1}/{count} {time.strftime('%H:%M:%S')}".encode()
        s.sendto(msg, (group, port))
        print(f"[send] {i+1}/{count} inviato", flush=True)
        time.sleep(interval)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["recv", "send"])
    ap.add_argument("--iface", default="tnc0")
    ap.add_argument("--group", default="239.10.10.10")
    ap.add_argument("--port", type=int, default=5000)
    ap.add_argument("--count", type=int, default=5)
    ap.add_argument("--interval", type=float, default=2.0)
    ap.add_argument("--loop", type=int, default=0)
    a = ap.parse_args()
    if a.mode == "recv":
        do_recv(a.iface, a.group, a.port)
    else:
        do_send(a.iface, a.group, a.port, a.count, a.interval, a.loop)

if __name__ == "__main__":
    main()
