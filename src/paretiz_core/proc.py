"""Windowless subprocesses (Ek N, user complaint: console windows popping up over the game on the desktop).

Every subprocess started by paretiz_core goes through run() / popen() here. On Windows they pass CREATE_NO_WINDOW
(short-lived tools: ssh, scp, git, powershell, python probes) or DETACHED_PROCESS | CREATE_NO_WINDOW |
CREATE_NEW_PROCESS_GROUP (long-lived detached jobs); a detached job without a console would otherwise make every child
console program (ssh.exe, scp.exe) open a new visible window.  On POSIX the flags are ignored.
"""

from __future__ import annotations

import os
import subprocess

CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200


def no_window_flags(detached: bool = False) -> int:
    if os.name != "nt":
        return 0
    return CREATE_NO_WINDOW | ((DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP) if detached else 0)


def _kw(kw: dict, detached: bool) -> dict:
    if os.name == "nt":
        kw["creationflags"] = kw.get("creationflags", 0) | no_window_flags(detached)
        if detached:   # DETACHED_PROCESS and CREATE_NO_WINDOW are exclusive in CreateProcess: keep the windowless one
            kw["creationflags"] &= ~DETACHED_PROCESS
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0   # SW_HIDE
        kw["startupinfo"] = si
    return kw


def run(args, **kw):
    return subprocess.run(args, **_kw(kw, False))


def popen(args, detached: bool = False, **kw):
    return subprocess.Popen(args, **_kw(kw, detached))
