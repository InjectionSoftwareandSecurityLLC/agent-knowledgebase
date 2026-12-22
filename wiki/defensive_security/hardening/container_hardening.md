---
title: Container Hardening
summary: "How to run Docker containers with less power than they get by default: non-root users, dropped capabilities, read-only filesystems, a protected daemon socket, rootless mode, scanned images, and the Kubernetes Pod Security Standards for when you scale."
sensitivity: public
skills:
  - ../../../skills/defensive_security/hardening/harden_containers/SKILL.md
external: []
last_verified: 2026-12-19
---

# Container Hardening

> **In short:** A container is a process that shares the host's kernel, so its isolation is only as strong as the settings you give it. Run as a non-root user, drop all Linux capabilities and add back only what is needed, use a read-only filesystem, never mount the Docker socket, publish ports to loopback unless they must be public, keep the default seccomp profile, scan images, and consider rootless mode.

Containers feel like small virtual machines, but they are ordinary Linux processes with namespaces and limits around them. OWASP's Docker cheat sheet puts it directly: used correctly Docker can improve security, but "certain misconfigurations can reduce security levels or introduce new vulnerabilities."[^owasp] Because "containers share the host's kernel", a vulnerable host kernel means vulnerable containers.[^owasp] What a container is and how images are built is in [containers_and_images](../../engineering/infrastructure/containers_and_images.md); this page is the security baseline for running them.

## The references

- **OWASP Docker Security Cheat Sheet**, a numbered list of rules (0 to 13) that this page follows.[^owasp]
- **Docker's own security documentation** on rootless mode, user namespace remapping, seccomp and the daemon's attack surface.[^docker-sec]
- **CIS Docker Benchmark.** The CIS Benchmarks page lists a Docker benchmark (version 1.9.1 on 2026-12-19).[^cis] The OWASP sheet names Docker Bench for Security among the tools that detect Docker misconfigurations.[^owasp]
- **NIST SP 800-190** (container security), which the OWASP sheet cites for rebuilding and retiring images.[^owasp]

## Run containers with less

### A non-root user

