"""Run an adapter with only its own checkout, declared files and credentials."""
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import tempfile


def docker_host():
    endpoint = os.environ.get("DOCKER_HOST") or subprocess.check_output(
        ["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
        text=True).strip()
    if not endpoint.startswith("unix://"):
        raise ValueError("replay requires a local Docker socket")
    return endpoint


def configure(plan):
    roles = plan.get("sandbox", {})
    if set(roles) != {"worker", "judge", "probe"}:
        raise ValueError("configure sandbox images for worker, judge and probe")
    for role, config in roles.items():
        if set(config) - {"image", "env", "network"}:
            raise ValueError(f"unexpected sandbox options: {role}")
        if role == "probe" and (config.get("env") or config.get("network")):
            raise ValueError("probes must run offline without credentials")
        for name in config.get("env", []):
            if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name) or name not in os.environ:
                raise ValueError(f"missing or invalid {role} environment variable: {name}")
        if not config.get("image") or not all(isinstance(a, str) for a in plan[role]):
            raise ValueError(f"missing image or invalid command for {role}")
    # Never pull a mutable tag during a study.
    host = docker_host()
    for config in roles.values():
        config["image"] = subprocess.check_output(
            ["docker", "--host", host, "image", "inspect", "--format", "{{.Id}}",
             "--", config["image"]], text=True).strip()


def call(plan, role, request, cwd, log):
    config = plan["sandbox"][role]
    name = "replay-" + secrets.token_hex(12)
    with tempfile.TemporaryDirectory() as home:
        # An empty Docker config also prevents automatic host proxy injection.
        docker = ["docker", "--config", home, "--host", docker_host()]
        env = {"PATH": os.environ["PATH"], "HOME": home}
        args = ["run", "--name", name, "--rm", "-i", "--pull=never", "--read-only",
                "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=256",
                "--user", f"{os.getuid()}:{os.getgid()}", "--tmpfs", "/tmp",
                "--network", "bridge" if config.get("network") else "none",
                "-e", "HOME=/tmp", "--workdir", "/work",
                "--mount", f"type=bind,src={cwd},dst=/work"]
        for key in config.get("env", []):
            args.extend(["-e", key])
            env[key] = os.environ[key]
        # Only inputs explicitly named in this role's command cross the boundary.
        cmd = list(plan[role])
        for i, arg in enumerate(cmd):
            if arg in plan["inputs"]:
                cmd[i] = f"/inputs/{i}/{Path(arg).name}"
                args.extend(["--mount", f"type=bind,src={arg},dst={cmd[i]},readonly"])
        args.extend(["--entrypoint", cmd[0], config["image"], *cmd[1:]])
        with log.with_suffix(".stderr").open("x") as err, log.open("xb") as out:
            try:
                subprocess.run(docker + args, env=env, input=json.dumps(request).encode(),
                               stdout=out, stderr=err, timeout=request["timeout"] + 30,
                               check=True)
            except BaseException:
                subprocess.run(docker + ["rm", "-f", name], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                raise
    return json.loads(log.read_bytes())
