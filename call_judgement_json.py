import sys, time

if __name__ == '__main__':
    if len(sys.argv) == 4:
        start_time = time.time()

        input_json_path = sys.argv[1]
        output_json_path = sys.argv[2]
        self_refine_iterations = sys.argv[3]

        # Slow imports
        import pandas as pd
        from processing.judgement_remote_processor import JudgementRemoteProcessor

        # Read in the json file presented
        repo_df = pd.read_json(input_json_path, orient="records")
        repo_name = repo_df.iloc[0]['formal_repo_name']

        # Process the repository
        processor = JudgementRemoteProcessor("logging_temp/", "output_temp/")
        processor.prepare_logger(repo_name)
        response = processor.process_repo_group(repo_df, self_refine_iterations=int(self_refine_iterations))

        # Build return JSON file and save it
        with open(output_json_path, "w") as f:
            f.write(response.to_json(orient='records'))

    else:
        print("Incorrect usage. Try: call_judgement_json [INPUT_JSON_PATH] [OUTPUT_JSON_PATH] [SELF_REFINE_ITERATIONS]")
