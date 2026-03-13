/**
 * Browser Use Tool — control a headed Chromium browser on the virtual display.
 *
 * Supports navigation, clicking, typing, scrolling, JS evaluation, and screenshots.
 * Uses Playwright with a singleton browser instance running on DISPLAY=:99.
 */
import { tool } from "@opencode-ai/plugin"
import { z } from "zod"
import { bridgeFetch, extractError } from "./_bridge-client.js"

// Singleton browser and page
let _browser = null
let _page = null

async function ensureBrowser() {
  if (_browser && _browser.isConnected()) return _page

  // Dynamic import — Playwright is installed globally in the sandbox image
  const { chromium } = await import("playwright")
  _browser = await chromium.launch({
    headless: false,
    args: [
      "--no-sandbox",
      "--disable-gpu",
      "--disable-dev-shm-usage",
    ],
    env: { ...process.env, DISPLAY: ":99" },
  })
  const context = await _browser.newContext({
    viewport: { width: 1280, height: 720 },
  })
  _page = await context.newPage()
  return _page
}

async function uploadScreenshot(pngBuffer) {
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
    throw new Error(`Upload failed: ${errorMessage} (HTTP ${response.status})`)
  }

  return response.json()
}

export default tool({
  name: "browser-use",
  description:
    "Control a headed Chromium browser on the virtual desktop. Supports actions: navigate (go to URL), click (click element by CSS selector), type (type text into element), screenshot (capture page), evaluate (run JavaScript), scroll (scroll page up/down).",
  args: {
    action: z
      .enum(["navigate", "click", "type", "screenshot", "evaluate", "scroll"])
      .describe("The browser action to perform."),
    url: z
      .string()
      .optional()
      .describe("URL to navigate to. Required for 'navigate' action."),
    selector: z
      .string()
      .optional()
      .describe("CSS selector for the target element. Required for 'click' and 'type' actions."),
    text: z
      .string()
      .optional()
      .describe("Text to type into the element. Required for 'type' action."),
    script: z
      .string()
      .optional()
      .describe("JavaScript code to evaluate in the page context. Required for 'evaluate' action."),
    direction: z
      .enum(["up", "down"])
      .optional()
      .describe("Scroll direction. Required for 'scroll' action. Defaults to 'down'."),
    amount: z
      .number()
      .optional()
      .describe("Scroll amount in pixels. Defaults to 500."),
  },
  async execute(args) {
    try {
      const page = await ensureBrowser()

      switch (args.action) {
        case "navigate": {
          if (!args.url) return "Error: 'url' is required for navigate action."
          await page.goto(args.url, { waitUntil: "domcontentloaded", timeout: 30000 })
          return `Navigated to ${args.url}\n\nPage title: ${await page.title()}`
        }

        case "click": {
          if (!args.selector) return "Error: 'selector' is required for click action."
          await page.click(args.selector, { timeout: 10000 })
          return `Clicked element: ${args.selector}`
        }

        case "type": {
          if (!args.selector) return "Error: 'selector' is required for type action."
          if (!args.text) return "Error: 'text' is required for type action."
          await page.fill(args.selector, args.text, { timeout: 10000 })
          return `Typed "${args.text}" into ${args.selector}`
        }

        case "screenshot": {
          const pngBuffer = await page.screenshot({ type: "png", fullPage: false })
          const result = await uploadScreenshot(pngBuffer)
          return `Screenshot captured.\n\n  URL: ${result.url}\n  ID:  ${result.id}`
        }

        case "evaluate": {
          if (!args.script) return "Error: 'script' is required for evaluate action."
          const result = await page.evaluate(args.script)
          return `Evaluation result:\n${JSON.stringify(result, null, 2)}`
        }

        case "scroll": {
          const direction = args.direction || "down"
          const amount = args.amount || 500
          const delta = direction === "up" ? -amount : amount
          await page.evaluate((d) => window.scrollBy(0, d), delta)
          return `Scrolled ${direction} by ${amount}px`
        }

        default:
          return `Unknown action: ${args.action}`
      }
    } catch (error) {
      return `Browser action failed: ${error instanceof Error ? error.message : String(error)}`
    }
  },
})
