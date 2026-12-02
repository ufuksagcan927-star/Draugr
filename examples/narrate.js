#!/usr/bin/env node
/*
 * Draugr in the terminal: narrates the stars in examples/stars.json (taken from LichSpec's star catalogue).
 *
 *   node examples/narrate.js            Turkish, every star in the file
 *   node examples/narrate.js en vega    English, only the stars whose name contains "vega"
 *
 * No dependencies. src/draugr.js is the same file the LichSpec site runs; here it is loaded with a
 * minimal stand-in for the site's language module (LichI18n).
 */
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const lang = (process.argv[2] || "tr").toLowerCase() === "en" ? "en" : "tr";
const filter = (process.argv[3] || "").toLowerCase();
const EN = lang === "en";

const window = {
  LichI18n: { lang, EN, L: (tr, en) => (EN ? en : tr), locale: EN ? "en-US" : "tr-TR" },
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, "..", "src", "draugr.js"), "utf8"), { window });
const D = window.Draugr;

const plain = (html) => html.replace(/<[^>]+>/g, "").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">");

const { stars } = JSON.parse(fs.readFileSync(path.join(__dirname, "stars.json"), "utf8"));
for (const s of stars) {
  if (filter && !String(s.name || "").toLowerCase().includes(filter)) continue;
  D.cleanSpec(s);
  const d = D.derive(s);
  console.log(`\n== ${D.title(s)}`);
  for (const p of D.narrate(s, d)) console.log(plain(p));
}
