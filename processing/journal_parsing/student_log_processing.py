from pathlib import Path
import re
import pandas as pd


class LogProcessingFailure(Exception):
    def __init__(self, message):
        super().__init__(message)


class StudentLogProcessor:
    def __init__(self, input_directory, output_path):
        self.input_directory = Path(input_directory)
        self.output_path = Path(output_path)

        results_table_columns = ["name", "upi", "journal_file", "team", "num_commits",
                                 "num_skipped_commits", "total", "validated", "partially_validated", "not_validated"]
        self.results_table = pd.DataFrame({col: [] for col in results_table_columns})

        self.logs_seen = []

        self.claims_pattern = r"%BEGIN%(.*?)%END%"
        self.student_details_pattern = r"%STUDENT_INFO%(.*?)%/STUDENT_INFO%"
        self.num_commits_pattern = r"Found (\d+) commits in the stated timeframe"
        self.journal_file_pattern = r"Reading journal file at: (.*?)\n"

    def process(self):
        new_entries = []
        for file in self.input_directory.iterdir():
            if file.suffix == '.log' and file.name != 'main.log' and file.name not in self.logs_seen:
                with open(file, 'r', encoding='utf-8') as f:
                    contents = f.read()

                claim_results = self.get_claim_details(contents)
                student_details = self.get_student_details(contents)
                num_commits = self.get_num_commits(contents)
                journal_file_name = self.get_journal_file_name(contents)

                entry = pd.DataFrame([{
                    "name" : student_details.get('display_name', 'null'),
                    "upi" : student_details.get('uuid', 'null'),
                    "journal_file" : journal_file_name,
                    "team" : student_details.get('team_name', 'null'),
                    "num_commits" : num_commits,
                    "total" : int(claim_results.get('Total', -1)),
                    "validated" : int(claim_results.get('Validated', -1)),
                    "partially_validated": int(claim_results.get('Partially Validated', -1)),
                    "not_validated" : int(claim_results.get('Not Validated', -1)),
                }])

                self.results_table = pd.concat([self.results_table, entry], ignore_index=True)
                self.results_table.sort_index(inplace=True)
                new_entries.append(entry)

                self.logs_seen.append(file.name)

        return pd.concat(new_entries)

    def get_claim_details(self, text):
        try:
            matches = re.findall(self.claims_pattern, text, re.DOTALL)
            results_raw = matches[1].strip()
            results_list = results_raw.split('\n')
            results_dict = {x[0]: x[1].split()[0] for x in [y.split(':') for y in results_list]}
            return results_dict
        except IndexError:
            raise LogProcessingFailure("Unable to determine student claims from log")

    def get_student_details(self, text):
        # Hypothetically should not be able to fail, due to no LLM involvement in delimiters
        match = re.search(self.student_details_pattern, text, re.DOTALL)
        details_raw = match.group(1).strip()
        details_list = details_raw.split('\n')
        details_dict = {x[0]: x[1] for x in [y.split(':') for y in details_list]}
        return details_dict

    def get_num_commits(self, text):
        # Hypothetically should not be able to fail, due to no LLM involvement in delimiters
        num_commits= -1
        try:
            match = re.search(self.num_commits_pattern, text)
            num_commits = match.group(1)

        except:
            pass

        return num_commits

    def get_journal_file_name(self, text):
        # This one shouldn't be capable of failing
        match = re.search(self.journal_file_pattern, text)
        journal_file_name = match.group(1).split("/")[1]
        return journal_file_name

    def get_results_table(self):
        return self.results_table

    def to_csv(self):
        self.results_table.to_csv(self.output_path)


if __name__ == '__main__':
    processor = StudentLogProcessor(input_directory=r"E:\HonorsResearchProject\output_temp-1759762732.3034177", output_path='output_temp/results_log.csv')
    processor.process()
    print(processor.results_table)
