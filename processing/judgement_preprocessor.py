import json

import pandas as pd
from pathlib import Path

from processing.claim_file_processors.input_processor import InputProcessorCore
from processing.git_account_matchers.github_account_matcher import GithubAccountMatcher


class JudgementPreprocessor:
    """Higher level preprocessor class to prepare data for remote processing.
    Core function is to create a generator for per-repo JSON data that included all necessary information to process.

    Important: When adding new class formats with input_processor and git_account_matcher subclasses,
    those classes will register their new subclasses automatically.
    The class format must be manually registered here, however, by defining the necessary kwargs for that format.
    The GitHub org and two dates to search between are always mandatory due to the design of the CommitSweeper tool,
    but each class format must have the expected kwargs for input file(s) specified here.
    """
    universal_kwargs = ['org', 'since', 'until']
    optional_kwargs = ['upi_whitelist']
    class_formats = {
        'CS399': ['claims_location', 'git_roster', 'canvas_roster'],
        'CS235': ['claims_location', 'git_roster']
    }
    def __init__(self, class_format=None):
        if class_format is not None and class_format not in self.class_formats:
            raise ValueError(f"Class format {class_format} is not a defined format - unable to process")

        self.class_format = class_format
        self.required_kwargs = self.universal_kwargs + JudgementPreprocessor.class_formats[self.class_format]

    def check_kwargs(self, kwargs):
        """Validate that all required kwargs are present and no unexpected ones are passed.

        Raises:
            ValueError: If no class format was set.
            Exception: If any required key is missing or an unexpected key is present.
        """
        if self.class_format is None:
            raise ValueError(f"Class format was never specified.")

        missing_kwargs = [key for key in self.required_kwargs if key not in kwargs.keys()]
        unexpected_kwargs = [key for key in kwargs.keys() if key not in self.required_kwargs and key not in self.optional_kwargs]

        if missing_kwargs:
            raise Exception(f"{len(missing_kwargs)} missing argument(s) for format {self.class_format}: {missing_kwargs}")
        if unexpected_kwargs:
            raise Exception(f"{len(unexpected_kwargs)} unexpected keyword argument(s) for format {self.class_format}: {unexpected_kwargs}")


    def build_student_data_table(self, kwargs):
        """Build a DataFrame mapping each student to their claims, GitHub account, and repo.

        Uses the format-specific InputProcessorCore variant to extract student claims,
        then the GithubAccountMatcher variant to look up each student's GitHub username
        and team name from the git roster. Finally, maps each GitHub username to the
        repository they belong to within the organisation.

        Returns:
            DataFrame with columns including 'upi', 'claims_str', 'github_username',
            'github_team_name', 'formal_repo_name', 'github_org', 'since_date', 'until_date'.
        """
        claim_processor = InputProcessorCore.variant_for(self.class_format)(**kwargs)
        upis_claims_dict = claim_processor.process(path=kwargs['claims_location'])
        student_data_table = pd.DataFrame.from_dict(upis_claims_dict)

        account_matcher = GithubAccountMatcher.variant_for(self.class_format)(**kwargs)

        # Add GitHub usernames and team names to table by searching git roster
        for idx, row in student_data_table.iterrows():
            github_username_value, github_team_name = account_matcher.account_details_from_upi(row['upi'])
            student_data_table.loc[idx, 'github_username'] = github_username_value
            student_data_table.loc[idx, 'github_team_name'] = github_team_name

        # Add repos to table by searching each repo for account names and checking who they are in the table
        for github_username, repo_name in account_matcher.accounts_per_repo_in_org(org=kwargs['org']).items():
            student_data_table.loc[student_data_table['github_username'] == github_username, 'formal_repo_name'] = repo_name

        # Add useful information to every row for convenience and flexibility
        for idx, row in student_data_table.iterrows():
            student_data_table.loc[idx, 'github_org'] = kwargs['org']
            student_data_table.loc[idx, 'since_date'] = kwargs['since']
            student_data_table.loc[idx, 'until_date'] = kwargs['until']

        return student_data_table

    def get_repos_as_json(self, **kwargs):
        """Validate inputs, build the student data table, and yield per-repo JSON payloads.

        Groups the student data table by repository and yields one (repo_name, json_str)
        pair per repo. The JSON is records-oriented and contains all columns needed by
        JudgementRemoteProcessor. Applies UPI filtering before grouping if a
        `upi_whitelist` is provided.

        Yields:
            Tuples of (repo_name: str, repo_json: str) for each repository.
        """
        self.check_kwargs(kwargs)

        student_data_table = self.build_student_data_table(kwargs)

        if 'upi_whitelist' in kwargs:
            upi_whitelist = kwargs['upi_whitelist']
            if upi_whitelist is not None:
                student_data_table = student_data_table[student_data_table['upi'].isin(upi_whitelist)]

        repos_groups = student_data_table.groupby('formal_repo_name')
        for _, group in repos_groups:
            yield group['formal_repo_name'].iloc[0], group.to_json(orient='records')


if __name__ == '__main__':
    path_to_journals = Path(r"C:\Users\GGPC\Downloads\testing data\journal_4")
    path_to_canvas_roster = Path(r"C:\Users\GGPC\Downloads\testing data\2024s1_canvas_roster.xlsx")
    path_to_git_roster = Path(r"C:\Users\GGPC\Downloads\testing data\2024s1_git_roster.csv")

    claims_235 = r"E:\HonorsResearchData\cs235\Final Group Evaluation Form 1 - Analytics.xlsx"
    git_roster_235 = r"E:\HonorsResearchData\cs235\cs235-s2-2024-podcastwebapp-grades-1759793256.csv"

    processor = JudgementPreprocessor(class_format='CS235')
    repo_json_generator = processor.get_repos_as_json(
        #canvas_roster=path_to_canvas_roster,
        git_roster=git_roster_235,
        claims_location=claims_235,
        org='UoA-CS-Sindhwani-CS235-S2-2024',
        since='2024-05-01',
        until='2024-12-01'
    )

    for repo_name, repo_json in repo_json_generator:
        with open(f"output_temp/{repo_name}_data.json", "w") as f:
            f.write(repo_json)


