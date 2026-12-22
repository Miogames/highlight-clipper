# Changelog

## 3.2.1

- Redesigned desktop interface with sidebar navigation, clip library, presets, progress display, and accent colors.
- Added finished-video links with audio analysis and downloads of selected clip sections.
- Added Gemini model selection, model discovery, connection testing, and fallback when a preferred model is unavailable.
- Added upload history and review controls in the library.
- Fixed Kick chat connections rejected by the server, empty login responses, and socket cleanup on reconnect.
- Restored short-audio scoring, creation of nested output folders, and responsive stopping while a stream is offline.
- Restored checks for both FFmpeg and FFprobe.
- Changed the default recording buffer to a folder beside the application instead of requiring a D: drive.
- Excluded personal settings, presets, and upload history from Git.

### Installation

This is a Windows source release. Install Python 3.12 and FFmpeg, extract the source ZIP,
run `Install dependencies.bat`, then run `Start Highlight Clipper.bat`.
Old standalone executables are not updated by this release.

### Validation

The release suite covers local clip generation with audio/video and a metadata manifest,
short-audio scoring, offline stop handling, upload retries, account setup helpers, and Kick chat frames.
Online services may change independently of this release.
