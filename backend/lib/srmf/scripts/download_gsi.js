#!/usr/bin/env node
/**
 * Download the Global Slavery Index dataset XLSX via Playwright.
 *
 * Walk Free requires accepting a licence agreement before providing
 * an ephemeral download URL. This script automates that flow:
 *   1. Navigate to downloads page
 *   2. Click "Download" under the Dataset section
 *   3. Click "Download" in the modal
 *   4. Check both licence checkboxes
 *   5. Click "Download"
 *   6. Click "Download File" (ephemeral link)
 *
 * Usage:
 *   node scripts/download_gsi.js
 *   node scripts/download_gsi.js --output-dir data/sources
 */
const { chromium } = require("playwright");
const { mkdirSync, unlinkSync } = require("fs");
const { execSync } = require("child_process");
const path = require("path");

const URL = "https://www.walkfree.org/global-slavery-index/downloads/";

async function downloadGsi(outputDir) {
  mkdirSync(outputDir, { recursive: true });

  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage();

  // Step 1: Navigate
  console.log("1. Navigating to downloads page...");
  await page.goto(URL, { waitUntil: "networkidle" });

  // Step 2: Click "Download" under the "Global Slavery Index 2023 Dataset" heading
  console.log("2. Clicking Download under Dataset...");
  const datasetText = page.locator("text=Global Slavery Index 2023 Dataset");
  // The Download button is in a sibling column — go up to the shared row container, then find the button
  const row = datasetText.locator("xpath=ancestor::div[contains(@class,'minderbergColumns__container')]");
  await row.locator("text=Download").last().click();

  // Step 3: Click "Download" in the modal
  console.log("3. Clicking Download in modal...");
  await page.locator(".minderbergResourcesModal__buttonLink").click();

  // Step 4: Check both licence checkboxes
  console.log("4. Accepting licence...");
  await page.evaluate(() => {
    document
      .querySelectorAll(".minderbergResourcesModal__formInputCheckbox")
      .forEach((cb) => (cb.checked = true));
  });

  // Step 5: Click "Download" (submit licence form)
  console.log("5. Submitting licence form...");
  await page
    .locator(".minderbergResourcesModal__formButtonsLink", { hasText: "Download" })
    .click();

  // Step 6: Click "Download File" (ephemeral link)
  console.log("6. Waiting for ephemeral download link...");
  const downloadLink = page.locator("a", { hasText: "Download File" });
  await downloadLink.waitFor({ state: "visible", timeout: 10000 });

  const href = await downloadLink.getAttribute("href");
  console.log(`   URL: ${href}`);

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    downloadLink.click(),
  ]);

  const zipPath = path.join(outputDir, "gsi_download.zip");
  await download.saveAs(zipPath);
  console.log(`   Saved: ${zipPath}`);

  await browser.close();

  // Extract XLSX from ZIP
  execSync(`unzip -o "${zipPath}" -d "${outputDir}"`);
  unlinkSync(zipPath);
  console.log(`\nDone. XLSX extracted to ${outputDir}/`);
}

// Parse args
const args = process.argv.slice(2);
let outputDir = "data/sources";
for (let i = 0; i < args.length; i++) {
  if (args[i] === "--output-dir" && args[i + 1]) {
    outputDir = args[i + 1];
    i++;
  }
}

downloadGsi(outputDir).catch((err) => {
  console.error(err.message);
  process.exit(1);
});
