import logging
import json
from github import Github
from github.GithubObject import NotSet
from github.Repository import Repository
import concurrent.futures, requests

from key_manager import KeyManager, TokenNotFound
import processing.git_collection.git_utils as git_utils
from processing.git_collection.commit_diff_summarizer import CommitDiffSummarizer

class CommitSweeper:
    """GitHub API client for retrieving and summarising commit history.

    Handles authentication, organisation and repository selection, parallel
    commit retrieval across main and non-main branches, and conversion of raw
    commit data into structured summaries for LLM consumption. Always initialise
    via the authorize() class method rather than the constructor directly.
    """

    def __init__(self, logger=None):
        self._token = None
        self._github = None

        self.org = None
        self.repo = None

        self._collaborator_to_repo_map = None

        if logger is None:
            self.logger = logging.getLogger('CommitSweeper')
            self.logger.propagate = False
            self.logger.setLevel(logging.DEBUG)

            console_handler = logging.StreamHandler()
            console_formatter = logging.Formatter(f'[SWEEPER] %(levelname)s - %(message)s')
            console_handler.setFormatter(console_formatter)
            console_handler.setLevel(logging.INFO)
            self.logger.addHandler(console_handler)
        else:
            self.logger = logger

    @classmethod
    def authorize(cls, logger=None, token=None):
        """Create an authenticated CommitSweeper instance.

        Preferred constructor. Reads the GitHub token from the provided argument or,
        if not given, from the GITHUB_TOKEN key in .env via KeyManager.

        Args:
            logger: Optional logger to use. If None, a default console logger is created.
            token: GitHub personal access token. If None, loaded from .env.

        Returns:
            An authorised CommitSweeper ready for use.
        """
        sweeper = CommitSweeper(logger=logger)

        # If the token wasn't given as an argument, try and get it from the key manager
        # If that still doesn't work, raise an error since we have no GitHub token
        if token is None:
            sweeper.logger.info("Token not provided to CommitSweeper.authorize, attempting to pull from .env...")
            token = KeyManager.get_token('GITHUB_TOKEN')
        sweeper._token = token

        sweeper._github = Github(sweeper._token)
        sweeper.logger.info(f"-- GitHub connection ready --")
        return sweeper

    @property
    def token(self):
        if self._token is None:
            raise ValueError('Token must be provided - initialize the class with authorize() or use the set_token.py script')
        return self._token

    def set_org(self, org_url):
        self.org = self._github.get_organization(org_url)
        self.logger.info(f"- Organization connected: {org_url} -")

    def set_repo(self, repo):
        if isinstance(repo, Repository):
            self.repo = repo
        elif isinstance(repo, str):
            self.repo = self._github.get_repo(repo)
        else:
            raise TypeError("Repo must be either a Repository object or a url to the repo (str)")

        self.logger.info(f"- Repo connected: {self.repo.name} -")

    def all_repos_in_org(self):
        filter_term = None
        try:
            filter_term = KeyManager.get_token('REPO_NAMES_MUST_INCLUDE')
        except TokenNotFound:
            pass

        for repo in self.org.get_repos():
            if filter_term is None or filter_term in repo.name:
                yield repo

    def _get_main_commits(self, since, until, author=NotSet, verbose=False):
        # Private variant for allocating to threads
        commits = set(self.repo.get_commits(author=author, since=since, until=until))

        if verbose:
            self.logger.info(f"\tFound {len(commits)} commits on main branch from {since} to {until}")

        return commits

    def get_main_commits(self, since, until, step_size=3, author=NotSet, verbose=False):
        # Possibly add leniency parameter to this (extend by 1-3 days forward and backward)
        # This can be easily parallelized if the span is known by running day or week long chunks on separate threads
        if verbose:
            self.logger.info(f"Processing branch: '{self.repo.default_branch}'. Last updated at: {self.repo.updated_at}")

        commits = set()
        with concurrent.futures.ThreadPoolExecutor() as executor:
            # Submit tasks and collect futures
            date_pairs = git_utils.generate_date_pairings(since, until, step_size)
            parameters = [{"since":s, "until":u, "author":author, "verbose":verbose} for s, u in date_pairs]
            futures = [executor.submit(self._get_main_commits, **params) for params in parameters]
            for future in concurrent.futures.as_completed(futures):
                commits.update(future.result())

        return commits

    def get_non_main_commits(self, since, until, author=NotSet, verbose=False):
        commits = set()
        main_branch_name = self.repo.default_branch

        with concurrent.futures.ThreadPoolExecutor() as executor:
            # Submit tasks and collect futures
            parameters = [{"logger":self.logger, "repo":self.repo, "branch":branch, "main_name":main_branch_name, "author":author, "since":since, "until":until, "verbose":verbose} for branch in self.repo.get_branches() if branch != main_branch_name]
            futures = [executor.submit(git_utils.get_diff_commits, **params) for params in parameters]
            for future in concurrent.futures.as_completed(futures):
                commits.update(future.result())

        return commits

    def get_all_commits(self, since, until, author=NotSet, verbose=False):
        """Retrieve all commits in the current repo within a date range.

        Fetches commits from both the default branch and all non-main branches,
        deduplicating across them. Branch queries are parallelised via a thread pool.

        Args:
            since: Timezone-aware datetime marking the start of the search window.
            until: Timezone-aware datetime marking the end of the search window.
            author: GitHub username string to filter by, or NotSet to include all authors.
            verbose: If True, logs per-branch commit counts.

        Returns:
            Set of commit objects covering all branches within the date range.
        """
        author_info_segment = f"of author '{author}' " if type(author) == str else ""
        self.logger.info(f"Getting commits {author_info_segment} between {since} and {until}")
        main_commits = self.get_main_commits(since=since, until=until, author=author, verbose=verbose)
        get_non_main_commits = self.get_non_main_commits(since=since, until=until, author=author, verbose=verbose)
        return main_commits | get_non_main_commits

    def get_all_commits_by_collaborator(self, since, until, verbose=False):
        """Retrieve all commits in the repo, grouped by author username.

        Calls get_all_commits() and then sorts the result into a dict keyed by
        GitHub username. Used to efficiently serve multiple students from the same
        repo without redundant API calls.

        Returns:
            Dict mapping GitHub username strings to sets of commit objects.
        """
        all_commits = self.get_all_commits(since=since, until=until, verbose=verbose)
        return git_utils.sort_commits_by_collaborator(all_commits)

    def get_commit_details(self, commit=None, sha=None):
        if commit is not None:
            sha = commit.sha

        if sha is None:
            raise ValueError("Commit or commit sha must be provided")

        commit_url = f"{self.repo.url}/commits/{sha}"

        # Make the request with authentication
        headers = {"Authorization": f"token {self.token}"}
        response = requests.get(commit_url, headers=headers)
        data = response.json()

        return data

    def summarize_commit_list_details(self, commits):
        """Fetch full diff details for a list of commits and return a formatted summary string.

        Retrieves the raw commit JSON (including file patches) from the GitHub API in
        parallel, then passes each through CommitDiffSummarizer to extract structured
        information. The results are formatted as a sequence of <commit>...</commit> blocks
        for inclusion in the LLM prompt.

        Args:
            commits: Iterable of commit objects (as returned by get_all_commits()).

        Returns:
            A string of newline-separated <commit> blocks, one per commit.
        """
        commit_details_list = []
        with concurrent.futures.ThreadPoolExecutor() as executor:
            futures = [executor.submit(self.get_commit_details, *[commit, None]) for commit in commits]
        for future in concurrent.futures.as_completed(futures):
            commit_details_list.append(future.result())

        final_str = ""
        for commit_details in commit_details_list:
            summarizer = CommitDiffSummarizer()
            commit_summary_json = summarizer.summarize_commit(commit_details)
            commit_summary_pretty_string = json.dumps(commit_summary_json, indent=2)
            final_str += f"<commit>\n{commit_summary_pretty_string}\n</commit>\n"

        return final_str

    def relevant_commits_str(self, since, until, author, max_commit_length=150, verbose=False):
        commits = self.get_all_commits(since=since, until=until, author=author)
        commits = git_utils.sort_commits_by_date(commits)
        if verbose: self.logger.info(f"Found {len(commits)} commits in the stated timeframe")


        return self.summarize_commit_list_details(commits)

    def _map_collaborators(self, repo):
        # Helper function for threading
        for collaborator in repo.get_collaborators():
            self._collaborator_to_repo_map[collaborator.login] = repo.name

    @property
    def map_collaborators(self):
        """Dict mapping GitHub username to repository name for all collaborators in the org.

        Built lazily on first access by querying every repository in the organisation
        in parallel. The result is cached for the lifetime of the instance.
        Requires set_org() to have been called first.
        """
        if self._collaborator_to_repo_map is None:
            self.logger.info("Collaborator are unmapped - constructing map now")
            self._collaborator_to_repo_map = {}

            repos = self.all_repos_in_org()
            with concurrent.futures.ThreadPoolExecutor() as executor:
                for repo in repos:
                    executor.submit(self._map_collaborators, repo)

        return self._collaborator_to_repo_map


if __name__ == "__main__":
    target_user = "Nitrix119"
    org_url = "uoa-compsci399-s2-2024"
    repo_url = "uoa-compsci399-s2-2024/capstone-project-team-22"
    sha = "6b65f31994c7eedad530fdc03c6507d7ba99384e"

    sweeper = CommitSweeper.authorize()
    sweeper.set_org(org_url)
    sweeper.set_repo(repo_url)

    json_data = sweeper.get_commit_details(sha=sha)

    summary = CommitDiffSummarizer().summarize_commit(json_data)
    print(json.dumps(summary, indent=2))

