// Swatch colors for variants without a `colorHex`. product-service stores the color as free text,
// so this covers the seeded names only. Any other name gets a neutral swatch, and the caller shows
// the name next to it.
const COLOR_NAME_TO_HEX: Record<string, string> = {
  "black": "#1A1A1A",
  "rose gold": "#B76E79",
  "smoke grey": "#6B6B6B",
  "tortoise": "#7B4A2A",
  "gold": "#C9A646",
  "nude pink": "#E8B4A8",
  "silver": "#B8B8B8",
  "navy": "#1F3A5F",
  "wine red": "#7B1E2B",
  "clear": "#E8E8E8",
  "red": "#E53935",
  "dark brown tortoise": "#4A2C17",
  "burnt orange tortoise": "#B5651D",
  "gloss black": "#1A1A1A",
  "amber tortoise": "#C9832B",
  "magenta": "#D6336C",
  "metallic brown": "#7A5230",
  "clear grey": "#ABABAB",
  "brown": "#5A3E2B",
};

const FALLBACK_SWATCH_HEX = "#B8B0A2";

export interface ColorSwatch {
  hex: string;
  isKnown: boolean;
}

export function getColorSwatch(colorName: string): ColorSwatch {
  const hex = COLOR_NAME_TO_HEX[colorName.trim().toLowerCase()];
  return hex ? { hex, isKnown: true } : { hex: FALLBACK_SWATCH_HEX, isKnown: false };
}
