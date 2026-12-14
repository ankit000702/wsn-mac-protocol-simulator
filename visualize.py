#!/usr/bin/env python3
"""Create comparison charts from results/results.json."""
import json
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np

data = json.loads(Path("results/results.json").read_text())
results = data["results"]
labels = ["CSMA/CA", "S-MAC"]
keys = [
    ("throughput_kbps", "Throughput (kbps)"),
    ("average_latency_ms", "Average latency (ms)"),
    ("packet_delivery_ratio", "Packet delivery ratio"),
    ("average_energy_per_node_j", "Average energy per node (J)")
]
Path("results").mkdir(exist_ok=True)
for key, title in keys:
    values = [results["csma"][key], results["smac"][key]]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    bars = ax.bar(labels, values)
    ax.set_title(title + " — CSMA/CA vs S-MAC")
    ax.set_ylabel(title)
    ax.grid(axis="y", alpha=0.25)
    for bar, value in zip(bars, values):
        label = f"{value:.4f}" if abs(value) < 1 else f"{value:.2f}"
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height(), label,
                ha="center", va="bottom")
    fig.tight_layout()
    filename = "results/" + key + ".png"
    fig.savefig(filename, dpi=160)
    plt.close(fig)
    print("Created", filename)
