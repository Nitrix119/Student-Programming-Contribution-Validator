from abc import abstractmethod
import pathlib
import os
import importlib
from processing.git_collection.commit_sweeper import CommitSweeper


class GithubAccountMatcher:
    """Abstract base class for mapping student identifiers to GitHub accounts.

    Uses the same variant/registration pattern as InputProcessorCore. Subclasses
    in github_account_matcher_variants/ register themselves by course format and are
    discovered automatically at runtime. Each variant knows which roster column to
    use for the UPI lookup, since CS235 and CS399 use different identifier fields.
    """

    _variant_registry = {}

    def __init__(self):
        pass

    def __init_subclass__(cls, content_type=None, **kwargs):
        super().__init_subclass__(**kwargs)
        if content_type:
            GithubAccountMatcher.variant_registry()[content_type] = cls

    @classmethod
    def variant_registry(cls):
        if not cls._variant_registry:
            cls.load_all_variants()
        return GithubAccountMatcher._variant_registry

    @classmethod
    def variant_for(cls, variant):
        """Return the registered subclass for the given course format key, or None."""
        return cls.variant_registry().get(variant, None)

    @classmethod
    def load_all_variants(cls):
        # Get the directory of this file (input_processor.py)
        base_dir = pathlib.Path(__file__).parent

        # Path to the variants directory
        variants_dir = base_dir / "github_account_matcher_variants"

        # Compute the package prefix (e.g., 'your_package.input_processor_variants')
        package_prefix = f"{cls.__module__.rsplit('.', 1)[0]}.github_account_matcher_variants"

        # Import every .py file in the variants directory
        for file in variants_dir.glob("*.py"):
            if file.name == "__init__.py" or not file.name.endswith(".py"):
                continue
            module_name = f"{package_prefix}.{file.stem}"
            importlib.import_module(module_name)

    @classmethod
    def validate_file_type(cls, file:os.PathLike):
        root, ext = os.path.splitext(file)
        assert ext in getattr(cls, "permitted_types", []),\
            f'File type {ext} not supported for processor variant {cls.__name__}'

    @abstractmethod
    def account_details_from_upi(self, upi):
        """Look up a student's GitHub username and team name from their UPI.

        Args:
            upi: University student identifier string.

        Returns:
            Tuple of (github_username: str | None, github_team_name: str | None).
            Returns (None, None) if no match is found in the roster.
        """
        pass

    @staticmethod
    def accounts_per_repo_in_org(org):
        """Return a dict mapping GitHub username to repository name for all org collaborators.

        Args:
            org: GitHub organisation name string.

        Returns:
            Dict of {github_username: repo_name} for every collaborator in the organisation.
        """
        sweeper = CommitSweeper.authorize()
        sweeper.set_org(org)

        return sweeper.map_collaborators

