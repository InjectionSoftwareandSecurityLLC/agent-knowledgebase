#!/usr/bin/env python3
"""Check the code samples in wiki articles and skills by compiling or running them.

  code_check.py PAGE.md [FOLDER ...] [@LIST] [--quiet] [--bin DIR] [--python EXE]

Every fenced block with a language it knows is checked. Without a marker:
  go        whole files: go vet; fragments: must parse
  python    must compile
  c, cpp    blocks with an #include: compiled with -Wall -Wextra, no warnings allowed
  rust      blocks with fn main: compiled
  js, ts    node --check (syntax only)
  sh, bash  bash -n               hcl  terraform fmt (parses)
  json, yaml, toml                must parse
Other languages, and fragments that can't stand alone, are counted as unchecked.

A marker on the line above the fence (invisible on the site) changes that:
  <!-- check: run -->            also run it; it must exit 0. Go and Python files
                                 that define tests run under go test and pytest.
                                 SQL runs in an in-memory SQLite database.
  <!-- check: types -->          TypeScript: a whole file that passes tsc --strict
  <!-- check: output -->         this block is the exact stdout of the last run block
  <!-- check: fails -->          it must NOT compile or must exit non-zero
  <!-- check: skip: REASON -->   not checked, and the report says why

It executes the pages' code, so use it only on pages this knowledgebase wrote.
Each block gets its own temporary folder and 60 seconds. Standard library only;
--bin adds a folder to PATH (tsc), --python picks the interpreter (one with pytest).
Exit status 1 if any block fails.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

FENCE = re.compile(r"^([ \t]*)(`{3,}|~{3,})([\w+#-]*)[^\n]*\n(.*?)^\1\2[ \t]*$", re.S | re.M)
MARK = re.compile(r"<!--\s*check:\s*(\w+)(?::\s*(.*?))?\s*-->\s*$")
ALIAS = {"golang": "go", "py": "python", "python3": "python", "javascript": "js", "mjs": "js", "typescript": "ts",
         "bash": "sh", "shell": "sh", "zsh": "sh", "c++": "cpp", "rs": "rust", "terraform": "hcl", "yml": "yaml"}
UNCHECKED = "unchecked"


def sh(cmd, cwd, stdin=None, env=None):
    try:
        r = subprocess.run(cmd, cwd=cwd, input=stdin, capture_output=True, text=True, timeout=60,
                           env={**os.environ, **(env or {})})
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "timed out after 60 seconds"


def put(d, name, code):
    path = os.path.join(d, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(code)
    return path


def check_go(code, d, run, _):
    if not re.search(r"^package \w+", code, re.M):
        for wrapped in ("package p\n" + code, "package p\nfunc _() {\n" + code + "\n}\n"):
            rc, _o, err = sh(["gofmt", "-e"], d, wrapped)
            if rc == 0:
                return 0, "", ""
        return rc, "", err
    test = "testing.T" in code or "testing.B" in code or "testing.F" in code
    put(d, "go.mod", "module sample\n\ngo 1.26\n")
    put(d, "sample_test.go" if test else "main.go", code)
    env = {"GOFLAGS": "-mod=mod", "GOTOOLCHAIN": "local", "GOPROXY": "off"}
    rc, out, err = sh(["go", "vet", "."], d, env=env)
    if rc or not run:
        return rc, out, err
    return sh(["go", "test", "-count=1", "."] if test else ["go", "run", "."], d, env=env)


def check_python(code, d, run, python):
    test = bool(re.search(r"^(async )?def test_", code, re.M))
    put(d, "test_sample.py" if test else "sample.py", code)
    f = "test_sample.py" if test else "sample.py"
    rc, out, err = sh([python, "-c", f"import ast,sys;ast.parse(open('{f}').read())"], d)
    if rc or not run:
        return rc, out, err
    return sh([python, "-m", "pytest", "-q", f] if test else [python, f], d)


def check_c(code, d, run, _, cc="clang", ext="c", std="c23"):
    if "#include" not in code:
        return UNCHECKED, "", "fragment"
    put(d, f"sample.{ext}", code)
    flags = [f"-std={std}", "-Wall", "-Wextra", "-Werror", "-pthread"]
    if "main(" not in code:
        return sh([cc, *flags, "-c", f"sample.{ext}", "-o", "sample.o"], d)
    san = ["-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"] if run else []
    rc, out, err = sh([cc, *flags, *san, f"sample.{ext}", "-o", "sample", "-lm"], d)
    return (rc, out, err) if rc or not run else sh(["./sample"], d)


def check_cpp(code, d, run, p):
    return check_c(code, d, run, p, "clang++", "cpp", "c++23")


def check_rust(code, d, run, _):
    if "fn main" not in code and "#[test]" not in code:
        return UNCHECKED, "", "fragment"
    put(d, "sample.rs", code)
    test = ["--test"] if "#[test]" in code else []
    rc, out, err = sh(["rustc", "--edition", "2024", "-D", "warnings", "-A", "dead_code", *test, "sample.rs", "-o", "sample"], d)
    return (rc, out, err) if rc or not run else sh(["./sample"], d)


def check_js(code, d, run, _):
    put(d, "sample.mjs", code)
    rc, out, err = sh(["node", "--check", "sample.mjs"], d)
    if rc or not run:
        return rc, out, err
    return sh(["node", *(["--test"] if "node:test" in code else []), "sample.mjs"], d)


def check_ts(code, d, run, _):
    put(d, "sample.mts", code)
    if run:
        if not shutil.which("tsc"):
            return UNCHECKED, "", "tsc not found: pass --bin"
        rc, out, err = sh(["tsc", "--strict", "--noEmit", "--target", "esnext", "--module", "nodenext",
                           "--lib", "esnext,dom,dom.iterable", "--types", "", "sample.mts"], d)
    else:
        rc, out, err = sh(["node", "--no-warnings", "-e", "require('module').stripTypeScriptTypes("
                           "require('fs').readFileSync('sample.mts', 'utf8'))"], d)
    return (rc, out, err) if rc or run is not True else sh(["node", "sample.mts"], d)


def check_sh(code, d, run, _):
    put(d, "sample.sh", code)
    rc, out, err = sh(["bash", "-n", "sample.sh"], d)
    return (rc, out, err) if rc or not run else sh(["bash", "sample.sh"], d)


def check_hcl(code, d, run, _):
    return sh(["terraform", "fmt", "-no-color", "-"], d, code)


def check_sql(code, d, run, _):
    return sh(["sqlite3", "-bail", ":memory:"], d, code) if run else (UNCHECKED, "", "sql without run")


def check_data(lang):
    def check(code, *_):
        try:
            if lang == "json":
                json.loads(code)
            elif lang == "toml":
                import tomllib
                tomllib.loads(code)
            else:
                import yaml
                list(yaml.safe_load_all(code))
        except ImportError:
            return UNCHECKED, "", "no parser installed"
        except Exception as e:  # noqa: BLE001 - any parse error is the finding
            return 1, "", str(e)
        return 0, "", ""
    return check


CHECKS = {"go": check_go, "python": check_python, "c": check_c, "cpp": check_cpp, "rust": check_rust, "js": check_js,
          "ts": check_ts, "sh": check_sh, "hcl": check_hcl, "sql": check_sql,
          **{k: check_data(k) for k in ("json", "yaml", "toml")}}


def page_blocks(text):
    for m in FENCE.finditer(text):
        before = text[:m.start()].rstrip("\n").rsplit("\n", 1)[-1]
        mark = MARK.search(before)
        indent = m.group(1)
        code = re.sub(r"(?m)^" + re.escape(indent), "", m.group(4)) if indent else m.group(4)
        lang = m.group(3).lower()
        yield text.count("\n", 0, m.start()) + 1, ALIAS.get(lang, lang), mark and mark.group(1), mark and mark.group(2), code


def check_page(path, python):
    """(failures, counts, notes) for one page."""
    fails, notes, last = [], [], None
    n = {"checked": 0, "run": 0, UNCHECKED: 0}
    for line, lang, mark, why, code in page_blocks(open(path, encoding="utf-8").read()):
        where = f"{path}:{line} ({lang or 'no language'})"
        if mark and mark not in ("run", "output", "fails", "skip", "types"):
            fails.append(f"{where}: unknown marker {mark!r}")
        elif mark == "skip":
            n[UNCHECKED] += 1
            notes.append(f"{where}: skipped: {why or 'NO REASON GIVEN'}")
        elif mark == "output":
            want, got = ([ln.rstrip() for ln in t.strip().split("\n")] for t in (code, last or ""))
            if last is None:
                fails.append(f"{where}: an output block needs a run block before it")
            elif want != got:
                fails.append(f"{where}: output differs; the program printed:\n" + "\n".join(got[:20]))
            else:
                n["checked"] += 1
        elif lang not in CHECKS:
            if lang not in ("", "text", "console"):
                notes.append(f"{where}: no checker for this language")
            n[UNCHECKED] += 1
        else:
            with tempfile.TemporaryDirectory() as d:
                try:
                    rc, out, err = CHECKS[lang](code, d, "types" if mark == "types" or (mark == "fails" and lang == "ts") else mark in ("run", "fails"), python)
                except FileNotFoundError as e:
                    rc, out, err = UNCHECKED, "", f"{e.filename} is not installed"
            if rc == UNCHECKED:
                n[UNCHECKED] += 1
                if mark:
                    fails.append(f"{where}: marked {mark} but it couldn't be checked ({err})")
                else:
                    notes.append(f"{where}: {err}")
            elif mark == "fails":
                n["checked"] += 1
                if rc == 0:
                    fails.append(f"{where}: marked fails, but it succeeded")
            elif rc:
                fails.append(f"{where}: exit {rc}\n" + (err + out).strip()[:900])
            else:
                n["checked"] += 1
                if mark == "run":
                    n["run"] += 1
                    last = out
    return fails, n, notes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pages", nargs="+")
    ap.add_argument("--quiet", action="store_true", help="failures and totals only")
    ap.add_argument("--bin", action="append", default=[], help="folder to add to PATH (repeatable)")
    ap.add_argument("--python", default=sys.executable, help="interpreter for Python samples")
    a = ap.parse_args()
    os.environ["PATH"] = os.pathsep.join(a.bin + [os.environ["PATH"]])
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "research"))
    from cite_review import expand_pages
    total, bad = {"checked": 0, "run": 0, UNCHECKED: 0}, 0
    for page in expand_pages(a.pages):
        fails, n, notes = check_page(page, a.python)
        bad += len(fails)
        for k in total:
            total[k] += n[k]
        for f in fails:
            print(f"✗ {f}")
        if not a.quiet:
            for note in notes:
                print(f"  - {note}")
    print(f"code: {total['checked']} blocks checked ({total['run']} run), {total[UNCHECKED]} unchecked, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
