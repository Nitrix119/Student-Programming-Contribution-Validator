import pandas as pd


class JudgementPostProcessor:
    """Parses raw LLM validation output into structured claim counts.

    The LLM returns validation results as a newline-delimited string of
    'key: value' pairs (total, validated, partially validated, not validated).
    This class extracts those values into discrete DataFrame columns.
    """

    def __init__(self):
        pass

    @staticmethod
    def process_commit_validations(commit_validations):
        """Parse a single student's validation string into a counts dictionary.

        Expects a string of the form:
            total: N
            validated: N
            partially validated: N
            not validated: N

        Returns a dict with underscore-normalised keys (e.g. 'partially_validated').
        If the string is missing or malformed, all counts default to 0.

        Args:
            commit_validations: The raw validation string from the LLM output, or None.

        Returns:
            Dict with keys 'total', 'validated', 'partially_validated', 'not_validated'.
        """
        keys = ['total', 'validated', 'partially validated', 'not validated']
        result = {}

        # Catch a failed delimiter read
        validations_dict = None
        if commit_validations is not None and not pd.isnull(commit_validations):
            try:
                validations_list = commit_validations.lower().split('\n')
                validations_dict = {x[0]: x[1] for x in [y.split(':') for y in validations_list]}
            except IndexError:
                pass
        if validations_dict is None:
            validations_dict = {key: 0 for key in keys}

        for key in keys:
            value_for_key = validations_dict.get(key, None)
            result[key.replace(" ", "_")] = value_for_key

        return result

    @classmethod
    def process(cls, result_df: pd.DataFrame):
        """Apply postprocessing to a full results DataFrame.

        Calls process_commit_validations() for each row and writes the parsed
        counts back into the DataFrame as 'total', 'validated', 'partially_validated',
        and 'not_validated' columns.

        Args:
            result_df: DataFrame returned by JudgementRemoteProcessor.process_repo_group().

        Returns:
            A copy of result_df with the four validation count columns populated.
        """
        result_df = result_df.copy()

        for idx, row in result_df.iterrows():
            commit_validations = row['final_validations']
            commit_validations_dict = cls.process_commit_validations(commit_validations)

            columns = ['total', 'validated', 'partially_validated', 'not_validated']
            result_df.loc[idx, columns] = [commit_validations_dict[col] for col in columns]

        return result_df

if __name__ == '__main__':
    path = r"E:\HonorsResearchProject\SSH\output_temp\capstone-project-2024-s1-team-3-ghost-code_response.json"

    processor = JudgementPostProcessor()
    result = processor.process(pd.read_json(path))

    pd.set_option('display.max_rows', None)
    pd.set_option('display.max_columns', None)
    print(result)
