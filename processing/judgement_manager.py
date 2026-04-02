import copy
import logging
import os
import time
from pathlib import Path

import pandas as pd

from SSH.auto_ssh_v2 import AutoSSHv2
from processing.judgement_postprocessor import JudgementPostProcessor
from processing.judgement_preprocessor import JudgementPreprocessor


class JudgementManager:
    """Top-level orchestrator for the journal validation pipeline.

    Coordinates the full run: preprocessing student data, dispatching each
    repository's payload to the EC2 instance for LLM processing via SSH, and
    postprocessing the returned results into a structured DataFrame.

    Args:
        class_format: Course format identifier (e.g. 'CS399', 'CS235'). Determines
            which input processor and GitHub account matcher variants are used.
        repo_whitelist: Optional list of repository names to process. Any repo not
            in this list is skipped. If None, all repos are processed.
        upi_whitelist: Optional list of student UPIs to process. Passed through to
            the preprocessor to filter the student data table before grouping.
        logging_path: Directory to write log files to. Created if it does not exist.
            Defaults to a timestamped 'output_temp-<timestamp>/' folder in the cwd.
    """

    def __init__(self, class_format, repo_whitelist=None, upi_whitelist=None, logging_path=None):
        self.class_format = class_format

        self.logging_path = logging_path if logging_path is not None else os.getcwd() + '/output_temp-' + str(time.time()) + "/"
        self.main_logging_name = 'main'
        self.main_logging_filename = 'main.log'
        self.logger = self.prepare_logger()
        self.logger.propagate = False

        self.repo_whitelist = repo_whitelist
        self.upi_whitelist = upi_whitelist

    def prepare_logger(self):
        logger = logging.getLogger(self.main_logging_name)
        logger.setLevel(logging.DEBUG)

        if not os.path.isdir(self.logging_path):
            os.mkdir(self.logging_path)

        self.add_file_handler_to_logger(logger)
        self.add_stream_handler_to_logger(logger)

        return logger

    def add_file_handler_to_logger(self, logger):
        for handler in logger.handlers:
            if type(handler) is logging.FileHandler:
                logger.removeHandler(handler)

        file_handler = logging.FileHandler(Path(self.logging_path) / self.main_logging_filename, mode='w',
                                           encoding='utf-8')
        file_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        file_handler.setFormatter(file_formatter)
        file_handler.setLevel(logging.DEBUG)
        logger.addHandler(file_handler)

    def add_stream_handler_to_logger(self, logger):
        for handler in logger.handlers:
            if type(handler) is logging.StreamHandler:
                logger.removeHandler(handler)

        console_handler = logging.StreamHandler()
        console_formatter = logging.Formatter(f'[MAIN] %(levelname)s - %(message)s')
        console_handler.setFormatter(console_formatter)
        console_handler.setLevel(logging.INFO)
        logger.addHandler(console_handler)

    def get_preprocessed_generator(self, **kwargs):
        """Build and return the preprocessing generator for the configured class format.

        Validates that all mandatory kwargs for both the universal pipeline and the
        specific course format are present, then delegates to JudgementPreprocessor
        to produce a generator that yields (repo_name, repo_json) pairs.

        Raises:
            Exception: If any mandatory argument is missing.
        """
        # Check all mandatory fields are present
        universal_keys = ["git_roster", "claims_location", "org", "since", "until"]
        missing_kwargs = [key for key in universal_keys if key not in kwargs.keys()]
        if missing_kwargs:
            raise Exception(f"JudgementManager/run_preprocessing: {len(missing_kwargs)} missing mandatory argument(s): {missing_kwargs}")

        # Initialize preprocessor for class format
        processor = JudgementPreprocessor(class_format=self.class_format)

        # Check for class-specific fields defined in JudgementPreprocessor (if the class format has been defined there at all)
        class_format_mandatory_keys = JudgementPreprocessor.class_formats.get(self.class_format, [])
        missing_class_format_keys = missing_kwargs = [key for key in class_format_mandatory_keys if key not in kwargs.keys()]
        if not class_format_mandatory_keys:
            logging.info(f"Class format {self.class_format} not found in JudgementPreprocessor. Preprocessor can still run, but cannot ensure necessary keys are present")
        elif missing_class_format_keys:
            raise Exception(f"JudgementManager/run_preprocessing: {len(missing_kwargs)} missing argument(s) for format {self.class_format}: {missing_kwargs}")

        # Slightly wonky way of passing UPI filtering to preprocessor
        # Could probably move repo whitelist here too and handle it in preprocessor, but not important right now with time pressure
        preprocessor_kwargs = copy.deepcopy(kwargs)
        preprocessor_kwargs['upi_whitelist'] = self.upi_whitelist
        repo_json_generator = processor.get_repos_as_json(**preprocessor_kwargs)
        return repo_json_generator

    def call_processing_for_json(self, repo_name, repo_json):
        """Send a repository's data to the EC2 instance and retrieve the results.

        Writes the JSON payload to a local temp file, transfers it to the remote
        machine via SSH, runs the judgement script, downloads the output JSON, and
        parses it back into a DataFrame. Cleans up both local and remote temp files
        after each call.

        Args:
            repo_name: Repository name, used to name the temp input/output files.
            repo_json: JSON string (records-oriented) of the student data for this repo.

        Returns:
            DataFrame containing the raw LLM responses for each student in the repo.
        """
        uplink = AutoSSHv2(self.logger)

        temp_dir = Path(os.getcwd() + "/temp")
        if not os.path.isdir(temp_dir):
            os.mkdir(temp_dir)

        data_json_path = temp_dir / f"{repo_name}_data.json"
        with open(data_json_path, "w") as f:
            f.write(repo_json)

        # Send data and destroy temp file
        uplink.purge_temp_folder("input")
        uplink.send_files([data_json_path])
        os.remove(data_json_path)

        # Run processing script
        remote_input_file_path = "/home/ec2-user/input_temp/" + f"{repo_name}_data.json"
        remote_output_file_path = "/home/ec2-user/output_temp/" + f"{repo_name}_response.json"
        uplink.run_judgement_script(
            remote_input_file_name=remote_input_file_path,
            remote_output_file_name=remote_output_file_path,
            num_self_refine_iterations=1
        )

        # Download results
        uplink.get_file_from_remote(remote_output_file_path, temp_dir)
        results_json_path = temp_dir / f"{repo_name}_response.json"
        results_df = pd.read_json(results_json_path, orient='records')

        # Clean up and return results
        uplink.purge_temp_folder("output")
        os.remove(results_json_path)
        return results_df

    def postprocess_remote_results(self, result_df):
        return JudgementPostProcessor.process(result_df)

    def process(self, **kwargs):
        """Run the full pipeline and return the final results DataFrame.

        Iterates the preprocessing generator repo by repo, dispatches each to the
        remote processor, postprocesses the results, and concatenates everything into
        a single DataFrame. Writes an Excel checkpoint after each repo if
        `checkpoint_directory` is provided.

        Kwargs:
            git_roster: Path to the git roster CSV.
            claims_location: Path to the journal files or Excel claims file.
            org: GitHub organisation name.
            since: Start date string (YYYY-MM-DD) for the commit search window.
            until: End date string (YYYY-MM-DD) for the commit search window.
            canvas_roster: (CS399 only) Path to the Canvas roster file.
            checkpoint_directory: Optional path to write incremental Excel checkpoints.

        Returns:
            DataFrame with one row per student, containing claim counts and LLM outputs.
        """
        full_results_df = pd.DataFrame()
        checkpoint_directory = kwargs.pop('checkpoint_directory', None)
        if checkpoint_directory is not None and not os.path.isdir(checkpoint_directory):
            os.mkdir(checkpoint_directory)

        self.logger.info("Creating preprocessing generator...")
        generator = self.get_preprocessed_generator(**kwargs)

        for repo_name, repo_json in generator:
            if self.repo_whitelist is not None and repo_name not in self.repo_whitelist:
                # self.logger.info("Repo not in whitelist. Skipping: " +  repo_name)
                continue
            self.logger.info("Processing repo: " + repo_name)
            repo_result_df = self.call_processing_for_json(repo_name, repo_json)
            cleaned_repo_result_df = self.postprocess_remote_results(repo_result_df)
            full_results_df = pd.concat([full_results_df, cleaned_repo_result_df])

            if checkpoint_directory is not None:
                checkpoint_file_name = "checkpoint.xlsx"
                full_results_df.to_excel(Path(checkpoint_directory) / checkpoint_file_name)

        self.logger.info("Processing complete")
        return full_results_df

