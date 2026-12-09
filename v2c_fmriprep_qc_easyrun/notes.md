# Notes

## Current issue
The setup script stops at Docker step 3/7 with an error:

```
tools/setup.sh: line 201: auto: unbound variable
```

This is caused by the setup script treating `fmriprep.mem_mb` as a numeric value even when it is set to `auto`.

## Planned changes

1. Fix the Docker setup bug in `tools/setup.sh`.
   - Ensure `auto` values are handled safely instead of being treated as shell variables.
   - Keep the intended logic for checking Docker memory limits.

2. Confirm the project config values are valid.
   - Review `resources/templates/config.yaml`.
   - Replace problematic `auto` values with explicit safe defaults for initial setup if needed.

3. Re-run the project setup script and verify it proceeds past Docker and into later steps.

4. Check whether a project config file is created under `projects/<name>/config.yaml` and whether the setup completes fully.

5. Continue debugging any subsequent issues in the order they appear.
   - Each fix will be applied one problem at a time.
   - We will verify after each fix before moving on.

## Working approach
- One fix at a time.
- Verify with the relevant command after each change.
- Keep the setup progress documented here.
- Prefer minimal changes that address the exact root cause.
