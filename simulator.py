#!/usr/bin/env python3
"""
Discrete-event WSN MAC simulator:
- Baseline: unslotted CSMA/CA (always-on channel access)
- Proposed: simplified S-MAC with synchronized periodic listen/sleep duty cycling

The simulator uses a discrete slot event queue. Packet generation, backoff expiry,
transmission outcomes, retries, and delivery are represented as scheduled events.
This is an educational abstraction, not a bit-accurate IEEE 802.15.4 implementation.
"""
from __future__ import annotations
import argparse
import heapq
import json
import math
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple

@dataclass
class Config:
    nodes: int = 24
    duration_s: float = 120.0
    packet_interval_s: float = 5.0
    slot_s: float = 0.01
    packet_airtime_s: float = 0.04
    duty_cycle: float = 0.20
    listen_period_s: float = 1.0
    max_retries: int = 4
    cw_min: int = 2
    cw_max: int = 32
    seed: int = 7
    payload_bytes: int = 64
    # Simplified energy model (joules)
    tx_w: float = 0.052
    rx_w: float = 0.059
    idle_w: float = 0.010
    sleep_w: float = 0.00005

@dataclass
class Packet:
    node: int
    created: float
    seq: int
    retries: int = 0

@dataclass
class NodeStats:
    generated: int = 0
    delivered: int = 0
    dropped: int = 0
    tx_attempts: int = 0
    collisions: int = 0
    energy_j: float = 0.0
    delays: List[float] = field(default_factory=list)

class Simulator:
    def __init__(self, cfg: Config, mode: str):
        if mode not in ("csma", "smac"):
            raise ValueError("mode must be 'csma' or 'smac'")
        self.cfg, self.mode = cfg, mode
        self.rng = random.Random(cfg.seed)
        self.stats = [NodeStats() for _ in range(cfg.nodes)]
        self.events: List[Tuple[float, int, str, object]] = []
        self.counter = 0
        self.pending: Dict[int, List[Packet]] = {i: [] for i in range(cfg.nodes)}
        self.ready: Dict[int, List[Tuple[float, Packet]]] = {i: [] for i in range(cfg.nodes)}
        self.slot = cfg.slot_s
        self.air_slots = max(1, math.ceil(cfg.packet_airtime_s / cfg.slot_s))
        self.total_delivered_bytes = 0
        self.total_collisions = 0
        self._schedule_generations()

    def push(self, t: float, kind: str, data: object):
        self.counter += 1
        heapq.heappush(self.events, (t, self.counter, kind, data))

    def _schedule_generations(self):
        # Stagger generation phases to avoid an artificial synchronized burst.
        for node in range(self.cfg.nodes):
            phase = self.rng.random() * self.cfg.packet_interval_s
            t = phase
            seq = 0
            while t < self.cfg.duration_s:
                self.push(t, "generate", (node, seq))
                t += self.cfg.packet_interval_s
                seq += 1

    def _is_awake(self, node: int, t: float) -> bool:
        if self.mode == "csma":
            return True
        period = self.cfg.listen_period_s
        active = period * self.cfg.duty_cycle
        return (t % period) < active

    def _next_awake_time(self, t: float) -> float:
        if self.mode == "csma":
            return t
        period = self.cfg.listen_period_s
        active = period * self.cfg.duty_cycle
        phase = t % period
        if phase < active:
            return t
        return t + (period - phase)

    def _schedule_attempt(self, node: int, packet: Packet, now: float):
        backoff_slots = self.rng.randint(self.cfg.cw_min, self.cfg.cw_max)
        t = self._next_awake_time(now) + backoff_slots * self.slot
        self.push(t, "attempt", (node, packet))

    def run(self):
        while self.events:
            t, _, kind, data = heapq.heappop(self.events)
            if t >= self.cfg.duration_s:
                break
            if kind == "generate":
                node, seq = data
                packet = Packet(node=node, created=t, seq=seq)
                self.stats[node].generated += 1
                self.pending[node].append(packet)
                self._schedule_attempt(node, packet, t)
            elif kind == "attempt":
                node, packet = data
                # Ignore stale attempt events for packets already delivered/dropped.
                if packet not in self.pending[node]:
                    continue
                if not self._is_awake(node, t):
                    self._schedule_attempt(node, packet, t)
                    continue
                # Gather all attempts falling in this slot. Same-slot attempts collide.
                contenders = [(node, packet)]
                while self.events and self.events[0][0] < t + self.slot * 0.5:
                    et, _, ek, ed = heapq.heappop(self.events)
                    if ek == "attempt":
                        enode, ep = ed
                        if ep in self.pending[enode] and self._is_awake(enode, et):
                            contenders.append((enode, ep))
                        elif ep in self.pending[enode]:
                            self._schedule_attempt(enode, ep, et)
                    else:
                        heapq.heappush(self.events, (et, self.counter + 1, ek, ed))
                        self.counter += 1
                        break
                # Deduplicate retries/duplicate event entries by node+packet identity.
                unique = {}
                for n, p in contenders:
                    unique[(n, p.seq)] = (n, p)
                contenders = list(unique.values())
                if len(contenders) == 1:
                    n, p = contenders[0]
                    st = self.stats[n]
                    st.tx_attempts += 1
                    st.energy_j += self.cfg.tx_w * self.cfg.packet_airtime_s
                    # A successful packet is delivered to the sink; include a small
                    # propagation/processing component in end-to-end delay.
                    st.delivered += 1
                    st.delays.append(max(0.0, t + self.cfg.packet_airtime_s - p.created))
                    self.total_delivered_bytes += self.cfg.payload_bytes
                    self.pending[n].remove(p)
                    # Receiver/sink energy is excluded from per-sensor-node energy.
                else:
                    self.total_collisions += 1
                    for n, p in contenders:
                        st = self.stats[n]
                        st.tx_attempts += 1
                        st.collisions += 1
                        st.energy_j += self.cfg.tx_w * self.cfg.packet_airtime_s
                        p.retries += 1
                        if p.retries > self.cfg.max_retries:
                            st.dropped += 1
                            if p in self.pending[n]:
                                self.pending[n].remove(p)
                        else:
                            # Exponential contention window after collision.
                            old_min, old_max = self.cfg.cw_min, self.cfg.cw_max
                            self.cfg.cw_min = min(old_max, max(2, old_min * 2))
                            self.cfg.cw_max = min(128, max(old_min + 1, old_max * 2))
                            self._schedule_attempt(n, p, t + self.slot * self.air_slots)
                            self.cfg.cw_min, self.cfg.cw_max = old_min, old_max

        self._account_listening_energy()
        return self.summary()

    def _account_listening_energy(self):
        # Approximate listening/sleep energy over the whole run. S-MAC spends only
        # duty_cycle in active listening; baseline CSMA listens continuously.
        for st in self.stats:
            if self.mode == "smac":
                awake = self.cfg.duration_s * self.cfg.duty_cycle
                asleep = self.cfg.duration_s - awake
            else:
                awake, asleep = self.cfg.duration_s, 0.0
            st.energy_j += awake * self.cfg.idle_w + asleep * self.cfg.sleep_w

    def summary(self):
        generated = sum(s.generated for s in self.stats)
        delivered = sum(s.delivered for s in self.stats)
        dropped = sum(s.dropped for s in self.stats)
        delays = [d for s in self.stats for d in s.delays]
        total_energy = sum(s.energy_j for s in self.stats)
        duration = self.cfg.duration_s
        return {
            "mode": self.mode,
            "nodes": self.cfg.nodes,
            "duration_s": duration,
            "generated_packets": generated,
            "delivered_packets": delivered,
            "dropped_packets": dropped,
            "packet_delivery_ratio": delivered / generated if generated else 0.0,
            "throughput_kbps": (self.total_delivered_bytes * 8 / 1000) / duration,
            "average_latency_ms": (sum(delays) / len(delays) * 1000) if delays else 0.0,
            "total_energy_j": total_energy,
            "average_energy_per_node_j": total_energy / self.cfg.nodes,
            "collisions": self.total_collisions,
            "per_node": [
                {
                    "node": i,
                    "generated": s.generated,
                    "delivered": s.delivered,
                    "dropped": s.dropped,
                    "collisions": s.collisions,
                    "energy_j": round(s.energy_j, 6),
                    "average_latency_ms": round(sum(s.delays) / len(s.delays) * 1000, 3) if s.delays else 0.0
                } for i, s in enumerate(self.stats)
            ]
        }

