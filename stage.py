"""Chanel's stage server (model picker + stage). Started by stage_launch.py; runs on Windows and the Mac.

Loads no brain, voice or GPU model: it only plays the approved body clips listed in logs/body/samples/index*.json.
"""
import sys

from tango.body_clips import run

if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else None)
