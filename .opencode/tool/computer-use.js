/**
 * Computer Use Tool — general desktop control via xdotool.
 *
 * Provides mouse and keyboard actions against the XFCE desktop (Xvfb display :99).
 * After each action a screenshot is taken so the model can see the result.
 */
import { tool } from "@opencode-ai/plugin"
import { z } from "zod"
import { execFileSync } from "node:child_process"
import { bridgeFetch, extractError } from "./_bridge-client.js"

const DISPLAY = ":99"

/** Capture a screenshot and upload it. Returns the URL string or null. */
async function captureScreenshot() {
  try {
    const pngBuffer = execFileSync("import", ["-window", "root", "png:-"], {
      env: { ...process.env, DISPLAY },
      maxBuffer: 10 * 1024 * 1024,
    })

    const response = await bridgeFetch("/screenshots", {
      method: "POST",
      headers: {
        "Content-Type": "image/png",
        "Content-Length": String(pngBuffer.length),
      },
      body: pngBuffer,
    })

    if (!response.ok) return null
    const result = await response.json()
    return result.url
  } catch {
    return null
  }
}

export default tool({
  name: "computer-use",
  description:
    "Control the desktop environment — click, type, press keys, move the mouse, or take a screenshot. Each action returns a screenshot showing the result.",
  args: {
    action: z
      .enum([
        "screenshot",
        "click",
        "double_click",
        "right_click",
        "type",
        "key",
        "move",
        "scroll_up",
        "scroll_down",
      ])
      .describe("The action to perform"),
    x: z.number().optional().describe("X coordinate for click/move actions"),
    y: z.number().optional().describe("Y coordinate for click/move actions"),
    text: z.string().optional().describe("Text to type (for 'type' action)"),
    key_combo: z
      .string()
      .optional()
      .describe("Key combo for 'key' action (e.g. 'Return', 'ctrl+c', 'alt+F4')"),
    clicks: z.number().optional().describe("Number of scroll clicks (default 3)"),
  },
  async execute({ action, x, y, text, key_combo, clicks }) {
    const env = { ...process.env, DISPLAY }

    try {
      switch (action) {
        case "screenshot":
          break // just capture below

        case "click":
          if (x == null || y == null) return "Error: click requires x and y coordinates"
          execFileSync("xdotool", ["mousemove", String(x), String(y), "click", "1"], { env })
          break

        case "double_click":
          if (x == null || y == null) return "Error: double_click requires x and y coordinates"
          execFileSync(
            "xdotool",
            ["mousemove", String(x), String(y), "click", "--repeat", "2", "1"],
            { env }
          )
          break

        case "right_click":
          if (x == null || y == null) return "Error: right_click requires x and y coordinates"
          execFileSync("xdotool", ["mousemove", String(x), String(y), "click", "3"], { env })
          break

        case "type":
          if (!text) return "Error: type requires text"
          execFileSync("xdotool", ["type", "--delay", "12", text], { env })
          break

        case "key":
          if (!key_combo) return "Error: key requires key_combo"
          execFileSync("xdotool", ["key", key_combo], { env })
          break

        case "move":
          if (x == null || y == null) return "Error: move requires x and y coordinates"
          execFileSync("xdotool", ["mousemove", String(x), String(y)], { env })
          break

        case "scroll_up":
          execFileSync("xdotool", ["click", "--repeat", String(clicks ?? 3), "4"], { env })
          break

        case "scroll_down":
          execFileSync("xdotool", ["click", "--repeat", String(clicks ?? 3), "5"], { env })
          break
      }

      // Capture screenshot after every action
      const screenshotUrl = await captureScreenshot()
      const screenshotLine = screenshotUrl
        ? `Screenshot: ${screenshotUrl}`
        : "Screenshot: (capture failed)"

      return `Action '${action}' completed.\n${screenshotLine}`
    } catch (error) {
      return `Action '${action}' failed: ${error instanceof Error ? error.message : String(error)}`
    }
  },
})
