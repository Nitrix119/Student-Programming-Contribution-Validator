from datetime import datetime
import pytz
import pandas as pd
import concurrent.futures

from processing.git_collection.commit_sweeper import CommitSweeper

def get_current_time():
    """
    Returns the current time formatted as HH:MM:SS (24-hour format).
    """
    now = datetime.now()
    return now.strftime("%H:%M:%S")


# Helper function to thread slow GitHub API requests
def _get_commit_stats(sweeper, sha):
    commit_dict = sweeper.get_commit_details(sha=sha)
    if 'stats' not in commit_dict:
        return None
    else:
        stats = commit_dict['stats']
        total, additions, deletions = stats['total'], stats['additions'], stats['deletions']
        return total, additions, deletions

def get_commit_statistics(sweeper, commit):
    stats = _get_commit_stats(sweeper, commit.sha)
    if stats is None:
        return None

    total, additions, deletions = stats

    # Gathering committer details causes a lot of issues - unverified users, missing URLs (stub user), etc
    # This should give a fallback in most of those cases
    try:
        author_id = commit.author.login
        committer_id = commit.committer.login
    except:
        author_id = commit.commit.author.name
        committer_id = commit.commit.committer.name

    details = [commit.sha,
               sweeper.org.login,
               sweeper.repo.name,
               commit.commit.author.date,
               author_id,
               committer_id,
               commit.commit.message,
               total, additions, deletions
               ]
    return details

def get_dataframe(csv_path):
    try:
        df = pd.read_csv(csv_path, index_col=0)
    except FileNotFoundError:
        columns = ['sha', 'org', 'repo', 'timestamp', 'author', 'committer', 'message', 'total', 'additions', 'deletions']
        df = pd.DataFrame({c:[] for c in columns})

    return df

if __name__ == "__main__":
    print(f"[{get_current_time()}] Initializing...")
    org_url = "uoa-compsci399-s2-2022"
    since_date = pytz.timezone("NZ").localize(datetime(2022, 6, 1))
    until_date = pytz.timezone("NZ").localize(datetime(2023, 1, 1))

    csv_path = "commits.csv"

    sweeper = CommitSweeper.authorize()
    sweeper.set_org(org_url)

    output_df = get_dataframe(csv_path)

    current_org_commits = output_df[output_df['org'] == org_url]
    current_org_repos = list(current_org_commits['repo'].unique())

    blacklist = ['capstone-project-team-2-skill-issue', 'capstone-course-dev', 'test-repo', 'Team-2-BSc-Degree-Planner',
                 'Draft', 'test', 'Team-2-BSc-Degree-Planner', 't', 'team6-back-end', 'sveltekit', 'portfolio']
    repos = [repo for repo in sweeper.all_repos_in_org() if repo.name not in blacklist]

    # Ignore repos already in database
    for repo in reversed(repos):
        if repo.name in current_org_repos:
            print(f"Already processed '{repo.name}'")
            repos.remove(repo)

    print(f"Repositories left to process: {[repo.name for repo in repos]}")

    # Now iteratively search all valid repositories
    for repository in repos:
        print(f"[{get_current_time()}] Now processing repo: {repository.name}")
        sweeper.set_repo(repository)

        commits = sweeper.get_all_commits(since_date, until_date, verbose=False)
        n_commits = len(commits)
        print(f"\t[{get_current_time()}] Found {n_commits} unique commits")

        # Gathering stats from the commit needs to be done through more complex API requests, so we do them manually
        commit_stats = []
        done = 0
        print(f"Getting commit stats... [{done}/{n_commits}]", end="")
        with concurrent.futures.ThreadPoolExecutor() as executor:
            # Submit tasks and collect futures
            parameters = [[sweeper, commit] for commit in commits]
            futures = [executor.submit(get_commit_statistics, *params) for params in parameters]
            for future in concurrent.futures.as_completed(futures):
                commit_stats.append(future.result())

                done += 1
                print(f"\rGetting commit stats... [{done}/{n_commits}]", end="")
        print()


        # Saving on one thread since Pandas isn't threadsafe
        output_df.sort_index(inplace=True)
        for stats in commit_stats:
            # We don't want duplicates. For all practical purposes, no two different commits will have a matching SHA
            if stats is not None and stats[0] not in output_df['sha'].values:
                output_df.loc[output_df.shape[0]] = stats
        output_df.to_csv(csv_path)
