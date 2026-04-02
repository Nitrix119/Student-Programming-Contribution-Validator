import os
import pathlib

import pandas as pd
from journal_parser import JournalParser

# The location to save/load the csv of annotations to
annotation_path = r"E:\HonorsResearchData\annotations\journals_manual.csv"

# The location (directory) of journal files to process
journal_path = r"E:\HonorsResearchData\personal\docx"

classes = ["backend_features", "api_databases", "bug_fix", "testing", "code_review", "ux_ui_frontend"]
annotation_dict = {tag:[] for tag in ["file_name", "student", "canvas_id", "epoch?", "journal_no", "raw_text"] + classes}

completed_files = []

# Load dataframe if we have one, otherwise make a new frame
try:
    annotations_df = pd.read_csv(annotation_path, index_col=0)
except FileNotFoundError:
    annotations_df = pd.DataFrame(annotation_dict)

def add_record(df, file_name, student, canvas_id, epoch, journal_no, text, annotations):
    # Safely add records to dataframe in accordance with maintained list of classifications
    # Sort to make sure length of frame is the first new index
    df.sort_index(inplace=True)
    df.loc[df.shape[0]] = [file_name, student, canvas_id, epoch, journal_no, text] + [annotations[col] if col in annotations else 0 for col in classes]

def annotate(df, input_file, journal_no, annotation_classes: list):
    print("-------------------------")
    print(f"Beginning new annotation - opening file at:\n\t'{input_file}'")
    os.startfile(input_file)

    raw_text = JournalParser.parse(input_file)
    annotations = {}
    for col in [col for col in classes if col in annotation_classes]:
        val = input(f"[1|0] Does the file contents fit the class '{col}'?\t> ")

        if val == "exit":
            annotations_df.to_csv(annotation_path)
            move_completed_files()
            exit()

        annotations[col] = val

    file_name = input_file.name
    file_name_fragments = file_name.split("_")
    student = file_name_fragments[0]
    canvas_id = file_name_fragments[1]
    epoch = file_name_fragments[2]

    # Caveat for  late submissions changing the format
    if canvas_id == "LATE":
        canvas_id = file_name_fragments[2]
        epoch = file_name_fragments[3]

    add_record(df, file_name, student, canvas_id, epoch, journal_no, raw_text, annotations)

    # Keep saving in case of fault
    annotations_df.to_csv(annotation_path)


def move_completed_files():
    input("Annotations done - please close all files and press return to continue")
    if not pathlib.Path(journal_path + r"/completed").is_dir():
        os.mkdir(journal_path + r"/completed")
        print("No completed directory found - creating it now")

    for file in completed_files:
        file.rename(journal_path + r"/completed/" + file.name)

    print("Annotations complete")


def main():
    # Perform annotating
    global journal_path
    journal_path = input("Please provide the path to the journal files (shift + right click -> copy as path)\n> ").replace("\"", "")
    journal_number = input("What journal number is being annotated?\n> ")

    p = pathlib.Path(journal_path).glob('*')
    # Filtering out MS Word open files by removing hidden ~$ prefixed copies
    files = [x for x in p if x.is_file() and x.stem[0] != "~"]

    for file in files:
        annotate(annotations_df, file, journal_number, classes)
        completed_files.append(file)

    annotations_df.to_csv(annotation_path)

    move_completed_files()

if __name__ == '__main__':
    main()
