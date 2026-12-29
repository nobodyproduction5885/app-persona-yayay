#!/usr/bin/env bash
# The three legacy dispatch workflows are absent from this project.
# Keep old callers from sending requests to the previous repository.
printf '%s\n' 'Manual dispatch is retired. See .github/workflows/public-source.yml for the current push and pull request checks.' >&2
exit 2
