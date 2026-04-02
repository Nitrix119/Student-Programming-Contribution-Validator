import sys
from key_manager import KeyManager

if __name__ == '__main__':
    if len(sys.argv) == 3:
        KeyManager.set_token_cli(sys.argv[1], sys.argv[2])
        sys.exit(0)

    else:
        print("Incorrect usage. Try: set_token [TOKEN_NAME] [TOKEN]")
