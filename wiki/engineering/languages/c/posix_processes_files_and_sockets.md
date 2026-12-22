---
title: "POSIX: Processes, Files, and Sockets in C"
summary: How C programs create processes with fork and exec, pass data through file descriptors and pipes, and talk over the network with sockets, using the POSIX system-call API.
sensitivity: public
skills:
  - ../../../../skills/engineering/languages/c/project_conventions/SKILL.md
external: []
last_verified: 2026-12-11
---

# POSIX: Processes, Files, and Sockets in C

> **In short:** On Unix-like systems a C program reaches the operating system through POSIX system calls. A process copies itself with `fork`, replaces its program with `exec`, and collects a finished child with `wait`. Input and output — files, pipes, terminals, network connections — are all small integers called file descriptors, read and written by the same `read` and `write`. A socket is a file descriptor that happens to carry a network connection.

The C standard library (`fopen`, `printf`) is portable but thin. The real capabilities of a Unix system — starting programs, talking to other processes, serving the network — live in POSIX, standardised by The Open Group. This page is about that layer. It is POSIX, so it applies to Linux, macOS and the BSDs; where a detail is Linux-specific it is marked.

## A file descriptor is just a number

Every open file, pipe, socket and terminal a process holds is named by a non-negative integer. 0, 1 and 2 are standard input, output and error by convention. `open` returns the lowest free one; `read` and `write` move bytes through it regardless of what it points at; `close` releases it. Because the same calls work on everything, a program that reads from a file also reads from a socket or a pipe with no change.

Two rules catch people out. A short `read` is normal: `read` of 4096 bytes may return 100, and the loop must go round again until it returns 0 (end of input). And by default descriptors survive an `exec`, which leaks them into child programs; mark them close-on-exec unless you mean to pass them on.

## fork makes a copy

`fork` creates a near-identical copy of the calling process. It is the one call that returns twice: "On success, the PID of the child process is returned in the parent, and 0 is returned in the child."[^fork] Both processes continue from the same point; the return value is how each tells which it is.

## exec replaces the program

`fork` alone gives two copies of the same program. To run a *different* program, the child calls one of the `exec` family: "execve() executes the program referred to by path. This causes the program that is currently being run by the calling process to be replaced with a new program".[^execve] On success there is nothing to return to — the old program is gone — so "execve() does not return on success".[^execve] Open descriptors stay open across the call unless marked close-on-exec,[^execve] which is how a shell wires up a child's standard input and output before handing over.

## wait reaps the child

A finished child is not gone until its parent collects its exit status with `wait` or `waitpid`, which "wait for state changes in a child of the calling process".[^wait] Until then "the terminated child remains in a 'zombie' state",[^wait] holding a slot in the process table. A long-running parent that forks must reap, or it leaks zombies.

This fork–exec–wait cycle is one runnable example — run a child program and read its exit code:

<!-- check: run -->
```c
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>

int main(void) {
    pid_t pid = fork();
    if (pid < 0) { perror("fork"); return 1; }
    if (pid == 0) {                       // child
        execlp("true", "true", (char *)NULL);
        perror("exec");                   // only reached if exec failed
        _exit(127);
    }
    int status;                           // parent
    if (waitpid(pid, &status, 0) < 0) { perror("waitpid"); return 1; }
    if (WIFEXITED(status))
        printf("child exited with %d\n", WEXITSTATUS(status));
    return 0;
}
```

<!-- check: output -->
```text
child exited with 0
```

The child calls `_exit`, not `return` or `exit`, after a failed `exec`: it is a copy of the parent, and running the parent's `atexit` handlers and flushing its buffers twice would be wrong.

## Pipes connect processes

A pipe is "a unidirectional data channel that can be used for interprocess communication":[^pipe] `pipe()` fills a two-element array with a read end and a write end. Fork after creating it and the two processes share the channel; each closes the end it does not use. Create the pipe with the `O_CLOEXEC` flag to set close-on-exec on both ends at once,[^pipe] so they do not leak through a later `exec`. This is the machinery behind the shell's `|`.

## Sockets are descriptors for the network

A server creates a socket, `bind`s it to an address, `listen`s, then calls `accept`, which "shall extract the first connection on the queue of pending connections, create a new socket"[^accept] and return a fresh descriptor for that one client. The listening socket stays open for the next client; the new descriptor is read and written like any file. A client instead `connect`s its socket to an address. One server usually handles many clients at once by watching all its descriptors with `poll` (or `epoll` on Linux, `kqueue` on the BSDs and macOS) and acting on whichever is ready.

```c
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>

int listen_on(int port) {
    int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) return -1;
    int yes = 1;
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof yes);
    struct sockaddr_in addr = {
        .sin_family = AF_INET,
        .sin_addr.s_addr = INADDR_ANY,
        .sin_port = htons((unsigned short)port),
    };
    if (bind(fd, (struct sockaddr *)&addr, sizeof addr) < 0) { close(fd); return -1; }
    if (listen(fd, 16) < 0) { close(fd); return -1; }
    return fd;                            // ready for accept()
}
```

## Signals interrupt

A signal (a timer, `Ctrl-C`, a dead pipe) can arrive at any moment. A slow system call that a signal interrupts may stop early: "the call fails with the error EINTR",[^signal] and the program is expected to retry it. Inside a signal handler, almost nothing is safe to call — only the functions listed as async-signal-safe[^signal] — so the usual pattern is for the handler to set one `volatile sig_atomic_t` flag and for the main loop to do the real work.

## macOS and Linux

The calls on this page are POSIX and behave the same across Unix-like systems. The differences are at the edges: Linux adds `epoll`, `signalfd` and `clone`; macOS and the BSDs use `kqueue` and lack those Linux extensions. Readiness APIs are the least portable part of a server, so isolate them behind one function.

## Further reading

- The Open Group, [*System Interfaces* (POSIX.1-2024)](https://pubs.opengroup.org/onlinepubs/9799919799/): the authority for every call here.
- The Linux man-pages project, [`fork(2)`](https://man7.org/linux/man-pages/man2/fork.2.html) and its neighbours: the per-call detail, with a NOTES section that lists the traps.

## References

[^fork]: The Linux man-pages project, *fork(2)*, Linux manual page, RETURN VALUE. https://man7.org/linux/man-pages/man2/fork.2.html (accessed 2026-12-11).
[^execve]: The Linux man-pages project, *execve(2)*, Linux manual page, DESCRIPTION. https://man7.org/linux/man-pages/man2/execve.2.html (accessed 2026-12-11).
[^wait]: The Linux man-pages project, *wait(2)*, Linux manual page, DESCRIPTION and NOTES. https://man7.org/linux/man-pages/man2/waitpid.2.html (accessed 2026-12-11).
[^pipe]: The Linux man-pages project, *pipe(2)*, Linux manual page, DESCRIPTION. https://man7.org/linux/man-pages/man2/pipe.2.html (accessed 2026-12-11).
[^accept]: The Open Group, *accept*, POSIX.1-2024 System Interfaces. https://pubs.opengroup.org/onlinepubs/9799919799/functions/accept.html (accessed 2026-12-11).
[^signal]: The Linux man-pages project, *signal(7)*, Linux manual page. https://man7.org/linux/man-pages/man7/signal.7.html (accessed 2026-12-11).
