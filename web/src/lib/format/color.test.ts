import { MESSAGES } from "@/i18n/messages";
import { getColorSwatch } from "./color";

describe("getColorSwatch", () => {
  it("returns the hex value of a known color name (case-insensitive)", () => {
    expect(getColorSwatch("Rose Gold")).toEqual({ hex: "#B76E79", isKnown: true });
    expect(getColorSwatch("rose gold")).toEqual({ hex: "#B76E79", isKnown: true });
  });

  it("knows every color that has a translation", () => {
    const unknown = Object.values(MESSAGES.en.labels.color).filter(
      (name) => !getColorSwatch(name).isKnown,
    );
    expect(unknown).toEqual([]);
  });

  it("returns a neutral swatch for an unknown color name", () => {
    expect(getColorSwatch("Rose Quartz")).toEqual({ hex: "#B8B0A2", isKnown: false });
  });
});
