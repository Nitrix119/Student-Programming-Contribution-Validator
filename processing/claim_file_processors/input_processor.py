import os
from abc import abstractmethod
import importlib
import pathlib

import pandas as pd


class InputProcessorCore:
    """Abstract base class for reading student claims from course-specific file formats.

    Uses a variant/registration pattern: subclasses declare a `content_type` keyword
    argument in their class definition (e.g. `class CS399InputProcessor(InputProcessorCore,
    content_type='CS399')`), which automatically registers them under that key.
    Variants are discovered and imported at runtime from the input_processor_variants/
    directory — no manual registration is required beyond the subclass definition.

    To add support for a new course format, create a new subclass in that directory.
    """

    permitted_file_types = []
    _variant_registry = {}

    def __init__(self):
        pass

    def __init_subclass__(cls, content_type=None, **kwargs):
        super().__init_subclass__(**kwargs)
        if content_type:
            InputProcessorCore.variant_registry()[content_type] = cls

    @classmethod
    def variant_registry(cls):
        if not cls._variant_registry:
            cls.load_all_variants()
        return InputProcessorCore._variant_registry

    @classmethod
    def variant_for(cls, variant):
        """Return the registered subclass for the given course format key, or None."""
        return cls.variant_registry().get(variant, None)

    @classmethod
    def load_all_variants(cls):
        """Import all subclass modules from input_processor_variants/ to trigger registration."""
        # Get the directory of this file (input_processor.py)
        base_dir = pathlib.Path(__file__).parent

        # Path to the variants directory
        variants_dir = base_dir / "input_processor_variants"

        # Compute the package prefix (e.g., 'your_package.input_processor_variants')
        package_prefix = f"{cls.__module__.rsplit('.', 1)[0]}.input_processor_variants"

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
    def process(self, path) -> pd.DataFrame:
        """
        :param path: the path (file or directory) containing students' claims
        :return: a dict of UPIs matched to that student's full claims
        """
        pass
