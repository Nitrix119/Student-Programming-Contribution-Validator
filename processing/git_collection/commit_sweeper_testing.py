from github import Github
from datetime import datetime
import pytz

from commit_sweeper import CommitSweeper
from git_utils import *

import time
start_time = time.time()

target_user = "xzha960"
org_url = "uoa-compsci399-s2-2023"
repo_url = "uoa-compsci399-s2-2023/project-team-21"

since_date = pytz.timezone("NZ").localize(datetime(2023, 9, 2))
until_date = pytz.timezone("NZ").localize(datetime(2023, 11, 15))

sweeper = CommitSweeper.authorize()
sweeper.set_org(org_url)
sweeper.set_repo(repo_url)

canvas_id = 280326
github_name = get_student_details_from_rosters(canvas_id)['github_username']
print(github_name)
print(sweeper.map_collaborators)
print(sweeper.map_collaborators[github_name])

relevant_commits = sweeper.relevant_commits_str(since_date, until_date, github_name, verbose=True)
print(relevant_commits)