OWASP: "Configuring the container to use an unprivileged user is the best way to prevent privilege escalation attacks."[^owasp] It can be set at run time (`-u`), at build time with a `USER` line, or by remapping user IDs.[^owasp] Docker agrees that the best way to prevent in-container privilege escalation is to run the application as an unprivileged user.[^userns] The Dockerfile side is in [containers_and_images](../../engineering/infrastructure/containers_and_images.md#who-the-process-runs-as).

### Capabilities: drop all, add back few

By default Docker "starts containers with a restricted set of capabilities", which break the root/non-root split into finer pieces; a web server that only needs ports below 1024 can be given `net_bind_service` instead of root.[^docker-sec] OWASP recommends going further: drop all capabilities and add only those required, and never use the `--privileged` flag, which "will add ALL Linux kernel capabilities to the container."[^owasp]

### No new privileges

Run images with `--security-opt=no-new-privileges`; OWASP says this "will prevent the container from gaining new privileges via setuid or setgid binaries."[^owasp]

### A read-only filesystem

OWASP: "Run containers with a read-only filesystem using --read-only flag", adding a `tmpfs` for scratch space where the app must write, and mounting volumes read-only (`:ro`) when they are only read.[^owasp] An attacker who gets code execution then cannot drop a binary into the image's filesystem.

### Resource limits

Memory, CPU, process counts and file descriptors can all be limited; OWASP: "The best way to avoid DoS attacks is by limiting resources."[^owasp] A runaway or abused container then cannot starve the host or its neighbours.

### Seccomp and other security modules

Do not turn off the default profile: OWASP's advice is "do not disable default security profile!", and to start from Docker's default seccomp profile, adding AppArmor or SELinux where available.[^owasp] Docker's default profile is an allowlist of permitted system calls.[^seccomp] The documented way to turn it off is `--security-opt seccomp=unconfined`, which belongs in a lab, not in production.[^seccomp]

### One example

This Compose file applies the above to a web service. The key names are from the Compose specification.[^compose]

<!-- check: skip: needs Docker to run it -->
```yaml
services:
  web:
    image: registry.example.com/web:1.4.2
    user: "10001:10001"
    read_only: true
    tmpfs:
      - /tmp
    cap_drop:
      - ALL
    security_opt:
      - no-new-privileges:true
    mem_limit: 512m
    pids_limit: 200
    ports:
      - "127.0.0.1:8080:8080"
```

The reverse proxy on the host (or a mesh VPN) reaches port 8080 on loopback; nothing else can. Pin the image by version, and by digest where you can, so a rebuilt tag cannot change under you ([supply_chain_integrity](../devsecops/supply_chain_integrity.md)).

## The Docker daemon is root

Docker's security page warns that the daemon needs root privileges unless you opt in to rootless mode, and that "only trusted users should be allowed to control your Docker daemon", because a container can be started with the host's `/` directory shared and the container can then change the host filesystem without restriction.[^docker-sec] Three rules follow:

1. **Never expose the daemon on TCP without TLS.** OWASP: running the daemon with `-H tcp://0.0.0.0:...` exposes "unencrypted and unauthenticated direct access to the Docker daemon."[^owasp]
2. **Never mount `/var/run/docker.sock` into a container** (including CI runners and dashboards that ask for it). OWASP: "Giving someone access to it is equivalent to giving unrestricted root access to your host", and mounting it read-only does not help, because the API still accepts requests that modify containers or the host.[^owasp]
3. **Treat membership of the `docker` group as root.** That follows from the quotation above: anyone who can control the daemon can mount the host.

### Rootless mode and user namespaces

Docker's rootless mode "lets you run the Docker daemon and containers as a non-root user to mitigate potential vulnerabilities in the daemon and the container runtime."[^rootless] The alternative, `userns-remap`, maps root in the container to an unprivileged high user ID on the host, but with it "the Docker daemon still runs as root."[^userns] Rootless mode is the stronger choice when you can accept its limits (check the prerequisites page: it needs `newuidmap` and subordinate ID ranges).[^rootless] Both belong on a host where one tenant's workloads share a machine with another's. For very strong isolation, OWASP also points to VM-based containers.[^owasp]

## The network side

- **Do not publish what only another container needs.** Containers on a user-defined network reach each other by name. OWASP notes that inter-container connectivity is on by default on the `docker0` bridge, and recommends custom networks over turning it off with `--icc=false`.[^owasp]
- **Published ports bypass `ufw`.** OWASP states that Docker "manages its own iptables and nftables rules directly and bypasses UFW entirely", and recommends binding the host side to `127.0.0.1`.[^owasp] Detail and a verification method are in [attack_surface_management](../network_defense/attack_surface_management.md#the-docker-and-ufw-trap).
- **Databases and model servers get no `ports:` line at all**, unless the host needs them. See [network_segmentation](../network_defense/network_segmentation.md).

## Images and the pipeline

The software inside an image is patched only when the image is rebuilt and redeployed, so keep a regular rebuild cadence and retire old images; OWASP cites NIST SP 800-190 for this.[^owasp] Scanning belongs in the pipeline: scanners "can detect known vulnerabilities, secrets and misconfigurations in container images", and OWASP lists Trivy, Grype and Docker Scout among them.[^owasp] OWASP also lists Dockerfile checks worth automating: a `USER` directive, a pinned base image version, pinned OS package versions, `COPY` over `ADD`, and no piping `curl` into a shell.[^owasp] Wiring scans into CI as gates is in [pipeline_security_gates](../../../skills/defensive_security/devsecops/pipeline_security_gates/SKILL.md).

Secrets do not belong in image layers, environment variables baked at build time or Compose files in the repository; see [secrets_management](../../engineering/secure_coding/secrets_management.md).

## A small check you can run

This script reads `docker compose config --format json` output (a sample is embedded) and flags the settings above. It is a starting point, not a replacement for a benchmark tool.

<!-- check: run -->
```python
import json

SAMPLE = json.loads("""
{"services": {
  "web": {"user": "10001", "read_only": true, "cap_drop": ["ALL"],
          "ports": [{"host_ip": "127.0.0.1", "target": 8080, "published": "8080"}]},
  "db": {"privileged": true,
         "volumes": [{"type": "bind", "source": "/var/run/docker.sock",
                      "target": "/var/run/docker.sock"}],
         "ports": [{"target": 5432, "published": "5432"}]}
}}
""")

def findings(compose):
    out = []
    for name, svc in compose["services"].items():
        if svc.get("privileged"):
            out.append((name, "privileged"))
        for vol in svc.get("volumes", []):
            if "docker.sock" in str(vol.get("source", "")):
                out.append((name, "mounts the Docker socket"))
        for port in svc.get("ports", []):
            if port.get("host_ip") not in ("127.0.0.1", "::1"):
                out.append((name, f"publishes {port['published']} on all interfaces"))
        if not svc.get("user"):
            out.append((name, "no user set (runs as the image default, often root)"))
        if "ALL" not in [c.upper() for c in svc.get("cap_drop", [])]:
            out.append((name, "capabilities not dropped"))
    return out

for name, problem in findings(SAMPLE):
    print(f"{name}: {problem}")
```

<!-- check: output -->
```
db: privileged
db: mounts the Docker socket
db: publishes 5432 on all interfaces
db: no user set (runs as the image default, often root)
db: capabilities not dropped
```

## When you scale to Kubernetes

Kubernetes' **Pod Security Standards** define three cumulative profiles. *Privileged* is "purposely-open, and entirely unrestricted". *Baseline* is "aimed at ease of adoption for common containerized workloads while preventing known privilege escalations". *Restricted* is a "[h]eavily restricted policy, following current Pod hardening best practices."[^k8s-pss] They map onto the settings above: the Restricted profile requires that "Containers must be required to run as non-root users" and disallows adding capabilities beyond a short list,[^k8s-pss] and OWASP shows the equivalent `securityContext` fields (`runAsUser`, `capabilities.drop`, `allowPrivilegeEscalation`, `readOnlyRootFilesystem`).[^owasp] For a single VPS running Compose none of this applies yet; it matters when you adopt a cluster ([kubernetes](../../engineering/infrastructure/kubernetes.md)).

## Common traps

- **`privileged: true` "to make it work".** Find the one capability or device it needs instead.
- **The socket mount for convenience.** Dashboards, CI agents and reverse-proxy auto-discovery often ask for it; each is a root path to the host.
- **Root in the image, because it ran as root in development.**
- **Assuming a container is a security boundary between tenants.** It is a boundary built on a shared kernel; keep customer-facing, untrusted-code workloads off hosts that hold secrets.
- **A scan that nobody reads.** Decide in advance which severities fail a build.

## Further reading

- OWASP Docker Security Cheat Sheet, every rule in full.
- Docker's *Rootless mode*, *Isolate containers with a user namespace* and *Seccomp security profiles* pages.
- NIST SP 800-190, *Application Container Security Guide*, for the full threat model of container systems.

## References

[^owasp]: OWASP Cheat Sheet Series Team, *Docker Security Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Docker_Security_Cheat_Sheet.html (accessed 2026-12-19).
[^docker-sec]: Docker Inc., *Docker security*, Docker documentation (source file in the docker/docs repository, because docs.docker.com failed to load from the authoring machine). https://raw.githubusercontent.com/docker/docs/main/content/manuals/engine/security/_index.md (accessed 2026-12-19).
[^userns]: Docker Inc., *Isolate containers with a user namespace*, Docker documentation (source file in the docker/docs repository). https://raw.githubusercontent.com/docker/docs/main/content/manuals/engine/security/userns-remap.md (accessed 2026-12-19).
[^rootless]: Docker Inc., *Rootless mode*, Docker documentation (source file in the docker/docs repository). https://raw.githubusercontent.com/docker/docs/main/content/manuals/engine/security/rootless/_index.md (accessed 2026-12-19).
[^seccomp]: Docker Inc., *Seccomp security profiles for Docker*, Docker documentation (source file in the docker/docs repository). https://raw.githubusercontent.com/docker/docs/main/content/manuals/engine/security/seccomp.md (accessed 2026-12-19).
[^compose]: Compose Specification, *Compose file reference*, compose-spec/compose-spec repository. https://raw.githubusercontent.com/compose-spec/compose-spec/main/spec.md (accessed 2026-12-19).
[^cis]: Center for Internet Security, *CIS Benchmarks*. https://www.cisecurity.org/cis-benchmarks (accessed 2026-12-19).
[^k8s-pss]: The Kubernetes Authors, *Pod Security Standards*, Kubernetes documentation. https://kubernetes.io/docs/concepts/security/pod-security-standards/ (accessed 2026-12-19).
