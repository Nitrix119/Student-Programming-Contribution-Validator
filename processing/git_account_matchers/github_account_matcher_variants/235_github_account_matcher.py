import pandas as pd
from pathlib import Path

from processing.git_account_matchers.github_account_matcher import GithubAccountMatcher
from processing.git_collection.commit_sweeper import CommitSweeper

class CS235GithubAccountMatcher(GithubAccountMatcher, content_type="CS235"):
    permitted_types = ['.xlsx']

    def __init__(self, **kwargs):
        super().__init__()

        if 'git_roster' in kwargs:
            git_roster_path = Path(kwargs['git_roster'])
            if git_roster_path.suffix == '.csv':
                self.git_roster = pd.read_csv(kwargs['git_roster'])
            elif git_roster_path.suffix == '.xlsx':
                self.git_roster = pd.read_excel(kwargs['git_roster'])
            else:
                raise Exception(f'InputProcessorCore variant {self.__class__.__name__} '
                                f'called with git roster file of unsupported format {git_roster_path.suffix}')
        else:
            raise Exception(f'InputProcessorCore variant {self.__class__.__name__} '
                            f'called with no git_roster in kwargs,')

    def account_details_from_upi(self, upi):
        git_roster_match = self.git_roster.loc[self.git_roster['roster_identifier'].str.contains(upi, na=False)]

        if len(git_roster_match) == 0:
            return None, None
        git_roster_match.reset_index(drop=True, inplace=True)

        github_username_match = git_roster_match.iloc[0]['github_username']
        github_username_value = github_username_match if not pd.isnull(github_username_match) else 'null'

        github_team_name_match = git_roster_match.iloc[0]['group_name']
        github_team_name_value = github_team_name_match if not pd.isnull(github_team_name_match) else 'null'

        return github_username_value, github_team_name_value

    @staticmethod
    def accounts_per_repo_in_org(org):
        sweeper = CommitSweeper.authorize()
        sweeper.set_org(org)

        return sweeper.map_collaborators

