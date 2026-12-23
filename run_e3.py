"""Study harness. The implementation lives in revision/E3_kit/run_e3.py."""
import os
import runpy

runpy.run_path(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "revision", "E3_kit", "run_e3.py"),
    run_name="__main__",
)
