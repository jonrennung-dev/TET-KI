#!/usr/bin/env python3
import subprocess
import sys

# Run the training with quick-test mode (5 epochs, nano model)
proc = subprocess.Popen(
    [sys.executable, "train_torch.py", "--size", "nano", "--quick-test"],
    cwd=r"<Projektverzeichnis>",
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
    bufsize=1
)

# Read output line by line
while True:
    output = proc.stdout.readline()
    if output == '' and proc.poll() is not None:
        break
    if output:
        print(output.strip())

proc.wait()
print(f"Training finished with exit code: {proc.returncode}")