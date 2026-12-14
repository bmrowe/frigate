# Local 0.18.4+

Upstream's `v0.18.4` does not carry blakeblackshear/frigate#24663, which stops
the camera watchdog from buffering raw frames while it resets ffmpeg. That fix
is on `master`, headed for 0.19. This branch is the official `0.18.4` image
with that one backport copied over the top.

Earlier this branch also carried every `master` change since `v0.18.2`, because
upstream had said there would be no further 0.18 release. `v0.18.3` shipped
most of those anyway, so the overlay was down to that single file.

It also sends review and object descriptions to the GenAI provider one at a
time (`frigate/genai/__init__.py`). Frigate starts every description request
at once, so on a single-slot local llama.cpp server a burst queued at the
server, and the time spent waiting counted against the 120 s request timeout:
at ~35 s a request, the fourth alert in a row timed out. Raising the timeout
only moves that limit; queueing in Frigate means the timeout measures the
request itself, however long the line. Review summaries (asked for from the UI)
and chat skip the queue. Upstream declined a configurable timeout in
discussion #25082 and floated a request pool instead.

It also carries blakeblackshear/frigate#24988, which is on `dev` for 0.19.
Training let Keras enlarge dataset crops to 224x224 with nearest neighbor while
inference uses cv2's bilinear resize. For a crop much smaller than 224 px the
two look different enough that a state model fits every training image and
still reports one state for every live frame: `pool_shade_corner` (a 40x75 crop)
answered Open for all 62 of its Closed images. With the backport, two training
runs on the same dataset each got 60 or more of 62 Closed and all 24 Open right.
Retrain any model whose crop is far from 224 px after this lands.

Two more `dev` fixes ride along. blakeblackshear/frigate#24884 stops
`stop_all_ffmpeg` from calling `communicate()` on the detect ffmpeg while the
capture thread is still reading its stdout, which could buffer duplicate frames
without bound or hang the stop on a config restart or a stalled camera. It sits
next to the #24663 watchdog backport in `frigate/video/ffmpeg.py`.
blakeblackshear/frigate#24728 makes recording retention check every review item
whose window covers a segment instead of only the first: with alerts kept in
`all` mode and detections in `motion` mode, a quiet segment covered by both was
deleted on the detection's terms once continuous retention expired. Its tests
were adapted to 0.18.4's two-value `end_time_cache`.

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
