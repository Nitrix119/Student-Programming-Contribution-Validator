import logging
import os
import time
from pathlib import Path

from legacy.SSH.auto_ssh import AutoSSH
from processing.journal_parsing.student_log_processing import StudentLogProcessor, LogProcessingFailure


class AutoSSHManager:
    def __init__(self, output_path=None):
        self.output_path = output_path if output_path is not None else os.getcwd() + '/output_temp-' + str(time.time()) + "/"

        # Logging
        self.main_logging_name = 'main'
        self.main_logging_filename = 'main.log'
        self.logger = self.prepare_logger()

        # SSH Client
        self.uplink = AutoSSH(logger=self.logger, output_path=self.output_path)

        # Results table
        self.results_table_filename = "results_summary.csv"

    def prepare_logger(self):
        logger = logging.getLogger(self.main_logging_name)
        logger.setLevel(logging.DEBUG)

        if not os.path.isdir(self.output_path):
            os.mkdir(self.output_path)

        self.add_file_handler_to_logger(logger)
        self.add_stream_handler_to_logger(logger)

        return logger

    def add_file_handler_to_logger(self, logger):
        for handler in logger.handlers:
            if type(handler) is logging.FileHandler:
                logger.removeHandler(handler)

        file_handler = logging.FileHandler(Path(self.output_path) / self.main_logging_filename, mode='w',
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

    def run_judgement_for_file(self, file_path, since, until):
        try:
            # Ensure the output folder exists
            if not os.path.exists(self.output_path):
                os.makedirs(self.output_path)

            self.logger.info("Connecting to remote uplink...")
            self.uplink.notify_observers("Connecting...", 0, None)
            self.uplink.ask_connect_ssh()

            self.logger.info("Uplink ready. Waking LLM...")
            self.uplink.notify_observers("Waking LLM...", 0, None)
            self.uplink.wake_ollama()

            self.logger.info("LLM Ready. Beginning Judgement.")

            # Find all the files we're going to use
            file_path = Path(file_path)
            journal_files = [file_path / file for file in os.listdir(file_path) if file.endswith(".docx") or file.endswith(".pdf")]
            # journal_files = [file_path / file for file in os.listdir(file_path) if file.endswith(".docx")]

            # Prepare extra information for notifying GUI observers
            log_processor = StudentLogProcessor(self.output_path[:-1], self.output_path + "results.csv")
            num_files = len(journal_files)
            num_reached = 0
            past_runtimes = []
            time_remaining = 0

            # Judge.
            for file in journal_files:
                start_time = time.time()

                successfully_processed = False
                repeats = 0
                while not successfully_processed:
                    self.logger.info(f"{"Re-" if repeats > 0  else ""}Sending file: '{file.name}'")
                    self.uplink.notify_observers(
                        f"Sending {file.name} [{num_reached + 1} of {num_files}] ETA: {time_remaining}",
                        num_reached / num_files, None)
                    self.uplink.send_files([file], keep_alive=True)

                    self.logger.info(f"Calling for judgement on file: '{file.name}'")
                    self.uplink.notify_observers(
                        f"{"Re-" if repeats > 0  else ""}Processing {file.name} [{num_reached + 1} of {num_files}] ETA: {time_remaining}",
                        num_reached / num_files, None)

                    self.uplink.run_judgement_once(file, since, until, keep_alive=True)

                    try:
                        results_df = log_processor.process()
                        successfully_processed = True
                    except LogProcessingFailure:
                        self.logger.error("Unable to process log file - repeating judgement cycle")
                        repeats += 1
                        if repeats > 2:
                            self.logger.fatal(f"Journal processing has failed three times consecutively - assuming infinite loop and terminating")
                            raise Exception("Journal processing has failed three times consecutively")

                num_reached += 1

                # Work out how long we should have remaining
                time_taken = time.time() - start_time
                past_runtimes.append(time_taken)
                average_time = sum(past_runtimes) / len(past_runtimes)
                time_remaining = self.format_seconds(average_time * (num_files - num_reached))
                self.uplink.notify_observers(f"Completed {file.name} [{num_reached + 1} of {num_files}] ETA: {time_remaining}",
                                      num_reached / num_files, results_df)

            log_processor.to_csv()
            self.logger.info("Judgement complete. Shutdown can now be done safely.")
            self.uplink.notify_observers("Done!", 1, None)

        except Exception as e:
            self.logger.error("Error at auto_ssh_manager.py -> run_judgement_for_file()")
            self.logger.error(e)
            raise e

        finally:
            self.uplink.ask_close_ssh()

    @staticmethod
    def format_seconds(seconds):
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes:02d}:{secs:02d}"

if __name__ == '__main__':

    # journal_path = Path(r"C:\Users\logan\Downloads\OneDrive_1_19-08-2025\journals")
    # since = "2023-10-02"
    # until = "2023-10-13"

    journal_path = Path(r"E:\HonorsResearchData\2024_s1\journal_4")
    since = "2024-4-26"
    until = "2024-5-15"

    # canvas_roster_path = r"C:\Users\logan\Downloads\OneDrive_1_19-08-2025\2023s2_canvas_roster.xlsx"
    # git_roster_path = r"C:\Users\logan\Downloads\OneDrive_1_19-08-2025\2023s2_git_roster.csv"

    canvas_roster_path = r"/roster_files\canvas_roster.csv"
    git_roster_path = r"/roster_files\git_roster.csv"

    ssh_manager = AutoSSHManager()
    ssh_manager.uplink.set_org("uoa-compsci399-s1-2024")
    ssh_manager.uplink.send_and_set_roster_file('canvas', canvas_roster_path)
    ssh_manager.uplink.send_and_set_roster_file('git', git_roster_path)
    ssh_manager.run_judgement_for_file(journal_path, since, until)