import time
import sys

if __name__ == '__main__':
    if len(sys.argv) == 2:
        journal_path = sys.argv[1]

        print("Initializing...")
        # Delayed imports to only run if the right number arguments are provided
        # These imports are slow, so running them immediately causes a pause before informing the user of correct usage
        from classification.journal_classification.ollama_classifier import OllamaClassifier
        from processing.journal_parsing.journal_parser import JournalParser

        # Readying classifier
        classifier = OllamaClassifier()

        # Readying journal contents
        # journal_path = r"E:\HonorsResearchData\2024_s1\journal_3\completed\comeradam_243070_12896998_acom884 Journal.docx"
        journal_contents = JournalParser.parse(journal_path)
        journal_contents = f'Classify this journal: """\n{journal_contents}\n"""'


        start_time = time.time()
        print("Prompting...")

        classification = classifier.prompt_model_for_journal(journal_contents)
        print(classification)


        end_time = time.time()
        print(f"Done in: {end_time - start_time}")

    else:
        print("Incorrect usage. Try: classify_journal [JOURNAL_PATH]")