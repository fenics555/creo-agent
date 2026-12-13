# -*- coding: utf-8 -*-
"""self_diag.py — самодиагностика PLM Reader V236."""
import json
import os
import sys

import plm_bridges


def default_paths():
    return plm_bridges.default_paths()


def check(paths=None):
    paths = default_paths() if paths is None else paths
    return plm_bridges.health(paths)


def run(paths=None):
    return check(paths)


def main(argv=None):
    argv = list(argv if argv is not None else sys.argv[1:])
    as_json = "--json" in argv
    result = check()
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("self_diag: " + ("ok" if result.get("ok") else "problem"))
        for issue in result.get("issues", []):
            print(" - " + issue)
    return result


if __name__ == "__main__":
    main()
