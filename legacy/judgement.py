import sys, time

if __name__ == '__main__':
    if len(sys.argv) == 6:
        start_time = time.time()

        arg_journal_path = sys.argv[1]
        arg_since_date = sys.argv[2]
        arg_until_date = sys.argv[3]
        org = sys.argv[4]
        log_folder = sys.argv[5]

        llm_model_name = "llama3.1:8b-instruct-q8_0"

        print("Preparing dependencies...")
        import logging
        import pytz
        import re
        from datetime import datetime
        from processing.journal_parsing.journal_parser import JournalParser
        from ollama import chat
        from pathlib import Path
        from processing.git_collection.git_utils import split_journal_file_name, get_student_details_from_rosters
        from processing.git_collection.commit_sweeper import CommitSweeper

        # Prepare logger
        student, canvas_id, epoch, original_filename = split_journal_file_name(Path(arg_journal_path).name)
        logger = logging.getLogger(student)
        logger.setLevel(logging.DEBUG)

        file_handler = logging.FileHandler(Path(log_folder) / f"{student}.log", mode='w', encoding='utf-8')
        file_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        file_handler.setFormatter(file_formatter)
        file_handler.setLevel(logging.DEBUG)
        logger.addHandler(file_handler)

        console_handler = logging.StreamHandler()
        console_formatter = logging.Formatter(f'[{str(student).upper()}] %(levelname)s - %(message)s')
        console_handler.setFormatter(console_formatter)
        console_handler.setLevel(logging.INFO)
        logger.addHandler(console_handler)

        # Convert dates from local time
        since_date = pytz.timezone("NZ").localize(datetime.strptime(arg_since_date, "%Y-%m-%d"))
        until_date = pytz.timezone("NZ").localize(datetime.strptime(arg_until_date, "%Y-%m-%d"))

        # Read in journal file
        logger.info(f"Reading journal file at: {arg_journal_path}")
        journal_contents = JournalParser.parse(arg_journal_path)

        # Setup model prompts
        logger.info(f"Preparing LLM. Active model: {llm_model_name}")
        start_delimiter = '%BEGIN%'
        end_delimiter = '%END%'

        prompts = []
        for i in [1, 2]:
            prompt_path = Path(__file__).parent / "artificial_data" / "prompting" / f"ollama_judgement_{i}"
            with open(prompt_path, "r") as f:
                prompt = f.read()
                prompt = prompt.replace('<START>', start_delimiter)
                prompt = prompt.replace('<END>', end_delimiter)
                prompts.append(prompt)

        # Initialize the chat for journal classification
        conversation = [
            {"role": "system", "content": prompts[0]},
            {"role": "user", "content": f'Here is the journal you need to classify:\n"""\n{journal_contents}\n"""'}
        ]

        # First turn: get model's response
        logger.info("Running LLM for journal classification...")
        response = chat(model=llm_model_name, messages=conversation, options={'num_predict': 1000, 'keep_alive': 0})
        journal_evaluation_response = response['message']['content']
        logger.debug(f"%RESPONSE1%\n{journal_evaluation_response}\n%/RESPONSE1%")
        logger.info(f"First prompt done in: {time.time() - start_time}")

        # Extract classes from model response
        journal_classes = "<NOT FOUND - CONSULT FIRST USER MESSAGE>"
        pattern = rf"{start_delimiter}(.*?){end_delimiter}"
        match = re.search(pattern, journal_evaluation_response, re.DOTALL)
        if match:
            journal_classes = match.group(1).strip()

        # Append reply to conversation
        conversation.append({"role": "assistant", "content": journal_evaluation_response})

        # Get all the commits we can show
        logger.info("Preparing GitHub sweeper...")

        student_details = get_student_details_from_rosters(int(canvas_id))
        github_username = student_details['github_username']

        commit_str = None
        if github_username != 'null':
            sweeper = CommitSweeper.authorize(logger=logger)
            sweeper.set_org(org)

            if github_username in sweeper.map_collaborators:
                repo_name = sweeper.map_collaborators[github_username]
                sweeper.set_repo(f"{org}/{repo_name}")

                commit_str = sweeper.relevant_commits_str(since_date, until_date, github_username, max_commit_length=150, verbose=True)
                if not commit_str or commit_str.isspace():
                    commit_str = "<STUDENT HAS MADE NO COMMITS - ALL CLAIMS SHOULD NOT BE VALIDATED>"

        if commit_str is None:
            commit_str = "<STUDENT IS NOT ON GITHUB - ALL CLAIMS SHOULD NOT BE VALIDATED>"

        # Now add the commits as a new message and prompt again
        logger.info("Running LLM for commit processing...")
        commit_prompt = prompts[1].replace("<DATA>", commit_str).replace("<CLASSES>", journal_classes)
        conversation = [{"role": "user", "content": commit_prompt}]
        response = chat(model=llm_model_name, messages=conversation, options={'num_predict': 2500, 'keep_alive': 0})
        commit_history_response = response['message']['content']
        logger.debug(f"%RESPONSE2%\n{commit_history_response}\n%/RESPONSE2%")

        # Log additional information for displaying student results
        student_details_message = ""
        student_details_message += "\n%STUDENT_INFO%"
        for k, v in student_details.items():
            student_details_message +=f"\n{k}: {v}"
        student_details_message += "\n%/STUDENT_INFO%"
        logger.debug(student_details_message)

        logger.info(f"Done in: {time.time() - start_time}")

    else:
        print("Incorrect usage. Try: judgement [JOURNAL_PATH] [SINCE] [UNTIL] [ORG] [OUTPUT_PATH]. Dates should be in yyyy-mm-dd format.")
