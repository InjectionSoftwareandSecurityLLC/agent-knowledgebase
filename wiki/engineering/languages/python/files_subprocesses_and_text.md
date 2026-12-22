---
title: Files, Subprocesses and Text in Python
summary: How to handle paths with pathlib, which encoding applies when you read and write text, how to write files safely, and how to run other programs without shell injection.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/python/script_or_cli/SKILL.md
external: []
last_verified: 2026-12-11
---

# Files, Subprocesses and Text in Python

> **In short:** Use `pathlib.Path` for paths and always pass `encoding="utf-8"` when reading or writing text, because the default has changed between versions. Write a temporary file and `os.replace` it into place so readers never see a half-written file. Run other programs with `subprocess.run([...])`, a list of arguments with no shell, and with `check=True` and a `timeout`. Treat archive member names and filenames from outside as untrusted.

## Paths with pathlib

`pathlib.Path` joins with `/`, and has methods for reading, writing, listing and globbing. `Path.read_text(encoding=None, errors=None, newline=None)` returns the decoded contents of a file.[^pathlib] It replaces most uses of `os.path` string handling. A path is an object, not a string: it keeps platform separators right, and `p.suffix`, `p.stem` and `p.parent` take it apart.

Two cautions. `Path("data") / user_supplied` with an absolute `user_supplied` discards the left side: joining with an absolute path replaces everything before it. And `..` components can climb out of a directory. When a name comes from outside, resolve the result and check it with `is_relative_to` before using it.[^pathlib]

## Text and encodings

A file holds bytes. A text-mode `open()` decodes them, and which encoding it uses when you do not say has changed. The docs for the built-in `open` say: in text mode, if `encoding` is not specified, UTF-8 is used by default, and if Python's UTF-8 mode is disabled, the locale encoding is used.[^open] That sentence describes Python 3.15. Before it, the default was the platform's locale encoding, which on some systems is not UTF-8. The 3.15 release notes recommend always passing `encoding` explicitly, for compatibility between versions.[^w315] The opt-in `-X warn_default_encoding` makes Python emit `EncodingWarning` wherever the default is used.[^cmdline]

So: write `open(path, encoding="utf-8")` and `path.read_text(encoding="utf-8")` every time. If you need the system's choice, say so with `encoding="locale"`.[^open] For binary data (images, archives, hashes), use `"rb"` and `"wb"`: no decoding happens.

## Writing files safely

A program that crashes halfway through `write_text` leaves a truncated file. The usual fix is to write to a temporary file in the same directory, then rename it over the target. `os.replace(src, dst)` renames, replaces an existing file silently if permissions allow, and if successful the rename is atomic, which the docs describe as a POSIX requirement. It may fail if the two paths are on different filesystems,[^os] which is why the temporary file belongs beside the target and not in `/tmp`.

For scratch space, `tempfile.TemporaryDirectory()` creates a directory and removes it when the `with` block ends.[^tempfile]

## Running other programs

`subprocess.run` is the main interface. Its security notes say the library does not implicitly call a system shell, so all characters, including shell metacharacters, can safely be passed to child processes as arguments. If you call the shell with `shell=True`, quoting everything correctly is your job, to avoid shell injection, and `shlex.quote()` helps on some platforms.[^sub-sec] The safe default is therefore a list:

<!-- check: run -->
```python
import os
import subprocess
import sys
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    name = "report; echo INJECTED.txt"
    target = root / name
    target.write_text("café\n", encoding="utf-8")

    result = subprocess.run(
        [sys.executable, "-c", "import sys; print(len(open(sys.argv[1], encoding='utf-8').read()))", str(target)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=30,
    )
    print(result.stdout.strip())

    tmp_file = root / "out.json.tmp"
    tmp_file.write_text("{}\n", encoding="utf-8")
    os.replace(tmp_file, root / "out.json")
    print(sorted(p.name for p in root.iterdir()))

try:
    subprocess.run([sys.executable, "-c", "raise SystemExit(3)"], check=True)
except subprocess.CalledProcessError as exc:
    print("exit", exc.returncode)

try:
    subprocess.run([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.2)
except subprocess.TimeoutExpired:
    print("timed out")
```

