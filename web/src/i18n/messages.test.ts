import { MESSAGES } from "./messages";

function keysOf(value: unknown, path = ""): string[] {
  if (typeof value !== "object" || value === null) return [path];
  return Object.entries(value).flatMap(([key, child]) => keysOf(child, `${path}.${key}`));
}

function argumentsOf(value: unknown): string[] {
  if (typeof value === "string") {
    return [...new Set([...value.matchAll(/\{\s*(\w+)\s*[,}]/g)].map((match) => match[1]))].sort();
  }
  return [];
}

function at(value: unknown, path: string): unknown {
  return path
    .split(".")
    .slice(1)
    .reduce<unknown>((node, key) => (node as Record<string, unknown>)[key], value);
}

describe("messages", () => {
  const keys = keysOf(MESSAGES.en).sort();

  it("has the same keys in English and Vietnamese", () => {
    expect(keysOf(MESSAGES.vi).sort()).toEqual(keys);
  });

  it("uses only arguments that the English message also has", () => {
    const wrong = keys.filter((key) => {
      const known = argumentsOf(at(MESSAGES.en, key));
      return argumentsOf(at(MESSAGES.vi, key)).some((name) => !known.includes(name));
    });
    expect(wrong).toEqual([]);
  });
});
