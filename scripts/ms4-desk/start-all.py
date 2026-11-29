#!/usr/bin/env python3
# Run this milestone helper with the Python 3 interpreter on PATH.
# Describe the foreground alternative for supervising the four local services.
"""Optional single foreground launcher for the same four local services."""
# Signal each child process group during coordinated shutdown.
import os

# Find the adjacent shell launcher regardless of the caller’s current directory.
from pathlib import Path

# Handle termination signals and stop process groups owned by this launcher.
import signal

# Probe loopback ports before starting processes that need them.
import socket

# Launch and supervise the component shell processes.
import subprocess

# Write diagnostics and expose the outcome as a shell exit status.
import sys

# Pause between child-process and port-readiness checks.
import time

# Find the component launcher beside this supervisor so it works from any directory.
RUN = Path(__file__).with_name("run.sh")
# Reserve the four published ports for the resolver, RAG, orchestrator and Desk.
PORTS = (18000, 18001, 18080, 18100)


# Check whether a service already accepts TCP connections on a required port.
def listening(port):
    # Attempt a quick loopback connection.
    try:
        # Use a half-second limit so startup can check every port promptly.
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            # A connected socket indicates that something is already listening.
            return True
    # Handle an unused or inaccessible socket.
    except OSError:
        # Report that the port did not accept the probe.
        return False


# Route SIGTERM through the same shutdown path as Ctrl+C.
def terminate(_number, _frame):
    # Interrupt the supervisor loop and trigger cleanup.
    raise KeyboardInterrupt


# Supervise the four local listening ports and retain control of shutdown for the processes started here.
# Start and monitor the child service groups and shut down only those it launched.
def main():
    # Find every required port currently accepting a connection.
    occupied = [str(p) for p in PORTS if listening(p)]
    # Refuse to start competing processes on occupied ports.
    if occupied:
        # List the conflicting ports so the owner can identify an existing stack.
        print(
            "Local port(s) already in use: " + ", ".join(occupied) +
            # Suggest reusing or stopping that stack before choosing this launcher.
            ". Reuse the running terminals or stop those services before using all.",
            file=sys.stderr,
        )
        # Signal a startup conflict to the shell.
        return 1
    # Keep a handle to each launched process for checking and cleanup.
    children = {}

    # Start one named component using the existing shell launcher.
    def start(name, *args):
        # Give the child its own process group so its descendants can be stopped together.
        children[name] = subprocess.Popen(["bash", str(RUN), name, *args], start_new_session=True)

    # Detect a component that exits while the stack should be running.
    def check_children():
        # Inspect each named child started by this supervisor.
        for name, child in children.items():
            # Poll the process without blocking the others.
            status = child.poll()
            # A numeric status means the child has stopped.
            if status is not None:
                # Identify the failed service and its exit code to the operator.
                raise RuntimeError(f"{name} exited ({status}). See its messages above.")

    # Install unified termination handling before launching children.
    signal.signal(signal.SIGTERM, terminate)
    # Protect startup and supervision with a cleanup path.
    try:
        # Start the local RAG process and index restore.
        start("rag")
        # Start the resolver/orchestrator pair with refreshed schema metadata.
        start("upstream", "--refresh")
        # The upstream launcher may be creating the Python environment shared with Desk.
        # Wait for the orchestrator TCP port before starting the Desk.
        while not listening(18080):
            # Fail promptly if an upstream service exits during startup.
            check_children()
            # Pause briefly between orchestrator port probes.
            time.sleep(0.5)
        # Launch the Desk when its API dependency is listening.
        start("desk")
        # Print the readiness-check command for the second terminal.
        print("When RAG prints Ready, run 'bash scripts/ms4-desk/run.sh check' in another terminal.", flush=True)
        # Keep supervising until a signal or child failure occurs.
        while True:
            # Check that all owned services are still alive.
            check_children()
            # Sleep briefly between process checks.
            time.sleep(1)
    # Handle Ctrl+C or the translated termination signal.
    except KeyboardInterrupt:
        # Return success for an intentional shutdown.
        return 0
    # Handle startup errors and unplanned child exits.
    except (OSError, RuntimeError) as exc:
        # Send the failure reason to the terminal's error stream.
        print(exc, file=sys.stderr)
        # Use a failing shell status for an unexpected shutdown.
        return 1
    # Always clean up owned children, even after partial startup.
    finally:
        # Walk only the service processes created above.
        for child in children.values():
            # Attempt a graceful process-group shutdown.
            try:
                # Deliver SIGTERM to the child and its descendants.
                os.killpg(child.pid, signal.SIGTERM)
            # Accept a race in which the process group already exited.
            except ProcessLookupError:
                # Continue cleanup of the remaining groups.
                pass
        # Wait for each child's shutdown after signaling all groups.
        for child in children.values():
            # Allow a grace period before forced cleanup.
            try:
                # Wait up to ten seconds for the child to finish.
                child.wait(timeout=10)
            # Handle a component that missed the shutdown deadline.
            except subprocess.TimeoutExpired:
                # Name the slow process group before forcing shutdown.
                print(f"Stopping owned service group {child.pid} after shutdown timed out.", file=sys.stderr)
                # Attempt to stop the entire remaining group.
                try:
                    # Force termination of the owned group that exceeded the timeout.
                    os.killpg(child.pid, signal.SIGKILL)
                # Ignore a group that exited during the escalation.
                except ProcessLookupError:
                    # Continue if another process already completed its shutdown.
                    pass
                # Reap the child to complete the supervisor's process cleanup.
                child.wait()


# Run the command-line workflow only when invoked as a script.
if __name__ == "__main__":
    # Return the workflow’s final status code to the invoking shell.
    sys.exit(main())
