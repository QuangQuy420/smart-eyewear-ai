import nextJest from "next/jest.js";

const createJestConfig = nextJest({ dir: "./" });

// next/jest handles the SWC transform + env/CSS/asset mocks for us; we only need to layer
// jsdom, the RTL setup file, and the "@/*" path alias on top.
/** @type {import('jest').Config} */
const config = {
  testEnvironment: "jsdom",
  setupFilesAfterEnv: ["<rootDir>/jest.setup.ts"],
  moduleNameMapper: {
    "^@/(.*)$": "<rootDir>/src/$1",
  },
  testPathIgnorePatterns: ["<rootDir>/.next/", "<rootDir>/node_modules/"],
};

// next-intl and its dependencies ship as ES modules, which Jest must transform. next/jest sets its
// own transformIgnorePatterns, so replace them after it has built the config.
const ESM_PACKAGES = ["next-intl", "use-intl", "intl-messageformat", "@formatjs", "icu-minify"];

export default async function jestConfig() {
  const resolved = await createJestConfig(config)();
  return {
    ...resolved,
    transformIgnorePatterns: [
      `/node_modules/(?!(${ESM_PACKAGES.join("|")})/)`,
      "^.+\\.module\\.(css|sass|scss)$",
    ],
  };
}
