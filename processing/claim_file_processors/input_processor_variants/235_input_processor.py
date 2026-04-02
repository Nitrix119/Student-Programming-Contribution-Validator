import os
from pathlib import Path
import pandas as pd
import logging

from processing.claim_file_processors.input_processor import InputProcessorCore


class CS235InputProcessor(InputProcessorCore, content_type="CS235"):
    permitted_types = ['.xlsx']
    def __init__(self, **kwargs):
        super().__init__()

    def process(self, path:os.PathLike) -> pd.DataFrame:
        result_df = pd.DataFrame({
            'upi': [],
            'claims_str': [],
        })

        path = Path(path)

        if not path.suffix in self.permitted_types:
            raise Exception(f'InputProcessorCore variant {self.__class__.__name__} '
                            f'expected to process an xlsx file, the path provided was not one')

        work_done_criterion = "Please specify what things were YOU (or the teammate you are evaluating) responsible for in this assignment."

        reviews_df = pd.read_excel(path, sheet_name='Reviews')
        for student_email in reviews_df['Student email'].unique():
            if not pd.isnull(student_email):
                upi = student_email.split('@')[0]

                rows_for_student = reviews_df[reviews_df['Student email'] == student_email]

                try:
                    student_name = rows_for_student.iloc[0]['Student name']
                    self_feedback = rows_for_student[rows_for_student['Reviewed work of student name'] == student_name]

                    try:
                        self_claimed_work_done = self_feedback[self_feedback['Criterion'] == work_done_criterion].iloc[0]['Review']
                        new_entry = pd.DataFrame({'upi': [upi], 'claims_str': [self_claimed_work_done]})
                        result_df = pd.concat([result_df, new_entry], ignore_index=True)

                    except (KeyError, IndexError) as e:
                        logging.error(f"CS235InputProcessor caught {e.__class__.__name__}: {e}")
                        logging.info(f"Unable to find any feedback relating to own work done for student with email {student_email}. Skipping.")


                except (KeyError, IndexError) as e:
                    logging.error(f"CS235InputProcessor caught {e.__class__.__name__}: {e}")
                    logging.info(f"Missing student name for student with email {student_email}. Skipping.")

        return result_df

if __name__ == '__main__':
    path_to_feedback = Path(r"C:\Users\logan\Downloads\Final Group Evaluation Form 1 - Analytics.xlsx")

    processor = CS235InputProcessor()
    processed_journals = processor.process(path_to_feedback)

    for k, v in processed_journals.items():
        print(f"{k}: {v}")
