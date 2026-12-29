# Local 0.19

The official 0.19 dev image at `26e80fa` with one change: review and object
descriptions go to the GenAI provider one at a time (`frigate/genai/__init__.py`).

Frigate starts every description request at once. On a single-slot local
llama.cpp server a burst queues at the server, and the time spent waiting counts
against the 120 s request timeout. Queueing in Frigate means the timeout measures
the request itself, however long the line. Review summaries and chat skip the
queue. Upstream declined a configurable timeout in discussion #25082 and floated
a request pool instead; drop this branch if that ships.

The backports the 0.18 branch carried (#24663, #24884, #24728, #24988) are all in
this base already.

- `local/build-overlay.sh` stages the changed files and checks that the base image
  still holds the base commit's version of every file it replaces.
- `.github/workflows/local-build-0.19.yml` pushes `ghcr.io/bmrowe/frigate-unraid:0.19`.
  It never moves `:latest`, which stays on 0.18 as the way back.

To move to a newer 0.19 build, rebase onto its commit and update `BASE_COMMIT`,
`BASE_VERSION` and `BASE_IMAGE` in the workflow:

    git fetch origin dev
    git rebase --onto <new commit> <old commit> local-0.19
