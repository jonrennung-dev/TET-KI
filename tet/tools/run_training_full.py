#!/usr/bin/env python3
"""Run the training script and capture output."""
import subprocess
import sys
import time

start_time = time.time()
proc = subprocess.Popen(
    [sys.executable, "train_torch.py", "--size", "nano", "--quick-test"],
    cwd=r"<Projektverzeichnis>",
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
    bufsize=1
)

# Read output line by line until training completes
while True:
    output = proc.stdout.readline()
    if output == '' and proc.poll() is not None:
        break
    if output:
        print(output.strip())
        # Flush stdout
        sys.stdout.flush()

proc.wait()
elapsed = time.time() - start_time
print(f"\nTraining finished with exit code: {proc.returncode}")
print(f"Total time: {elapsed:.1f} seconds")