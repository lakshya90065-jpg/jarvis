"""JARVIS v2 entry point (GUI by default, or --cli for terminal mode)."""

from __future__ import annotations

import argparse
import sys


def main() -> None:
    parser = argparse.ArgumentParser(description="JARVIS v2 — Auto Code Fixer & App Controller")
    parser.add_argument("--cli", action="store_true", help="Run in interactive terminal mode")
    args = parser.parse_args()

    if args.cli:
        from jarvis_v2.agent import JarvisV2Agent

        agent = JarvisV2Agent(status_callback=lambda s: print(f"  [{s}]"))
        print("J.A.R.V.I.S. v2 CLI (Auto Code Fixer + Gmail + WhatsApp + Instagram)")
        while True:
            try:
                user_input = input("\nYou> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if user_input.lower() in ("exit", "quit"):
                break
            if user_input:
                print(f"\nJARVIS v2> {agent.run(user_input)}")
    else:
        from jarvis_v2.ui import launch_gui_v2

        launch_gui_v2()


if __name__ == "__main__":
    sys.exit(main())
