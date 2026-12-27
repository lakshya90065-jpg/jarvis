"""JARVIS entry point (GUI by default, or --cli for terminal mode)."""

from __future__ import annotations

import argparse
import sys


def run_cli(include_screen: bool = False) -> None:
    from jarvis.agent import JarvisAgent

    agent = JarvisAgent(status_callback=lambda s: print(f"  [{s}]"))
    print("J.A.R.V.I.S. CLI Mode (type 'exit' to quit, '/screen <msg>' to attach screenshot, '/teach name: steps' to teach)")
    print(f"Configured providers: {agent.config.configured_providers() or ['NONE (set env vars or ~/.jarvis/config.json)']}")
    print(f"Public APIs loaded: {len(agent.apis.entries)}")

    while True:
        try:
            user_input = input("\nYou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nShutting down JARVIS.")
            break
        if not user_input:
            continue
        if user_input.lower() in ("exit", "quit"):
            break

        scr = include_screen
        if user_input.startswith("/screen "):
            scr = True
            user_input = user_input[8:].strip()

        reply = agent.run(user_input, include_screen=scr, speak_reply=True)
        print(f"\nJARVIS> {reply}")


def main() -> None:
    parser = argparse.ArgumentParser(description="JARVIS AI Assistant")
    parser.add_argument("--cli", action="store_true", help="Run in interactive terminal mode")
    parser.add_argument("--screen", action="store_true", help="Attach screen capture in CLI mode")
    args = parser.parse_args()

    if args.cli:
        run_cli(include_screen=args.screen)
    else:
        from jarvis.ui import launch_gui

        launch_gui()


if __name__ == "__main__":
    sys.exit(main())
