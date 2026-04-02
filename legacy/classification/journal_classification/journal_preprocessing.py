import pandas as pd
import re

# Credit to preprocessing steps from:
# https://medium.com/@maleeshadesilva21/preprocessing-steps-for-natural-language-processing-nlp-a-beginners-guide-d6d9bf7689c9

url_pattern = re.compile(r'https?://\S+')
non_word_whitespace_pattern = re.compile(r'[^\w\s]')
digit_pattern = re.compile(r'\d')


def preprocess(df: pd.DataFrame, verbosity=0) -> pd.DataFrame:
    if verbosity >= 1: print("Beginning preprocessing...")

    total_annotations = len(df)
    for i, row in df.iterrows():
        # Lowercase for all text
        text_lowercase = row['raw_text'].lower()

        # Remove URLs
        text_url_removed = url_pattern.sub('', text_lowercase)

        # Remove non-word and non-whitespace characters
        text_word_whitespace_only = non_word_whitespace_pattern.sub('', text_url_removed)

        # Remove digits
        text_digits_removed = digit_pattern.sub('', text_word_whitespace_only)

        # Update row and progress meter
        df.at[i, 'raw_text'] = text_digits_removed

        if verbosity >= 1: print(f"\rWorking: {i + 1}/{total_annotations}", end="")

    if verbosity >= 1: print("\nPreprocessing complete")
    return df


# Input path
annotation_path = r"E:\HonorsResearchData\annotations\journals_manual.csv"

# Output path
preprocessed_annotation_path = r"E:\HonorsResearchData\annotations\journals_manual_preprocessed.csv"


# Begin preprocessing
annotations_df = pd.read_csv(annotation_path, index_col=0)

annotations_df = preprocess(annotations_df, verbosity=1)

annotations_df.to_csv(preprocessed_annotation_path)
# End preprocessing