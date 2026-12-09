// Build-time access to the library build (../dist). Pages are generated from
// the same files the site serves to agents.
import { readFileSync } from "node:fs";
import { join } from "node:path";

const dist = join(process.cwd(), "..", "dist");
const read = (path) => JSON.parse(readFileSync(join(dist, path), "utf8"));

export const catalog = read("catalog.json");
export const vocabulary = read("api/v1/vocabulary.json");
export const mechanism = (id) => read(`api/v1/mechanisms/${id}.json`);

const byId = (list) => Object.fromEntries(list.map((x) => [x.id, x]));
export const families = byId(vocabulary.families);
export const functions = byId(vocabulary.functions);
export const motions = byId(vocabulary.motions);

const base = import.meta.env.BASE_URL.replace(/\/$/, "");
/** Site-relative address that respects the deployment sub-path. */
export const url = (path = "") => `${base}/${String(path).replace(/^\//, "")}`;

export const SECTIONS = ["What it does", "How it works", "Typical uses", "Choosing parameters", "Strengths", "Watch out for", "Alternatives"];
export const fmt = (v, digits = 4) => (v == null ? "unknown" : typeof v === "number" ? String(+v.toPrecision(digits)) : String(v));
