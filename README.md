# Wireless Sensor Network MAC Protocol Simulator

A Python discrete-event simulator that compares:
- **Baseline:** always-awake unslotted CSMA/CA
- **Proposed:** simplified S-MAC with synchronized periodic listen/sleep duty cycling

It models a star-topology WSN with at least 20 sensor nodes sending packets to a sink. It reports throughput, average latency, packet delivery ratio, collisions, and estimated energy per node.

## 1. Requirements

- Python 3.9+
- matplotlib
- numpy

## 2. Setup (Windows)

Open Command Prompt or VS Code terminal in this project folder:

```bash
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## 3. Run the simulation

```bash
python simulator.py
```

Default configuration:
- 24 sensor nodes
- 120 seconds simulation time
- one generated packet per node every 5 seconds (with randomized initial phase)
- 10 ms contention slot
- 40 ms packet airtime
- S-MAC duty cycle: 20%
- maximum 4 retransmissions after initial attempt
- fixed random seed: 7

You can change parameters:

```bash
python simulator.py --nodes 30 --duration 180 --interval 4 --duty-cycle 0.15 --seed 12
```

The detailed output is saved to `results/results.json`.

## 4. Generate charts

After running the simulator:

```bash
python visualize.py
```

Charts are saved in `results/`:
- throughput_kbps.png
- average_latency_ms.png
- packet_delivery_ratio.png
- average_energy_per_node_j.png

## 5. Protocol design

### Unslotted CSMA/CA baseline
A node with a packet chooses a random backoff, senses/contends for the shared channel, and attempts transmission. If multiple nodes attempt in the same contention slot, a collision is recorded and the nodes retry with a larger contention window. The baseline is always awake and therefore incurs continuous idle-listening energy.

### Simplified S-MAC
Nodes share a synchronized periodic listen/sleep schedule. Packets generated during sleep are held until the next active period. Contention and collision handling occur during active time. The active duty-cycle fraction controls listening energy. This captures S-MAC's key energy-saving idea, but is not a complete standards-conformant implementation of S-MAC.

## 6. Metrics

- **Throughput:** successfully delivered payload bits divided by simulation duration.
- **Average latency:** mean time from packet generation to successful delivery.
- **Packet delivery ratio (PDR):** delivered packets / generated packets.
- **Energy per node:** estimated transmit energy plus listening and sleep energy.
- **Collisions:** number of same-slot contention collisions.

## 7. Assumptions and limitations

This is a reproducible educational discrete-event model, not a radio-level simulator.
- Star topology: all sensor nodes can reach the sink; the sink is not energy-limited.
- A packet is delivered if exactly one node attempts in a contention slot.
- Same-slot attempts collide; capture effect, propagation loss, fading, carrier sensing thresholds, and ACK loss are omitted.
- S-MAC schedule is globally synchronized for simplicity; synchronization overhead and SYNC packet energy are omitted.
- The model uses a simplified contention/backoff abstraction. It does not implement every IEEE 802.15.4 backoff exponent, clear-channel assessment, or acknowledgment timing detail.
- Energy values are illustrative constants and should be calibrated for a real radio platform before making deployment decisions.
- Packets still queued at the end of the simulation are neither counted as delivered nor dropped.

## 8. Interpreting results

S-MAC is expected to reduce idle-listening energy because nodes sleep for part of each schedule period. The trade-off is increased latency because packets generated during sleep wait for the next active period. Throughput and PDR depend on traffic load, contention, and the selected duty cycle. A higher duty cycle generally reduces waiting time but increases listening energy.

## 9. Suggested experiments

1. Run duty cycles of 0.10, 0.20, 0.40, and 0.80.
2. Increase node count from 20 to 50.
3. Increase traffic load by reducing `--interval`.
4. Compare the energy/latency trade-off and include charts in your report.

## 10. Project structure

```text
wsn_mac_simulator/
├── simulator.py
├── visualize.py
├── requirements.txt
├── README.md
└── results/
```
