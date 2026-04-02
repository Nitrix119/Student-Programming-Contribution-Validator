import sys, os
from pathlib import Path
import pandas as pd

if __name__ == '__main__':
    if len(sys.argv) == 3:
        roster_type = sys.argv[1]
        file_path = sys.argv[2]

        if roster_type not in ['git', 'canvas']:
            print("Invalid roster type. Use 'git' or 'canvas'")
            exit()

        file_path_proper = Path(file_path)
        file_type = file_path_proper.suffix

        df = None
        if file_type == '.csv':
            df = pd.read_csv(file_path)
        elif file_type == '.xlsx':
            df = pd.read_excel(file_path)
        else:
            raise TypeError(f'File type {file_type} not supported. Use .csv or .xlsx')

        data_directory = Path(__file__).parent / 'git_collection' / 'roster_files'
        if not Path(data_directory).is_dir():
            os.mkdir(data_directory)
        df.to_csv(data_directory / f'{roster_type}_roster.csv', index=False)
        print("Successfully saved roster file. An internal copy has been created - you do not need to keep the original.")

    else:
        print("Incorrect usage. Try: set_roster_file [git/canvas] [FILE_PATH]")