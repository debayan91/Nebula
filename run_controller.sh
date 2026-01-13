#!/bin/bash
set -e

echo "Starting Nebula Spark controller..."
source venv/bin/activate
python3 -m nebula_spark.main
