# Offline deploy gate tests

Run the parser tests with Python 3:

```sh
python3 -B -m unittest discover -s plugins/builder/salesforce-development/tests -p test_sf_shim.py -v
```

On Linux or macOS with Bash and Python 3 on PATH, run the complete suite:

```sh
python3 -B -m unittest discover -s plugins/builder/salesforce-development/tests -v
```

The gate tests use a temporary HOME and a fake `sf` executable. The fake accepts
only the local `org list` read and rejects every other CLI command. No Salesforce
account, credentials, deployment or deletion is needed. They exercise both the
Claude and Codex confirmation paths through the real Bash gate.
