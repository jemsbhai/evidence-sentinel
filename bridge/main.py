"""Evidence Sentinel bridge CLI.

Usage:
  python3 main.py                      interactive mode (auto-detect board)
  python3 main.py --simulate           run against the software twin
  python3 main.py --demo               scripted storm demo
  python3 main.py --demo --simulate    demo with no hardware at all
  python3 main.py --replay             print the decision log
  python3 main.py --port /dev/ttyUSB0  explicit serial port

Interactive mode uses an LLM when ANTHROPIC_API_KEY or OPENAI_API_KEY is
set, and plain keyword commands otherwise (status / all clear / alarm /
red on / green off / stop).
"""
import argparse
import sys

import agent
from governor import Governor, replay
from serial_link import SerialLink, SimLink, autodetect_port


def main():
    ap = argparse.ArgumentParser(description="Evidence Sentinel bridge")
    ap.add_argument("--port", help="serial port (default: auto-detect)")
    ap.add_argument("--simulate", action="store_true", help="use the software twin, no hardware")
    ap.add_argument("--demo", action="store_true", help="run the scripted demo")
    ap.add_argument("--replay", action="store_true", help="print the decision log and exit")
    ap.add_argument("--log", default="decisions.jsonl", help="decision log path")
    ap.add_argument("--speak", action=argparse.BooleanOptionalAction,
                    help="read status aloud on Windows (on by default in the demo)")
    args = ap.parse_args()
    speak_status = args.demo if args.speak is None else args.speak

    if args.replay:
        replay(args.log)
        return

    if args.simulate:
        link = SimLink()
        print("link: SIMULATOR (no hardware)")
    else:
        port = args.port or autodetect_port()
        if not port:
            print("No serial port found. Plug in the ESP32, or run with --simulate.")
            sys.exit(1)
        link = SerialLink(port)
        print(f"link: {port}")

    governor = Governor(log_path=args.log)

    if args.demo:
        try:
            agent.run_demo(link, governor, simulated=args.simulate, speak_status=speak_status)
        finally:
            link.close()
        return

    use_llm = agent.llm_available()
    print("mode:", "LLM agent" if use_llm else "keyword commands (no API key set)")
    print("Type commands ('status', 'all clear', 'alarm', 'red on', 'stop'), or 'quit'.")
    history = []
    while True:
        try:
            text = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text:
            continue
        if text.lower() in ("quit", "exit"):
            break
        if speak_status and text.lower() == "status":
            agent.execute(link, governor, {"action": "get_status"}, speak_status=True)
            continue
        if use_llm:
            try:
                agent.run_llm_turn(link, governor, text, history)
                continue
            except Exception as e:
                print(f"LLM turn failed ({e}); falling back to keywords for this input.")
        action = agent.keyword_action(text)
        if action is None:
            print("  (not understood; try 'status', 'all clear', 'alarm', 'red on', 'stop')")
        else:
            agent.execute(link, governor, action, speak_status=speak_status)
    link.close()


if __name__ == "__main__":
    main()
