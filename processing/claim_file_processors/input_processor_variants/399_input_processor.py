import os
from pathlib import Path
import pandas as pd
import logging

from ..input_processor import InputProcessorCore
from processing.journal_parsing.journal_parser import JournalParser
from processing.git_collection.git_utils import split_journal_file_name


class CS399InputProcessor(InputProcessorCore, content_type="CS399"):
    permitted_types = ['.docx', '.pdf']
    def __init__(self, **kwargs):
        super().__init__()

        if 'canvas_roster' in kwargs:
            canvas_roster_path = Path(kwargs['canvas_roster'])
            if canvas_roster_path.suffix == '.csv':
                self.canvas_roster = pd.read_csv(kwargs['canvas_roster'])
            elif canvas_roster_path.suffix == '.xlsx':
                self.canvas_roster = pd.read_excel(kwargs['canvas_roster'])
            else:
                raise Exception(f'InputProcessorCore variant {self.__class__.__name__} '
                                f'called with canvas roster file of unsupported format {canvas_roster_path.suffix}')
        else:
            raise Exception(f'InputProcessorCore variant {self.__class__.__name__} '
                            f'called with no canvas_roster in kwargs,')

    def process(self, path:os.PathLike) -> pd.DataFrame:
        result_df = pd.DataFrame({
            'upi' : [],
            'claims_str' : [],
        })

        path = Path(path)

        if not os.path.isdir(path):
            raise Exception(f'InputProcessorCore variant {self.__class__.__name__} '
                            f'expected to process a directory, the path provided was not one')

        for file in path.iterdir():
            super().validate_file_type(file)
            student, canvas_id, epoch, original_filename = split_journal_file_name(file.stem)

            try:
                canvas_roster_match = self.canvas_roster.loc[self.canvas_roster['Canvas User ID'] == int(canvas_id)].iloc[0]
                upi = canvas_roster_match['UoA Username']

                try:
                    journal_contents = JournalParser.parse(file)
                    new_entry = pd.DataFrame({'upi': [upi], 'claims_str': [journal_contents]})
                    result_df = pd.concat([result_df, new_entry], ignore_index=True)

                except Exception as e:
                    logging.error(f"CS399InputProcessor caught {e.__class__.__name__}: {e}")
                    logging.info(f"Unable to read {file}. Skipping.")

            except (KeyError, IndexError) as e:
                logging.error(f"CS399InputProcessor caught {e.__class__.__name__}: {e}")
                logging.info(f"Cannot find student with canvas id {canvas_id} in canvas roster file. Skipping.")

        return result_df

if __name__ == '__main__':
    path_to_journals = Path(r"C:\Users\logan\Downloads\testing data\journal_4")
    path_to_canvas_roster = Path(r"C:\Users\logan\Downloads\testing data\2024s1_canvas_roster.xlsx")

    processor = CS399InputProcessor(canvas_roster=path_to_canvas_roster)
    processed_journals = processor.process(path_to_journals)

    print(processed_journals.keys())
