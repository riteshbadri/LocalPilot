import {
  getCurrentWindow,
  currentMonitor,
  primaryMonitor,
} from "@tauri-apps/api/window";

import { PhysicalPosition } from "@tauri-apps/api/dpi";

const WINDOW_MARGIN = 24;

export async function positionWindowBottomRight() {
  try {
    const appWindow = getCurrentWindow();

    // Find the monitor associated with this window.
    let monitor = await currentMonitor();

    // If unavailable, fall back to the primary monitor.
    if (!monitor) {
      monitor = await primaryMonitor();
    }

    if (!monitor) {
      console.warn("Could not detect a monitor.");
      return;
    }

    // Get the actual window dimensions, including title bar.
    const windowSize = await appWindow.outerSize();

    // Get the usable monitor area, excluding taskbar.
    const workArea = monitor.workArea;

    // Calculate bottom-right coordinates.
    const x =
      workArea.position.x +
      workArea.size.width -
      windowSize.width -
      WINDOW_MARGIN;

    const y =
      workArea.position.y +
      workArea.size.height -
      windowSize.height -
      WINDOW_MARGIN;

    // Move the window.
    await appWindow.setPosition(
      new PhysicalPosition(x, y)
    );

  } catch (error) {
    console.error("Failed to position LocalPilot:", error);
  }
}