<!-- check: output -->
```text
5
['out.json', 'report; echo INJECTED.txt']
exit 3
timed out
```

The file name with `; echo INJECTED` in it is passed through as one argument and nothing runs it. The child printed 5, the length of `"café\n"`. The program shows the habits to copy:

- **A list of arguments**, not a string. With `shell=True` a string is a shell command line, and any untrusted piece inside it can inject commands.[^sub-sec]
- **`check=True`** raises `CalledProcessError` when the exit status is non-zero. Without it a failed command goes unnoticed.[^sub]
- **`timeout=`** raises `TimeoutExpired` if the process does not finish, after killing the child and waiting for it, in the case of `run()`.[^sub]
- **`capture_output=True, text=True`** to get stdout and stderr as strings. Add `encoding="utf-8"` since `text=True` otherwise decodes with the default.
- **`sys.executable`** to run Python itself, so the child uses the same interpreter and venv.

Use `shell=True` only when you need shell features such as pipes, and then only with constant strings or arguments quoted by `shlex.quote`. Often the pipe can be replaced with two `subprocess.run` calls and Python code in between.

## Archives from outside

`tarfile.extractall` needs care because member names can point outside the target directory. The docs describe extraction filters. Since Python 3.14 the default filter is `data`, which refuses dangerous features such as links to absolute paths.[^tar] Before 3.14 the default was equivalent to `fully_trusted`, meaning no protection. On older versions pass `filter="data"` yourself, checking `hasattr(tarfile, "data_filter")`.[^tar] The `zipfile.Path` class does not sanitise member names: the docs make it the caller's job to validate them, since they may be absolute or contain `..` components.[^zip]

## Traps

- **Relying on the default encoding.** It differs between Python versions and systems.
- **Truncated output files** after a crash. Write to a temporary file, then `os.replace`.
- **`shell=True` with a formatted string.** This is how command injection happens.
- **Ignoring the exit status.** Use `check=True`.
- **No timeout.** A hung child hangs your program.
- **Reading a huge file with `read_text()`.** It loads it all into memory. Iterate over lines of an open file instead.
- **Joining untrusted names onto a base directory** without checking the result stays inside it.

[^pathlib]: Python documentation, [pathlib: Object-oriented filesystem paths](https://docs.python.org/3/library/pathlib.html) (accessed 2026-12-11).
[^open]: Python documentation, [Built-in Functions: open()](https://docs.python.org/3/library/functions.html#open) (accessed 2026-12-11).
[^w315]: Python documentation, [What's new in Python 3.15](https://docs.python.org/3/whatsnew/3.15.html), "Other language changes" (accessed 2026-12-11).
[^cmdline]: Python documentation, [Command line and environment](https://docs.python.org/3/using/cmdline.html), `-X warn_default_encoding` (accessed 2026-12-11).
[^os]: Python documentation, [os: Miscellaneous operating system interfaces](https://docs.python.org/3/library/os.html#os.replace), `os.replace` (accessed 2026-12-11).
[^tempfile]: Python documentation, [tempfile: Generate temporary files and directories](https://docs.python.org/3/library/tempfile.html) (accessed 2026-12-11).
[^sub-sec]: Python documentation, [subprocess: Security Considerations](https://docs.python.org/3/library/subprocess.html#security-considerations) (accessed 2026-12-11).
[^sub]: Python documentation, [subprocess: Subprocess management](https://docs.python.org/3/library/subprocess.html) (accessed 2026-12-11).
[^tar]: Python documentation, [tarfile: Read and write tar archive files](https://docs.python.org/3/library/tarfile.html) (accessed 2026-12-11).
[^zip]: Python documentation, [zipfile: Work with ZIP archives](https://docs.python.org/3/library/zipfile.html) (accessed 2026-12-11).
