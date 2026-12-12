import subprocess
result = subprocess.run(
    ["python", "train_torch.py", "--size", "small"],
    cwd=r"<Projektverzeichnis>",
)
print(f"Exit code: {result.returncode}")