"""
This file counts the number of commits per student, and graphs them on bars based on thresholds.
That is to say; a bar of height 50 with x-label 10 means that 50 students made at least 10 commits.
The same can be done for number of lines committed.
"""

import pandas as pd
import matplotlib.pyplot as plt

csv_path = "commits.csv"
stats_df = pd.read_csv(csv_path, index_col=0)


# Code for graphing commits made
#author_counts = stats_df['author'].value_counts()

# Use users.txt for student list to find 0 commit users
with open("users.txt", "r") as f:
    unique_users = f.read().splitlines()

author_counts = {}
for user in unique_users:
    author_counts[user] = len(stats_df[stats_df['author'] == user])

author_counts = sorted(author_counts.items(), key=lambda item: item[1], reverse=True)
author_counts = pd.Series(dict(author_counts))
print(author_counts)

thresholds = [1, 5, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 120, 140, 160, 180, 200, 250, 300]

# Compute how many users meet each threshold
users_per_threshold = [(author_counts == 0).sum()] + [(author_counts >= t).sum() for t in thresholds]

# Plotting
plt.figure(figsize=(8, 5))
plt.bar(["0"] + [f"≥{t}" for t in thresholds], users_per_threshold, color='teal')
plt.xlabel("Number of commits made")
plt.ylabel("Number of students")
plt.title("Number of students with least N commits")
plt.grid(axis='y', linestyle='--', alpha=0.7)
plt.tight_layout()
plt.show()


# Code for graphing lines changed
MAX_EDITS = 1000  # Maximum number of changes counted for a single commit

# Clamp edits per row
stats_df['clamped_total'] = stats_df['total'].clip(upper=MAX_EDITS)

# Use users.txt for student list to find 0 commit users
with open("users.txt", "r") as f:
    unique_users = f.read().splitlines()

# Sum edits per user
total_lines = stats_df.groupby('author')['clamped_total'].sum()
total_lines_per_user = {user: total_lines.get(user, 0) for user in unique_users}
total_lines_per_user = pd.Series(total_lines_per_user)

thresholds = [1, 5, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 120, 140, 160, 180, 200, 250, 300]
thresholds = [v*100 for v in thresholds]

# Compute how many users meet each threshold
users_per_threshold = [(total_lines_per_user == 0).sum()] + [(total_lines_per_user >= t).sum() for t in thresholds]

# Plotting
plt.figure(figsize=(8, 5))
plt.bar(["0"] + [f"≥{t}" for t in thresholds], users_per_threshold, color='teal')
plt.xlabel("Number of total lines changed")
plt.ylabel("Number of students")
plt.title("Number of students with least N total lines changed")
plt.xticks(rotation=30)

plt.grid(axis='y', linestyle='--', alpha=0.7)
plt.tight_layout()
plt.show()


# # Grab login names of all github accounts in student repos
# sweeper = CommitSweeper.authorize()
# unique_users = set()
# user_blacklist = ['atrofimova', 'ttom795', 'asma-shakil', 'Nitrix119']
#
# for org in stats_df['org'].unique():
#     current_org_name = org
#     sweeper.set_org(current_org_name)
#
#     current_org = stats_df[stats_df['org'] == current_org_name]
#     repos = current_org['repo'].unique()
#
#     for repo in repos:
#         full_repo_name = f"{current_org_name}/{repo}"
#         sweeper.set_repo(full_repo_name)
#         collaborators = sweeper.repo.get_collaborators()
#         collaborator_logins = [c.login for c in collaborators if c.login not in user_blacklist]
#         for collaborator_login in collaborator_logins:
#             unique_users.add(collaborator_login)
#
# print(unique_users)
# with open("users.txt", "w") as f:
#     for user in unique_users:
#         f.write(user + "\n")
#
# print("Done")

