import time
import sys
from processing.git_collection.git_utils import commit_description_str

if __name__ == '__main__':
    if len(sys.argv) == 3:
        repo_url = sys.argv[1]
        commit_sha = sys.argv[2]

        print("Initializing...")
        # Delayed imports to only run if the right number arguments are provided
        # These imports are slow, so running them immediately causes a pause before informing the user of correct usage
        from classification.journal_classification.ollama_classifier import OllamaClassifier
        from processing.git_collection.commit_sweeper import CommitSweeper

        # Readying classifier
        classifier = OllamaClassifier()

        # Setting up commit gathering tool
        # repo_url = "uoa-compsci399-s2-2024/capstone-project-team-22"
        # commit_sha = "2d915b4be64ba49f14fb01b8d9b9f1caf3f7683c"  # Replace with the specific commit SHA

        sweeper = CommitSweeper.authorize()
        sweeper.set_repo(repo_url)

        commit_data = sweeper.get_commit_details(sha=commit_sha)

        commit_patch_string = commit_description_str(commit_data)

        start_time = time.time()
        print("Prompting...")

        classification = classifier.prompt_model_for_commit(commit_patch_string)
        print(classification)


        end_time = time.time()
        print(f"Done in: {end_time - start_time}")

    else:
        print("Incorrect usage. Try: classify_commit [REPO_PATH] [COMMIT_SHA]")