# TODO: integrate into GUI

if __name__ == "__main__":
    # git_roster_path = r"E:\HonorsResearchProject\processing\roster_files\git_roster.csv"
    # canvas_roster_path = r"E:\HonorsResearchProject\processing\roster_files\canvas_roster.csv"
    # claims_location = r"E:\HonorsResearchData\2024_s1\journal_4"

    git_roster_path = r"E:\HonorsResearchData\2025_s2\classroom_roster.csv"
    canvas_roster_path = r"E:\HonorsResearchData\2025_s2\Project Groups (1).csv"
    claims_location = r"E:\HonorsResearchData\2025_s2\submissions (5)"

    claims_235 = r"E:\HonorsResearchData\cs235\Final Group Evaluation Form 1 - Analytics.xlsx"
    git_roster_235 = r"E:\HonorsResearchData\cs235\cs235-s2-2024-podcastwebapp-grades-1759793256.csv"

    org = 'uoa-compsci399-s2-2025'
    since = '2025-10-03'
    until = '2025-10-22'

    upis_to_process = []

    upis_to_process_399 = []


    manager = JudgementManager(class_format="CS399", upi_whitelist=upis_to_process_399, logging_path=os.getcwd()+'/output_temp')
    results = manager.process(
        git_roster=git_roster_path,
        canvas_roster=canvas_roster_path,
        claims_location=claims_location,
        org=org,
        since=since,
        until=until,
        checkpoint_directory=r"E:\HonorsResearchProject\processing\temp"
    )

    pd.set_option('display.max_rows', None)
    pd.set_option('display.max_columns', None)
    print(results)
