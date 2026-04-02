import logging
import pandas as pd
from pathlib import Path
import pytz
from datetime import datetime
import time

from classification.journal_classification.ollama_classifier import OllamaClassifier
from processing.git_collection.commit_sweeper import CommitSweeper


class JudgementRemoteProcessor:
    """Runs the LLM processing pipeline for a set of student repositories.

    Intended to be invoked on the EC2 instance (via call_judgement_json.py) rather
    than locally. For each student, runs three sequential LLM stages: journal claim
    extraction, commit validation, and an optional self-refine pass. Results are
    returned as a DataFrame extending the input data with LLM response columns.
    """

    output_dir = ""

    def __init__(self, logging_dir, output_dir):
        self.logging_dir = logging_dir
        self.output_dir = output_dir
        self.logger = None

    def prepare_logger(self, logger_name):
        self.logger = logging.getLogger(logger_name)
        self.logger.setLevel(logging.DEBUG)

        file_handler = logging.FileHandler(Path(self.logging_dir) / f"{logger_name}.log", mode='w', encoding='utf-8')
        file_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        file_handler.setFormatter(file_formatter)
        file_handler.setLevel(logging.DEBUG)
        self.logger.addHandler(file_handler)

        console_handler = logging.StreamHandler()
        console_formatter = logging.Formatter(f'[{str(logger_name).upper()}] %(levelname)s - %(message)s')
        console_handler.setFormatter(console_formatter)
        console_handler.setLevel(logging.INFO)
        self.logger.addHandler(console_handler)

    def get_commits_for_row(self, sweeper, scanned_repos, row):
        org = row["github_org"]
        repo = row["formal_repo_name"]
        since_date = pytz.timezone("NZ").localize(datetime.strptime(row["since_date"], "%Y-%m-%d"))
        until_date = pytz.timezone("NZ").localize(datetime.strptime(row["until_date"], "%Y-%m-%d"))

        self.logger.info(f"Searching for commits in: {org}/{repo}")
        self.logger.info(f"\tFrom user: {row['github_username']}")
        self.logger.info(f"\tBetween: {since_date} and {until_date}")

        if sweeper.org is None or sweeper.org.login != org:
            if sweeper.org is not None: print(sweeper.org.name)
            sweeper.set_org(org)
        if sweeper.repo is None or sweeper.repo.name != repo:
            self.logger.info(f"Repo: '{repo}' hasn't been scanned yet. Sweeping now...")
            sweeper.set_repo(f"{org}/{repo}")
            scanned_repos[repo] = sweeper.get_all_commits_by_collaborator(since_date, until_date)

        commits_by_student = scanned_repos[repo].get(row['github_username'], [])
        return commits_by_student

    def process_repo_group(self, repo_data_df: pd.DataFrame, self_refine_iterations=0):
        """Process all students in a single repository group.

        Iterates over each row in the input DataFrame (one row per student), retrieves
        and summarises their commits, then runs the full LLM pipeline for each student
        via process_one(). Commits are cached per repo to avoid redundant API calls
        when multiple students share a repository.

        Args:
            repo_data_df: DataFrame of student rows for a single repository, as produced
                by JudgementPreprocessor.get_repos_as_json().
            self_refine_iterations: Number of self-refine passes to run after the initial
                commit validation. 0 disables self-refinement.

        Returns:
            A copy of repo_data_df extended with LLM response columns.
        """
        required_keys = ["claims_str", "github_username", "formal_repo_name", "github_org", "since_date", "until_date"]

        result_df = repo_data_df.copy()
        sweeper = CommitSweeper.authorize()
        scanned_repos = {}

        for idx, row in repo_data_df.iterrows():
            missing_keys = [key for key in required_keys if key not in row.keys()]
            if missing_keys:
                raise Exception(
                    f"{len(missing_keys)} missing keys(s): {missing_keys}")

            commits_by_student = self.get_commits_for_row(sweeper, scanned_repos, row)
            commit_summary = sweeper.summarize_commit_list_details(commits_by_student)
            num_commits = len(commits_by_student)
            row["commit_summary"] = commit_summary

            journal_response, journal_claims, commit_prompt, commit_response, commit_validations, final_response, final_validations = self.process_one(row, self_refine_iterations=self_refine_iterations)

            result_df.loc[idx, [
                'commit_summary', 'num_commits',
                'journal_response', 'journal_claims',
                'commit_prompt', 'commit_response', 'commit_validations',
                'final_response', 'final_validations'
            ]] = [
                commit_summary, num_commits,
                journal_response, journal_claims,
                commit_prompt, commit_response, commit_validations,
                final_response, final_validations
            ]

        return result_df

    def process_one(self, input_data: pd.Series, self_refine_iterations=0, mock=False):
        """Run the full LLM pipeline for a single student.

        Executes three stages in sequence:
        1. Journal prompt — extracts discrete claims from the student's journal text.
        2. Commit prompt — validates each claim against the summarised commit evidence.
        3. Self-refine (optional) — runs `self_refine_iterations` critic/refinement
           passes over the commit validation output to improve accuracy.

        Args:
            input_data: A Series (one row from the student data table) containing at
                minimum 'upi', 'claims_str', 'formal_repo_name', and 'commit_summary'.
            self_refine_iterations: Number of self-refine passes. 0 skips this stage.
            mock: If True, returns placeholder strings without making any LLM calls.
                Useful for testing the surrounding pipeline without incurring inference cost.

        Returns:
            Tuple of (journal_response, journal_claims, commit_prompt, commit_response,
            commit_validations, final_response, final_validations).
        """
        required_keys = ["claims_str", "upi", "formal_repo_name", "commit_summary"]

        missing_keys = [key for key in required_keys if key not in input_data.keys()]
        if missing_keys:
            raise Exception(
                f"{len(missing_keys)} missing keys(s): {missing_keys}")

        upi = input_data['upi']
        claims_str = input_data["claims_str"]
        commit_summary = input_data["commit_summary"]

        if mock:
            self.logger.info(f"Returning mock responses for student: {upi}")
            return ("mock_response_1",
                    "mock_response_1_delimited",
                    "mock_commit_prompt",
                    "mock_response_2",
                    "mock_response_2_delimited")

        classifier = OllamaClassifier()

        self.logger.info(f"Running journal processing prompt for student: {upi}")
        first_prompt_start_time = time.time()
        response_1, response_1_delimited = classifier.prompt_model_for_journal(claims_str)
        if response_1_delimited is None:
            self.logger.warn("Couldn't find delimited claims from LLM response 1 - falling back to using full reply as claims")
            response_1_delimited = response_1
        self.logger.info(f"\tJournal processing prompt done in: {time.time() - first_prompt_start_time}")


        self.logger.info(f"Running commit processing prompt for student: {input_data['upi']}")
        second_prompt_start_time = time.time()
        prompt_replacements = {
                "<DATA>": commit_summary,
                "<CLASSES>": response_1_delimited
            }
        commit_prompt, response_2, response_2_delimited = classifier.prompt_model_for_commit(
            prompt_replacements,
            output_prompt=True
        )
        self.logger.info(f"\tCommit processing prompt done in: {time.time() - second_prompt_start_time}")

        final_response, final_response_delimited = response_2, response_2_delimited
        for iteration_num in range(1, self_refine_iterations+1):
            self_refine_iteration_start_time = time.time()
            self.logger.info(f"Starting Self-Refine iteration {iteration_num}")
            _, final_response, final_response_delimited = classifier.perform_self_refine(response_2, prompt_replacements)
            self.logger.info(f"\tSelf-Refine iteration {iteration_num} done in: {time.time() - self_refine_iteration_start_time}")

        self.logger.info(f"\tTotal LLM running time: {time.time() - first_prompt_start_time}")

        return response_1, response_1_delimited, commit_prompt, response_2, response_2_delimited, final_response, final_response_delimited


if __name__ == '__main__':
    json_path = r"capstone-project-2024-s1-team-3-ghost-code_data.json"
    repo_df = pd.read_json(json_path, orient="records")

    processor = JudgementRemoteProcessor("logging/", "mock_remote_output_temp/")
    processor.prepare_logger("test_remote_logger")

    response = processor.process_repo_group(repo_df)
    pd.set_option('display.max_rows', None)
    pd.set_option('display.max_columns', None)
    print(response)

# TODO: Create AutoSSH_V2 to use this and retrieve JSON files for the processed repos