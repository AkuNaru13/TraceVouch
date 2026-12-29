# The third call

From the repository root, with Node, Python, Chrome and FFmpeg installed, run

    npm ci --prefix video/intro
    python video/intro/render.py

Edit index.html for timing and text. The script stages the project logo,
Inter and the installed GSAP bundle in build/intro. Hyperframes checks and
renders 900 frames at 30 fps. FFmpeg muxes the supplied stereo master,
writes frontend/public/walkthrough.mp4 and extracts walkthrough.jpg.

## Rebuild the music, speech and captions

Use an isolated Python 3.13 environment with kokoro-onnx 0.7.0,
numpy 2.5.5 and soundfile 0.14.0. Use the [v1.0 ONNX assets](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0)
under ~/.cache/hyperframes/tts/ with these SHA-256 digests.

- models/kokoro-v1.0.onnx — 7D5DF8ECF7D4B1878015A32686053FD0EEBE2BC377234608764CC0EF3636A6C5
- voices/voices-v1.0.bin — BCA610B8308E8D99F32E6FE4197E7EC01679264EFED0CAC9140FE9C29F1FBF7D

Run `python video/intro/audio.py` from the checkout. It requires the existing
homepage MP4 for its video stream only. It regenerates soundtrack.m4a,
walkthrough.vtt and the MP4, without re-encoding the pictures. Edit the
timed lines in audio.py when revising narration. No API key is required.
See [asset provenance](../../ASSET_PROVENANCE.md).
