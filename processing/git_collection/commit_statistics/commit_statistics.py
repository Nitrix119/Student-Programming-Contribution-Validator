from collections import Counter

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

csv_path = "commits.csv"
stats_df = pd.read_csv(csv_path, index_col=0)

total = stats_df['total']

# Commits may be thousands of lines long
# We don't want the range to show from 0 to 1,000,000 lines, or we'll lose the shape at the most common ranges
bin_size=50
cap=1000

# Group values into bins
bin_counts = Counter()
for value in total:
    if value > cap:
        bin_label = f">{cap}"
    else:
        bin_start = (value // bin_size) * bin_size
        bin_end = bin_start + bin_size
        bin_label = f"{bin_start}-{bin_end}"
    bin_counts[bin_label] += 1

# Sort bins: numeric bins first, then the overflow
sorted_bins = sorted(
    (label for label in bin_counts if label != f">{cap}"),
    key=lambda x: int(x.split("-")[0])
)
if f">{cap}" in bin_counts:
    sorted_bins.append(f">{cap}")

# Prepare plotting
x_labels = sorted_bins
y_counts = [bin_counts[label] for label in x_labels]

plt.figure(figsize=(10, 6))
bars = plt.bar(x_labels, y_counts, edgecolor='black')

plt.xlabel("Lines in Commit (Total)")
plt.ylabel("Number of Occurrences")
plt.title("Frequency of Commits by Length")

plt.grid(axis='y', linestyle='--', alpha=0.7)
plt.xticks(rotation=45)

plt.tight_layout()
plt.show()

