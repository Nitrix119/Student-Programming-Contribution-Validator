import re, random
import pandas as pd
from openai import OpenAI
from artificial_data.journal_statistics import JournalStatistics
from prompting import task_data as task_data
from concurrent.futures import ThreadPoolExecutor, as_completed
from key_manager import KeyManager

classes = ["backend_features", "api_databases", "bug_fix", "testing", "code_review", "ux_ui_frontend"]

start_delimiter = '%BEGIN%'
end_delimiter = '%END%'
journal_pattern = rf'{start_delimiter}\s*(.*?)\s*{end_delimiter}'

model = "gpt-4o-mini"  # Cost-effective model to use

annotation_dict = {tag:[] for tag in ["raw_text"] + classes}

class JournalEntryGenerator:
    def __init__(self, output_path):
        self.client = OpenAI(api_key=KeyManager.get_token('OPENAI_API_KEY'))
        self.model = model
        self.tokens_used = 0

        try:
            self.output_df = pd.read_csv(output_path, index_col=0)
        except FileNotFoundError:
            self.output_df = pd.DataFrame(annotation_dict)

    def generate_entry(self, prompt, classification:list):
        attempts = 0
        while attempts <= 3:
            attempts += 1
            try:
                completion = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}]
                )
                break

            except:
                print("Failed to generate entry - API error?\n")

        raw_output = completion.choices[0].message.content
        journal_entry = re.findall(journal_pattern, raw_output, re.DOTALL)[0]

        # Remove newline characters since PDF reading treats every line overflow as \n
        journal_entry = journal_entry.replace('\n', ' ')

        # Regex match to replace duplicated whitespaces with just one space
        journal_entry = re.sub(r'\s+', ' ', journal_entry)

        self.tokens_used += completion.usage.total_tokens
        self.output_df.sort_index(inplace=True)
        self.output_df.loc[self.output_df.shape[0]] = [journal_entry] + classification

        self.output_df.to_csv(output_file)
        return completion

    def construct_prompt(self, tasks, subtasks, statistics):
        with open(prompt_path, "r") as f:
            base_prompt = f.read()

        used_tasks = [task_data.major_tasks[task] for task in tasks if task in task_data.major_tasks.keys()]
        unused_tasks = [task_data.major_tasks[task] for task in task_data.major_tasks if task not in tasks and task in task_data.major_tasks.keys()]

        # Construct newline-separated lists of tasks and subtasks to inform the model to include
        task_inclusion_string = "\n".join(used_tasks)
        task_exclusion_string = "\n".join(unused_tasks)
        subtasks_inclusion_string = "\n".join(subtasks)

        constructed_prompt = (base_prompt
                              .replace('%TASKS_INCLUDE%', task_inclusion_string)
                              .replace('%TASKS_EXCLUDE%', task_exclusion_string)
                              .replace('%SUBTASKS%', subtasks_inclusion_string)
                              .replace('%WORD_COUNT%', str(statistics.new_length()))
                              .replace('%WORD_DIST%', str(statistics.word_distribution_tuples(250)))
                              )

        return constructed_prompt

    def batch_generate(self, task, batches, statistics, verbosity=0, safe_run=0):
        """Generate batches of journals, where a single batch contains a journal for each of 30 subtasks from task_data.py"""
        subtasks = subtask_set[task]
        classification = [1 if t == task else 0 for t in task_data.major_tasks.keys()]

        if safe_run:
            print("Safe-run is enabled - no API calls will be made. No data will be generated for this call.")
            print(f"\tPrepared classification values: {classification}")

        for i in range(batches):
            prompts = [self.construct_prompt([task], [subtask], statistics) for subtask in subtasks]

            if safe_run and i == 0:
                print(f"\tFirst set of prompts generated:\n{prompts}")

            else:
                with ThreadPoolExecutor() as executor:
                    futures = {executor.submit(self.generate_entry, prompt, classification) for prompt in prompts}
                    subtasks_done = 0
                    if verbosity > 0: print(f"\r\tWorking... [{i + 1}/{batches}] - {subtasks_done} completed within batch", end="") # Start progress bar
                    for future in as_completed(futures):
                        subtasks_done += 1
                        if verbosity > 0: print(f"\r\tWorking... [{i + 1}/{batches}] - {subtasks_done} completed within batch", end="")  # Update progress

    def random_subtask_pairings_generate(self, tasks:list, num_journals, statistics, verbosity=0, safe_run=0):
        """Generate journals based on subtask pairings for entries with multiple classes"""
        # Generate set of subtask combinations to use for generation
        all_subtasks = subtask_set
        subtask_randint_max = {task:len(all_subtasks[task])-1 for task in tasks}
        pairings = []
        for i in range(num_journals):
            pairing_tuple = (all_subtasks[task][random.randint(0, subtask_randint_max[task])] for task in tasks)
            pairings.append(pairing_tuple)

        classification = [1 if t in tasks else 0 for t in task_data.major_tasks.keys()]
        if safe_run:
            print("Safe-run is enabled - no API calls will be made. No data will be generated for this call.")
            print(f"\tPrepared classification values: {classification}")

        # Construct prompts from pairings
        prompts = [self.construct_prompt(tasks, pairing, statistics) for pairing in pairings]

        if safe_run:
            print(f"\tSet of prompts generated:\n{prompts}")

        else:
            with ThreadPoolExecutor() as executor:
                futures = {executor.submit(self.generate_entry, prompt, classification) for prompt in prompts}
                subtasks_done = 0
                print(f"\r\tWorking... [{subtasks_done}/{num_journals}]", end="")  # Start progress bar
                for future in as_completed(futures):
                    subtasks_done += 1
                    print(f"\r\tWorking... [{subtasks_done}/{num_journals}]", end="")  # Update progress

    def raw_prompt(self, prompt):
        completion = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}]
        )

        return completion.choices[0].message.content

if __name__ == '__main__':
    output_dir = r"E:\HonorsResearchData\annotations\synthetic"
    prompt_path = r"prompting/prompt_base.txt"
    subtask_set = task_data.subtasks_copilot_large

    print("Readying journal statistics data...")
    statistics = JournalStatistics(r"E:\HonorsResearchData\2024_s1")
    print("Statistics data ready.")

    classes_to_generate = input("What classifications should the data have?\n> ").split()
    output_file = output_dir + rf"\{len(classes_to_generate)}_class\journals_artificial_{"_".join([c.replace("_", "") for c in classes_to_generate])}.csv"

    generator = JournalEntryGenerator(output_file)

    if len(classes_to_generate) == 1:
        subtasks_for_class = len(subtask_set[classes_to_generate[0]])
        to_generate = int(input(f"How many sets of {subtasks_for_class} journals should be generated?\n> "))
        generator.batch_generate(classes_to_generate[0], to_generate, statistics, verbosity=1)

    else:
        print("Multi-class generation engaged - subtask tuples will be randomly generated.")
        to_generate = int(input("How many random subtask tuples should be generated for?\n> "))
        generator.random_subtask_pairings_generate(classes_to_generate, to_generate, statistics, verbosity=1)

    print("\n-- Generation Complete --")
    print(f"Tokens used: {generator.tokens_used}")

    generator.output_df.to_csv(output_file)
    print("Results saved")
