# MSK-05: frozen EdgeTAM candidate evaluation (plan only)

No model, source package, supporting dependencies, original clips or
outputs are downloaded by this plan. Do not run it until the owner agrees
to the exact artifacts and the resource gate permits inference. Existing
MSK-05 acceptance remains unchanged (1 complete / 1 partial / 8 refused
on the full native corpus).

## Provenance and isolated dependency boundary

- CVPR 2025 [EdgeTAM paper](https://arxiv.org/abs/2501.07256);
  [Meta official source, pinned revision](https://github.com/facebookresearch/EdgeTAM/tree/7711e012a30a2402c4eaab637bdb00a521302c91).
- [Official Apache-2.0 model card](https://huggingface.co/facebook/EdgeTAM);
  [pinned official checkpoint](https://huggingface.co/facebook/EdgeTAM/resolve/14d7ecc48c656b94e5184519f698cd5386c5a2bf/edgetam.pt).
  Exact size **56,116,523 bytes**, SHA-256
  `ed2d4850b8792c239689b043c47046ec239b6e808a3d9b6ae676c803fd8780df`.
  Verify against the publisher's model API metadata before loading;
  refuse other weights/revisions. Source and model licensing: Apache 2.0.
- Existing Mac QA PyTorch 2.16.0 / torchvision 0.29.2 imports succeed,
  MPS built and available, Python 3.13.3. NumPy 2.5.5, Pillow 13.0.0,
  tqdm 4.70.2 and OpenCV-headless are installed in the known separate
  model-experiment environment. Do not launch the paused project or
  modify its virtual environment. If approved, consume only its installed
  third-party package path read-only from an isolated QA subprocess;
  never add that project's source directory to import paths.
- Pinned source requirements: `hydra-core>=1.3.2`, `iopath>=0.1.10`
  are missing, as is `timm==1.0.15` (the official RepViT backbone
  requires it). Their transitive dependencies include OmegaConf, ANTLR,
  portalocker and Hugging Face Hub. Exact compatible wheel/source
  inventory and total additional size must be staged and approved before
  installation; this document authorizes none. Do not install the demo,
  Gradio, notebook or CoreML conversion extras. Load frames from a
  temporary JPEG directory, which does not require the optional decord
  MP4 decoder. Disable optional CUDA extension compilation.
- **Important:** the pinned upstream
  `sam2/modeling/backbones/timm.py` calls `create_model(..., pretrained=True)`.
  This would attempt a second remote pretrained model download. An
  isolated copy of that one file must change the exact flag to
  `pretrained=False` before model construction; retain the upstream
  architecture/configuration and official checkpoint. Require the
  complete official `torch.load(..., weights_only=True)` state load
  with no missing/unexpected keys and no extra network requests, in an
  enforced offline subprocess. If the complete weight load fails, stop;
  do not fetch another model, relax strict loading, or initialize
  missing weights silently. This is a documented offline dependency
  adaptation, not a new trained model.

## Fixed fixture protocol (not executed)

Use only the three already reviewed public non-sensitive objects named
`ball`, `pendula`, and `pivot` in the existing fixture JSONs. Each
original must be explicitly supplied by absolute local pathname, regular
nonsymlink file <=32MiB matching its exact fixture SHA-256. No arbitrary
media, preexisting protected source, person tracking, identification,
inference of occluded geometry, or restoration of concealed content.
Never send footage to another service. Keep source media private; use
only disposable working directories; no media or model binaries in Git.

Freeze the following settings before any inference result:

1. Use the original frozen native render stages: manifest source start,
   duration, output 320×180/30fps H.264 CRF15, audio removed, FFmpeg one
   thread. Decode at 6fps with `fps=6:round=up`; retain native 320×180
   pixels; numbered JPEG files at fixed quality 95 in the isolated
   temporary folder. Ball 20 frames; pendula and pivot 27 frames each.
   Reject >32 frames, unexpected dimensions/count, nonfinite values,
   or partial decode. The previous chromatic candidate used 144×96
   analysis pixels, so this differs in model input preparation only:
   compare on the same 320×180 native annotation coordinates.
2. One object ID; use only the existing `trackerSeed` box on frame 0
   (not the annotation box). No extra points, class text, object
   reinitialization, test-label correction or manual per-frame prompts.
   Normal predictor/config at 1024×1024, float32; no CUDA/autocast or
   quality-specific tuning. Run forward propagation once with offload
   video and state to CPU; wait for all expected frames. No re-run to
   improve measured accuracy.
3. Read positive output-mask logits (>0) as visible foreground. Use
   bounding envelope of all positive pixels on native 320×180 frame
   grid (exclusive right/bottom); do not pick a more favorable component
   after seeing labels. Refuse an empty mask or malformed/nonfinite
   output on any expected frame; report failure explicitly, not crop
   an inferred whole object. No smoothing of failures or hidden region
   reconstruction.
4. Compare visible boxes against every original independent annotation
   with the exact prior camera metrics. At non-analysis timestamps
   interpolate adjacent complete 6fps boxes onto the native 30fps label
   time, including the first label; do not claim those are independent
   observations. A missing/non-observed frame is not silently replaced.
   Report coverage, minimum/median IoU, maximum center-pixel error, and
   count of labels violating IoU >=0.65 or center error <=10px. Complete
   iff all unchanged annotations meet both; partial iff some fail;
   refused iff no valid complete candidate. Preserve per-clip failure
   reason. This is a frozen retrospective comparison, not a new blind
   holdout: no relabel or retune from its outcomes.
5. Evaluate predicted geometry separately from native mask representability.
   Existing translation/similarity masks cannot match many ball/pendula
   sizes even at perfect center; the protected independent-width/height
   workbench is a separate manual geometry and render path. A successful
   segmentation envelope alone is **not** a native workflow integration;
   require future independent replay of geometry/render and fresh
   rights-cleared holdout before acceptance. Symmetric rotation is not
   measured by an AABB. The blade/pendula can have articulated or
   disconnected visible components and the model may select the wrong
   semantic part. Occlusion changes visible extent; never infer a
   concealed object's full shape.

## Resource and offline safety

Run only one clip at a time in a disposable process on M1/16GiB, under
the same shared QA03 lease/cooldown and three quiet checks. No live app
launch, no modification of existing packages, no network in descendants
(including timm). Use nice >=12 (prefer 19), ≥90s idle initially,
≥15s while active, system free ≥65% initially and ≥45% during,
outside CPU ≤200%, no outside FFmpeg/FFprobe, and ≥6GiB disk free.
Monitor process-tree RSS ≤4,000MiB and MPS driver allocated memory
≤2,048MiB; an unavailable required measurement stops the candidate.
At 1024px float32 RGB, 32 input frames alone are about 384MiB before
features, model state, activations, cached tensors and shared-memory
pressure; MPS offload lowers device allocations but does not create
additional physical RAM. These are stop gates, not a known feasibility
benchmark. Check per-frame MPS memory in worker; outside supervisor
samples tree and system resources once per second and terminates only
the isolated worker on a violation. MPS timeout 180s/clip. CPU fallback
may run once in a new isolated worker **only** for a specific unsupported
MPS operation, not poor tracking, memory violation, timeout or user
activity; require a fresh quiet check, same guard, and timeout 300s.
No residual background retry. No new app mode, checkpoint, release or
feature-status change based on this plan alone.
