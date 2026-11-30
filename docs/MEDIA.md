# Media downloader and converter

Install **yt-dlp**, **FFmpeg and ffprobe**, and **Deno** as needed. Use **Media downloader** to add an authorized URL. **Inspect formats** reads the extractor's metadata, then presents available formats. Select a quality or format, video or audio output, and any available metadata, subtitle, chapter, thumbnail, or playlist options in the review. Check the title and requested scope before queueing.

yt-dlp extracts stream locations. FFmpeg merges separate audio and video tracks or converts audio when required. Supported services vary by extractor version and by what the server supplies. Removed content, sign-in requirements, DRM, age gates, geo restrictions and service changes can prevent access. No compatibility is promised for all videos on a platform. Use an authorized source that works without a protected browser session. If a known public fixture fails, check versions in **Engine manager** and inspect the reported extractor error.

For a local file open **Media converter → Convert files**. Choose MP4, MKV, WebM, MOV or AVI for video, MP3, AAC, M4A, WAV, FLAC, OGG or Opus for audio, or GIF or JPG for images. Change the audio bitrate, height, frame rate, trim start and duration as needed. The default value leaves those overrides unset. Add alternate audio, normalize audio, copy compatible streams, or supply a metadata title when appropriate. Subtitle embedding requires MKV, MP4 or MOV.

**Test hardware encoders** checks H.264 encoders on your system. Hardware acceleration can be selected for compatible outputs. The converter can fall back to CPU encoding when the selected hardware encoder fails. CPU H.264 offers Balanced, High and Compact quality. FFprobe inspects streams and FFmpeg writes into the job workspace before the application publishes the output. Keep the original input until the result plays and passes verification.

Resource use depends on resolution, codecs, rate and storage. Reducing resolution or frame rate can make a smaller output. Accuracy of cuts and subtitle/container compatibility depend on codec and stream options. [FFmpeg format and encoder reference](https://ffmpeg.org/documentation.html)
