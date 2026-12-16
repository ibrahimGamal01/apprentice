# Imaging and video

Load this for crops, aspect ratios, codecs, image formats, video pipelines and media processing.

## Think about

- **Exact geometry.** Aspect ratios, crop windows, frame rates and the subject's position inside the crop. Encoders such as H.264 with 4:2:0 chroma need whole, even pixel dimensions: a half pixel is not a crop. `python3 tools/crop.py --help` computes the window and its edges.
- **Never cut away the subject.** When a crop would lose it, show the whole image over a blurred fill made from the same image (scaled to cover, blurred, slightly darkened), with the sharp image fitted on top.
- **Why artifacts happen.** Explain the mechanism (block transforms, chroma subsampling, quantization, resampling) before the fix, then give exact settings.
- **Fix named defects in the current phase** (cuts, captions, transitions, colour) and prove each fix side by side with the reference.
- **Prove a technique on different footage,** people and styles, not only on the examples that already work.
- **Size media pipelines** with one job's measured demand times concurrency, per resource, with `tools/capacity.py`. Name the limiting resource and the queue that absorbs bursts.
- **Privacy:** state where faces or private data need protection, what is kept, for how long, and who can see the unblurred original.

## Worked cases

`playbook.md` holds rules learned from {name}'s real video work.
