/**
 * Take Screenshot Tool — captures the Xvfb display and uploads to control plane.
 *
 * Uses ImageMagick's `import` to capture the root window of the virtual display.
 */
import { tool } from "@opencode-ai/plugin"
import { z } from "zod"
import { execFileSync } from "node:child_process"
import { bridgeFetch, extractError } from "./_bridge-client.js"

export default tool({
  name: "take-screenshot",
  description:
    "Capture a screenshot of the virtual desktop (Xvfb display). Returns a URL to the uploaded screenshot image. Useful for verifying visual state of browser or desktop applications.",
  args: {},
  async execute() {
    try {
      // Capture the root window of DISPLAY=:99 as PNG to stdout
      const pngBuffer = execFileSync("import", ["-window", "root", "png:-"], {
        env: { ...process.env, DISPLAY: ":99" },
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

      if (!response.ok) {
        const errorMessage = await extractError(response)
        return `Failed to upload screenshot: ${errorMessage} (HTTP ${response.status})`
      }

      const result = await response.json()
      return `Screenshot captured and uploaded.\n\n  URL: ${result.url}\n  ID:  ${result.id}`
    } catch (error) {
      return `Failed to take screenshot: ${error instanceof Error ? error.message : String(error)}`
    }
  },
})