def run_comparison(cfg: Config):
    # Independent instances use the same seed to make traffic patterns comparable.
    results = {}
    for mode in ("csma", "smac"):
        results[mode] = Simulator(Config(**cfg.__dict__), mode).run()
    return results

def main():
    parser = argparse.ArgumentParser(description="WSN MAC protocol simulator")
    parser.add_argument("--nodes", type=int, default=24)
    parser.add_argument("--duration", type=float, default=120)
    parser.add_argument("--interval", type=float, default=5)
    parser.add_argument("--duty-cycle", type=float, default=0.20)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--output", default="results/results.json")
    args = parser.parse_args()
    cfg = Config(nodes=args.nodes, duration_s=args.duration,
                 packet_interval_s=args.interval, duty_cycle=args.duty_cycle,
                 seed=args.seed)
    if cfg.nodes < 20:
        parser.error("Use at least 20 nodes as required by the project.")
    results = run_comparison(cfg)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps({"parameters": cfg.__dict__, "results": results}, indent=2))
    print("\nWSN MAC SIMULATION RESULTS")
    print("=" * 58)
    for mode, r in results.items():
        print(f"\n{mode.upper()}")
        print(f"  Throughput:             {r['throughput_kbps']:.4f} kbps")
        print(f"  Average latency:        {r['average_latency_ms']:.3f} ms")
        print(f"  Packet delivery ratio:  {r['packet_delivery_ratio']:.2%}")
        print(f"  Avg energy/node:        {r['average_energy_per_node_j']:.4f} J")
        print(f"  Collisions:             {r['collisions']}")
    print(f"\nSaved detailed results to: {args.output}")

if __name__ == "__main__":
    main()
