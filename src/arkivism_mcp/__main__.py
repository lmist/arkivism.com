import sys

from arkivism_mcp import main
from arkivism_mcp.cli import main as cli_main

if __name__ == "__main__":
    if len(sys.argv) == 1:
        main()
    else:
        cli_main()
