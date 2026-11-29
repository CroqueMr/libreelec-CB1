"""A modal video control owns composited video even over the fullscreen window."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

from test_native_video_source import TREE

class PausedScreensaverTests(unittest.TestCase):
    def test_modal_video_aperture_over_fullscreen(self):
        source = (TREE / "xbmc/application/Application.cpp").read_text()
        admission = source.split("GetWindowedVideoComposite().BeginFrame(", 1)[1].split(");", 1)[0]
        program = r"""
#include "guilib/WindowedVideoComposite.h"
#include <iostream>

struct Graphics
{
  bool fullscreen;
  bool IsFullScreenVideo() const { return fullscreen; }
};
struct WindowManager
{
  bool dialog;
  bool HasVisibleModalDialog() const { return dialog; }
};
struct Service
{
  Graphics graphics;
  WindowManager manager;
  Graphics& GetGfxContext() { return graphics; }
  WindowManager& GetWindowManager() { return manager; }
};
struct CServiceBroker
{
  static Service* GetWinSystem()
  {
    static Service service;
    return &service;
  }
  static Service* GetGUI() { return GetWinSystem(); }
};
struct Player
{
  bool rendering;
  bool layer;
  bool IsRenderingVideo() const { return rendering; }
  bool IsRenderingVideoLayer() const { return layer; }
};

bool Aperture(bool fullscreen, bool dialog, bool videoControl, bool compositing,
              bool guiWillRender, bool videoLayer = false, bool rendering = true)
{
  auto* service = CServiceBroker::GetWinSystem();
  service->graphics.fullscreen = fullscreen;
  service->manager.dialog = dialog;
  Player player{rendering, videoLayer};
  auto* appPlayer = &player;
  CWindowedVideoComposite frame;
  frame.BeginFrame(
""" + admission + r"""
  );
  const CRect view(0, 0, 3840, 2160);
  if (videoControl)
  {
    frame.BeginControl(view, view, 0.75f, 255);
    frame.Queue(view);
    frame.EndControl();
  }
  const auto owner = frame.TakeOwner();
  return owner && owner->view == view && !frame.TakeOwner();
}

int main()
{
  // The screensaver from a normal window already works.
  if (!Aperture(false, true, true, true, true))
    return 1;
  // A fullscreen underlay alone, or a modal with no video control,
  // must leave the ordinary fullscreen RenderEx path as owner.
  if (Aperture(true, false, false, true, true) ||
      Aperture(true, true, false, true, true))
    return 2;
  // Other renderer types or absent GUI walk never claim the deferred pass.
  if (Aperture(true, true, true, false, true) ||
      Aperture(true, true, true, true, false) ||
      Aperture(true, true, true, true, true, true) ||
      Aperture(true, true, true, true, true, false, false))
    return 3;
  // The official add-on's full-size modal remains over the previous
  // fullscreen playback window; its opaque backdrop needs the aperture.
  const bool presented = Aperture(true, true, true, true, true);
  std::cout << "paused fullscreen -> modal aperture owner: " << presented << std::endl;
  return presented ? 0 : 4;
}
"""
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / ("paused-saver.exe" if os.name == "nt" else "paused-saver")
            compiler = shutil.which("c++") or shutil.which("g++")
            build = subprocess.run([compiler, "-std=c++20", "-I", str(TREE / "xbmc"),
                                    "-x", "c++", "-", "-o", str(binary)],
                                   input=program, text=True, capture_output=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

if __name__ == "__main__":
    unittest.main()
