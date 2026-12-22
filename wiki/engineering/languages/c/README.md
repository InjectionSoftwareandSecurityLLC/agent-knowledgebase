---
sensitivity: public
---

# C

How the C language and its tools behave, and the traps that bite in real code. The matching how-to skills are in [skills/engineering/c](../../../../skills/engineering/languages/c/README.md).

| Article | What it covers |
|---|---|
| [Compilation and Linking](compilation_and_linking.md) | Translation units, headers, object files, static and shared libraries, symbols |
| [Memory and Pointers](memory_and_pointers.md) | Storage duration, stack and heap, ownership, arrays versus pointers |
| [Undefined Behavior](undefined_behavior.md) | What it is, why the compiler exploits it, and the common kinds |
| [Integers and Conversions](integers_and_conversions.md) | Integer types, promotion, signed/unsigned conversion, overflow |
| [Strings and Buffers](strings_and_buffers.md) | NUL-terminated strings, bounds, and the safe ways to copy and format |
| [Error Handling and Cleanup](error_handling_and_cleanup.md) | Return codes, errno, single-exit cleanup, and what C23 adds |
| [Structs, Alignment and the ABI](structs_alignment_and_abi.md) | Layout, padding, alignment, and calling conventions |
| [Build Systems](build_systems.md) | Make, CMake, Ninja, pkg-config and compile_commands.json |
| [Warnings, Sanitizers and Static Analysis](warnings_sanitizers_and_static_analysis.md) | Compiler warnings, ASan/UBSan, and static analyzers |
| [Debugging Native Code](debugging_native_code.md) | Debuggers, Valgrind, core dumps and syscall tracing |
| [POSIX: Processes, Files and Sockets](posix_processes_files_and_sockets.md) | fork, exec, wait, file descriptors, pipes and sockets |
| [Threads and Atomics](threads_and_atomics.md) | pthreads, C11 threads, data races, atomics and memory orders |
| [C Standards: C99 to C23](c_standards_c99_to_c23.md) | What each standard added, and what to turn on today |
| [Hardening Flags](hardening_flags.md) | Compiler and linker options that make bugs loud and contained |
