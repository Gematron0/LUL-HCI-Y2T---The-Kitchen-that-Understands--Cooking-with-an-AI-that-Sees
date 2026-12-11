import re
import subprocess
import sys
import tempfile
from pathlib import Path

LinuxOnly = re.compile(r"^\s*(nvidia-|cuda-|triton)", re.IGNORECASE)


def FilterRequirements(Lines, IsLinux: bool) -> list:
    """The lines of requirements.txt that can be installed on this computer."""
    if IsLinux:
        return list(Lines)
    return [Line for Line in Lines if not LinuxOnly.match(Line)]


def main(Arguments) -> int:
    File = Path(__file__).resolve().parent / "requirements.txt"
    Lines = File.read_text(encoding="utf-8").splitlines()
    Kept = FilterRequirements(Lines, sys.platform.startswith("linux"))
    print(f"{len(Kept)} of {len(Lines)} lines of requirements.txt fit this computer ({len(Lines) - len(Kept)} left out)")

    if "--dry-run" in Arguments:
        return 0

    with tempfile.TemporaryDirectory() as Folder:
        Filtered = Path(Folder) / "requirements-this-computer.txt"
        Filtered.write_text("\n".join(Kept) + "\n", encoding="utf-8")
        # "python -m pip" is always the pip of the python that runs this script (the one of the .venv when it is active)
        return subprocess.call([sys.executable, "-m", "pip", "install", "-r", str(Filtered)])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
