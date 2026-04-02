from github import GithubException
from github.GithubObject import NotSet
from collections import defaultdict
import pandas as pd
from pathlib import Path

from datetime import timedelta


def print_commits(commits):
    for commit in commits:
        print(f"SHA: {commit.sha}, Author: {commit.author.login}, "
              f"Time: {commit.commit.author.date}, Message: {commit.commit.message}")

def branch_last_used_date(branch):
    return branch.commit.commit.author.date


def get_diff_commits(logger, repo, branch, main_name="main", author=NotSet, since=NotSet, until=NotSet, verbose=False):
    commits = []
    last_used = branch_last_used_date(branch)

    if since == NotSet or last_used > since:
        # Compare branch with main
        new_commits = []
        try:
            comparison = repo.compare(main_name, branch.name)
            new_commits = comparison.commits

        # Catch orphan branches with no link to the main branch, which will cause comparison to fail
        # Commits here are likely not to be in main, so we will
        except GithubException as e:
            if e.status == 404 and "No common ancestor" in e.data.get("message", ""):
                print("\tDetected orphan branch: no common ancestor with main. Skipping.")
            else:
                raise

        commits = []
        for commit in new_commits:
            if author == NotSet:
                commits.append(commit)
            elif commit.author is not None:
                try:
                    commit_author = commit.author.login
                except AttributeError:
                    commit_author = commit.commit.author.name

                if commit_author == author:
                    commits.append(commit)

        # Filter out commits from wrong time-frame (probably commits that were never pushed to main)
        commits = [commit for commit in commits if since <= commit.commit.author.date <= until]

    if verbose:
        logger.info(f"\tFound {len(commits)} commits on non-main branch '{branch.name}' from {since} to {until}")

    return commits


def sort_commits_by_collaborator(commits):
    sorted_commits = defaultdict(set)
    for commit in commits:
        try:
            author = commit.author.login if commit.author is not None else commit.commit.author.name
        except AttributeError:
            author = "unknown"
        sorted_commits[author].add(commit)

    return sorted_commits


def generate_date_pairings(since, until, step):
    pairs = []
    current_date = since
    while current_date < until:
        pairs.append((current_date, min(current_date + timedelta(days=step), until)))
        current_date += timedelta(days=step)

    return pairs


def commit_description_str(json):
    commit_str = "<commit>"
    commit_str += f"\nDate Authored: {json['commit']['author']['date']}"
    commit_str += f"\nCommit Message: '''{json['commit']['message']}'''"
    commit_str += "\nFiles Modified:"
    for file in json['files']:
        # Some files are included despite having no changes - docx files for example cause strange behaviour.
        if 'patch' in file:
            commit_str += "\n" + f"- {file['filename']}"
            commit_str += "\n" + f"  Status: {file['status']}"
            commit_str += "\n" + f"  Changes: {file['changes']} lines"
            commit_str += "\n" + f"  Patch:\n{file['patch']}\n"

    commit_str += "</commit>"
    return commit_str


def sort_commits_by_date(commits):
    return sorted(list(commits), key=lambda commit: commit.commit.author.date, reverse=True)

def split_journal_file_name(journal_file_name):
    file_name_fragments = journal_file_name.split("_")
    student = file_name_fragments[0]
    canvas_id = file_name_fragments[1]
    epoch = file_name_fragments[2]
    original_filename = file_name_fragments[3]

    # Caveat for  late submissions changing the format
    if canvas_id == "LATE":
        canvas_id = file_name_fragments[2]
        epoch = file_name_fragments[3]
        original_filename = file_name_fragments[4]

    return student, canvas_id, epoch, original_filename

def get_student_details_from_rosters(canvas_id):
    try:
        canvas_roster = pd.read_csv(Path(__file__).parent / 'roster_files' / 'canvas_roster.csv')
    except FileNotFoundError:
        print("Warning: Missing canvas roster file. Allocate it with: set_roster_file.py")
        return

    try:
        git_roster = pd.read_csv(Path(__file__).parent / 'roster_files' / 'git_roster.csv')
    except FileNotFoundError:
        print("Warning: Missing git roster file. Allocate it with: set_roster_file.py")
        return

    user_details = {
        'uuid': 'null',
        'first_name': 'null',
        'last_name': 'null',
        'display_name': 'null',
        'github_username': 'null',
        'team_name': 'null',
    }

    try:
        canvas_roster_match = canvas_roster.loc[canvas_roster['Canvas User ID'] == canvas_id].iloc[0]
        uuid = canvas_roster_match['UoA Username']

        user_details['uuid'] = uuid
        user_details['first_name'] = canvas_roster_match['First Name']
        user_details['last_name'] = canvas_roster_match['Surname']
        user_details['display_name'] = canvas_roster_match['Display Name']

        git_roster_match = git_roster.loc[git_roster['identifier'].str.contains(uuid)].iloc[0]

        github_username = git_roster_match['github_username']
        user_details['github_username'] = github_username if not pd.isnull(github_username) else 'null'
        user_details['team_name'] = git_roster_match['group_name']

        return user_details

    except (KeyError, IndexError) as e:
        print("Error at: git_utils.py -> get_student_details_from_rosters()")
        print(e)
        print("Warning: Unable to determine user identity from canvas ID.")
        return user_details
