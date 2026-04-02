import os
from pathlib import Path

from dotenv import load_dotenv, set_key, get_key

ENV_PATH = Path(__file__).parent / '.env'


class TokenNotFound(Exception):
    """
    Exception raised when trying to access a critical token that has not been provided.

    Attributes:
        bad_token -- the token name that caused the error
    """

    def __init__(self, bad_token):
        self.message = f"No known value for critical token: '{bad_token}'. Check that it has been provided correctly."
        super().__init__(self.message)

    def __str__(self):
        return f"TokenNotSet: {self.message}"


class KeyManager:
    """Thin wrapper around a .env file for reading and writing credential tokens.

    All tokens are stored as uppercase keys in the .env file at the project root.
    Use get_token() to retrieve values at runtime and set_token_cli() to write them.
    """

    @classmethod
    def set_token_cli(cls, key_type, value):
        """Write a token value to the .env file.

        Args:
            key_type: Token name (case-insensitive; stored as uppercase).
            value: The value to store.
        """
        load_dotenv(ENV_PATH)
        set_key(ENV_PATH, key_type.upper(), value)
        print(f"{key_type} updated successfully.")

    @classmethod
    def get_token(cls, key_type):
        """Read a token value from the .env file.

        Args:
            key_type: Token name (case-insensitive).

        Returns:
            The token value as a string.

        Raises:
            TokenNotFound: If the key is absent or unset in the .env file.
        """
        load_dotenv(ENV_PATH)
        key = get_key(ENV_PATH, key_type.upper())

        if key is None:
            raise TokenNotFound(key_type)

        return key
