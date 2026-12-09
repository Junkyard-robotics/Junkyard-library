// Screenshots of the built site at phone and desktop widths, and a check that
// no page scrolls sideways. Usage: node scripts/screenshots.mjs <base-url> <out-dir>
import puppeteer from "puppeteer-core";
import { mkdirSync } from "node:fs";

const [base = "http://127.0.0.1:4321/", out = "screenshots"] = process.argv.slice(2);
const chrome = process.env.CHROME_PATH || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const pages = { home: "", wall: "mechanisms/", mechanism: "mechanisms/linkage.four_bar_crank_rocker/", compare: "compare/", coverage: "coverage/", docs: "docs/" };
mkdirSync(out, { recursive: true });
const browser = await puppeteer.launch({ executablePath: chrome, args: ["--no-sandbox"] });
let bad = 0;
for (const [width, height] of [[375, 812], [1440, 900]]) {
  for (const theme of ["light", "dark"]) {
    const page = await browser.newPage();
    await page.setViewport({ width, height, deviceScaleFactor: 2 });
    await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: theme }]);
    const errors = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
    for (const [name, path] of Object.entries(pages)) {
      if (theme === "dark" && !["wall", "mechanism"].includes(name)) continue;
      errors.length = 0;
      await page.goto(base + path, { waitUntil: "networkidle0" });
      await new Promise((r) => setTimeout(r, 700));
      const sideways = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      await page.screenshot({ path: `${out}/${name}-${width}-${theme}.png` });
      const ok = sideways <= 0 && !errors.length;
      if (!ok) bad++;
      console.log(`${ok ? "ok  " : "FAIL"} ${name} ${width} ${theme}${sideways > 0 ? ` scrolls sideways by ${sideways}px` : ""}${errors.length ? ` errors: ${errors.join(" | ")}` : ""}`);
    }
    await page.close();
  }
}
await browser.close();
process.exit(bad ? 1 : 0);
