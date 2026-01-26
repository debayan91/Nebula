import os
import runpy
from dotenv import load_dotenv

load_dotenv(override=True)

state_file = "nebula_state.json"
if os.path.exists(state_file):
    os.remove(state_file)
    print("Cleared previous state")

runpy.run_module("nebula_spark.main", run_name="__main__")
