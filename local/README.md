# Local 0.18.4+

Upstream's `v0.18.4` does not carry blakeblackshear/frigate#24663, which stops
the camera watchdog from buffering raw frames while it resets ffmpeg. That fix
is on `master`, headed for 0.19. This branch is the official `0.18.4` image
with that one backport copied over the top.

Earlier this branch also carried every `master` change since `v0.18.2`, because
upstream had said there would be no further 0.18 release. `v0.18.3` shipped
most of those anyway, so the overlay was down to that single file.

It also raises the GenAI request timeout from 120 s to 300 s
(`frigate/genai/__init__.py`). Frigate starts every review description
request at once, so on a single-slot local llama.cpp server the time an
alert spends queued behind earlier ones counts against the timeout; at
~35 s a request, the fourth alert of a burst timed out.

- `local/build-overlay.sh` stages the changed files and checks that the base
  image still holds the `v0.18.4` version of every file it replaces.
- `.github/workflows/local-build.yml` pushes `ghcr.io/bmrowe/frigate-unraid`.
- `.github/workflows/local-upstream-check.yml` runs weekly and fails either
  when upstream ships a release carrying #24663 (retire this branch and point
  the Unraid template back at `ghcr.io/blakeblackshear/frigate:stable`) or when
  a newer release appears without it (rebase the overlay onto that tag).

Only Python, config and rootfs script changes can ride in the overlay. The
build fails on anything else, such as web UI or Dockerfile changes.

## Rebasing onto a new upstream tag

Rebase in place. The branch stays `local-0.18.3` whatever release it is based
on: `local-build.yml`'s push trigger, its workflow name and this repo's default
branch (which is what runs the weekly check on schedule) are all wired to that
name, so renaming the branch means moving all three or the build never fires
and the check keeps mailing about a release nobody acted on.

    git fetch --no-tags origin "refs/tags/<new tag>:refs/tags/<new tag>"
    git rebase --onto <new tag> <old tag> local-0.18.3
    # update BASE_TAG and BASE_IMAGE in local-build.yml and BASE_TAG in
    # local-upstream-check.yml; get the base image digest with:
    #   skopeo inspect --raw docker://ghcr.io/blakeblackshear/frigate:<version> | shasum -a 256
    #   (or docker manifest inspect ghcr.io/blakeblackshear/frigate:<version>)
    git push --force-with-lease fork local-0.18.3

The push is what builds and moves `ghcr.io/bmrowe/frigate-unraid:latest`, which
the Unraid container tracks, so it rolls forward on its next pull. The outgoing
image stays pullable as `<old version>-local.<short sha>` if the new base
misbehaves.
