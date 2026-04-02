import pandas as pd
from scipy import stats
import matplotlib.pyplot as plt
import numpy as np
import collections, os

from processing.parsing import JournalParser


def parse_journals_in_directories(base_path):
    """Iterates through all files in specified subdirectories, and returns an array of all located contents found by JournalParser"""
    journal_strings = []

    for root, _, files in os.walk(base_path):
        for file_name in files:
            file_path = os.path.join(root, file_name)
            if os.path.splitext(file_path)[1] in [".docx", ".pdf"]:
                try:
                    journal_strings.append(JournalParser.parse(file_path))
                except:
                    pass

    return journal_strings


class JournalStatistics:
    def __init__(self, data_source):
        if os.path.isdir(data_source):
            journal_strings = parse_journals_in_directories(data_source)
            self.journal_text_df = pd.DataFrame(journal_strings, columns=['raw_text'])
        else:
            self.journal_text_df = pd.read_csv(data_source, index_col=0)

        self.lengths = []
        self.word_counts = collections.Counter()

        for i, row in self.journal_text_df.iterrows():
            # Lowercase for all text
            words = row['raw_text'].lower().split()
            self.lengths.append(len(words))
            self.word_counts.update(words)

        # -- Length Counting --
        # Fit a normal distribution (adjust as needed)
        self.mu, self.sigma = stats.norm.fit(self.lengths)

        # -- Word Distribution --
        self.total_words = sum(self.word_counts.values())

    # TODO: Check vocabulary size - Anna assumes ~2000 (but hard to say for sure)
    # TODO: Length of journals per task. Can length predict which task (or specifically no work?)

    def sanity_check(self):
        # -- Sanity Check --
        # Plot the distribution to sanity check
        plt.hist(self.lengths, bins=20, edgecolor="black")
        plt.xlabel("Word Count")
        plt.ylabel("Frequency")
        plt.title("Distribution of Journal Lengths")
        plt.show()

    def length_plot(self):
        # Generate x values for the fitted curve
        x = np.linspace(min(self.lengths), max(self.lengths), 100)
        pdf = stats.norm.pdf(x, self.mu, self.sigma)  # Compute PDF of the fitted distribution

        # Plot histogram
        plt.hist(self.lengths, bins=20, density=True, alpha=0.6, color="b", edgecolor="black", label="Journal Lengths")

        # Plot fitted model
        plt.plot(x, pdf, "r-", lw=2, label=f"Fitted Normal Distribution\nμ={self.mu:.2f}, σ={self.sigma:.2f}")

        # Labels and legend
        plt.xlabel("Word Count")
        plt.ylabel("Density")
        plt.title("Journal Length Distribution with Fitted Model")
        plt.legend()

        plt.show()

    def new_length(self):
        return int(np.random.normal(self.mu, self.sigma))


    def word_distribution_tuples(self, n):
        word_probs = {word: count / self.total_words for word, count in self.word_counts.items()}

        sorted_word_probs = [(k, round(v, 5)) for k, v in reversed(sorted(word_probs.items(), key=lambda item: item[1]))]

        return sorted_word_probs[:n]  # Gives probability distribution of words

    def word_distribution_dict(self):
        word_probs = {word: count / self.total_words for word, count in self.word_counts.items()}

        sorted_word_probs = {k:v for k, v in reversed(sorted(word_probs.items(), key=lambda item: item[1]))}

        return sorted_word_probs

    def compare_distributions(self, other, n):
        dist1 = self.word_distribution_dict()
        dist2 = other.word_distribution_dict()

    def compare_lengths_plot(self, other):
        plt.hist(self.lengths, bins=20, density=True, alpha=0.6, color="b", edgecolor="black", label="Real")
        plt.hist(other.lengths, bins=20, density=True, alpha=0.6, color="r", edgecolor="black", label="Synthetic")

        # Labels and legend
        plt.xlabel("Word Count")
        plt.ylabel("Density")
        plt.title("Journal Length Distribution with Fitted Model")
        plt.legend()

        plt.show()

if __name__ == '__main__':
    j1 = JournalStatistics(r"E:\HonorsResearchData\2024_s1")
    j2 = JournalStatistics(r"E:\HonorsResearchData\annotations\synthetic\1_class\journals_artificial_backendfeatures.csv")

    dist1 = j1.word_distribution_dict()
    dist2 = j2.word_distribution_dict()

    for i in range(0, 15):
        n_words = 30
        start_pos = n_words * i
        words = list(dist1.keys())[start_pos:start_pos + n_words]
        probs1 = [dist1[word] for word in words]
        probs2 = [dist2[word] if word in dist2 else 0 for word in words]

        plt.figure(figsize=(10, 5))
        plt.bar(words, probs1, alpha=0.6, color="b", label="Real")
        plt.bar(words, probs2, alpha=0.6, color="r", label="Synthetic")
        plt.legend()

        # Add labels and title
        plt.xlabel("Words")
        plt.ylabel("Probability")
        plt.title(f"Word Probability Bar Chart ({start_pos+1} to {start_pos + n_words})")

        plt.xticks(rotation=70)
        plt.subplots_adjust(bottom=0.3)  # Increase bottom margin for longer words

        # Show the plot
        plt.show()
        plt.close()

