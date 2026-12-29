import type { MarkdownInstance } from "astro";
import pyproject from "../../../pyproject.toml?raw";

export const REPO = "https://github.com/axcel-blade/Blender-MCP";
/** The package version in pyproject.toml, which release.yml raises. */
export const VERSION = pyproject.match(/^version\s*=\s*"([^"]+)"/m)?.[1] ?? "dev";

/** docs/*.md from the repository root; the site never keeps its own copy. */
const files = import.meta.glob<MarkdownInstance<Record<string, unknown>>>("../../../docs/*.md", { eager: true });

export interface Doc {
  slug: string;
  file: string;
  title: string;
  group: string;
  order: number;
  entry: MarkdownInstance<Record<string, unknown>>;
}

/** Sidebar order and grouping; unknown docs land under "Reference" alphabetically. */
const LAYOUT: Record<string, [group: string, order: number]> = {
  INSTALLATION: ["Get started", 1],
  CLIENTS: ["Get started", 2],
  CONFIGURATION: ["Get started", 3],
  TROUBLESHOOTING: ["Get started", 4],
  TOOLS: ["Reference", 1],
  LIMITATIONS: ["Reference", 2],
  ARCHITECTURE: ["Project", 1],
  TEST_REPORT: ["Project", 2],
};
export const GROUPS = ["Get started", "Reference", "Project"];

export const docs: Doc[] = Object.entries(files)
  .map(([path, entry]) => {
    const file = path.split("/").pop()!.replace(/\.md$/, "");
    const heading = entry.getHeadings().find((h) => h.depth === 1)?.text;
    const [group, order] = LAYOUT[file] ?? ["Reference", 99];
    return { slug: file.toLowerCase().replace(/_/g, "-"), file, title: heading ?? file.replace(/_/g, " "), group, order, entry };
  })
  .sort((a, b) => GROUPS.indexOf(a.group) - GROUPS.indexOf(b.group) || a.order - b.order || a.title.localeCompare(b.title));

/** Prefix a site path with the configured base ("/Blender-MCP"). */
export const href = (path: string): string => `${import.meta.env.BASE_URL.replace(/\/$/, "")}${path}`;
